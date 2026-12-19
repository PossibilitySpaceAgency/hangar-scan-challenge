"""Plan a drone mission from what System knows: the hangar map, the camera envelope and, for the
detail pass, the coarse lidar map it built itself. Never reads the object."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
import open3d as o3d
from numpy.typing import NDArray

from hangar.kernel.raycast import MeshScene

F = NDArray[np.float64]


@dataclass(frozen=True)
class Box:
    """An axis-aligned search box from the envelope, metres."""

    lo: F
    hi: F

    def contains(self, p: F, pad_m: float = 0.0) -> NDArray[np.bool_]:
        return np.all((p >= self.lo - pad_m) & (p <= self.hi + pad_m), axis=1)


@dataclass(frozen=True)
class Airframe:
    """What the planner is told about the platform (nominal values, from the catalog)."""

    radius_m: float = 0.85
    """Wheelbase/2 + prop radius (M400: 1.07 m, 25 in props; catalog)."""
    boom_m: float = 0.55
    standoff_m: float = 0.653
    """Scanner sweet spot."""
    margin_m: float = 0.25
    """Extra clearance kept from anything mapped or sensed."""
    floor_z_m: float = 0.9
    """Lowest airframe centre: ground effect, prop clearance and the floor."""
    role: str = "all"
    """"all" scans every target; "overhead" is the ground + drone split (drone-platform
    thread): the drone takes only up-facing targets and anything above the ground robot's reach,
    and never hovers below the surface it scans."""
    up_min: float = 0.25
    """Overhead role: a target is up-facing when its sensed normal has z >= up_min."""
    ground_reach_m: float = 5.0
    """Overhead role: targets above this height are the drone's whatever their facing."""
    speed_mps: float = 1.0
    accel_mps2: float = 1.0
    capture_s: float = 1.5
    budget_s: float | None = None
    """One battery's usable flight time (reserve already taken off). When set, the plan is one
    sortie: targets are taken in tour order while the elapsed time plus the flight home fits."""
    mount_down_deg: float | None = None
    """None: the scanner is on a gimbal and can look any way. A number: it is fixed to the body,
    looking this many degrees below horizontal, so the drone aims it only by turning (yaw)."""
    two_opt: bool = False
    """Improve the capture tour with 2-opt after nearest-neighbour (path-eval thread)."""
    transit_z_m: float = 18.5
    """Overhead role: the height the drone enters at, crosses at and returns home at. Default:
    under the crane hook block (19.5 m) and girders (20 m). transit_height() raises it over a
    tall region when the hangar map shows clear roof above it."""


class PointIndex:
    """Nearest-point distance to a sensed cloud (the coarse map)."""

    def __init__(self, pts: F) -> None:
        self._pts = np.ascontiguousarray(pts, dtype=np.float64)
        self._nns = o3d.core.nns.NearestNeighborSearch(o3d.core.Tensor.from_numpy(self._pts))
        self._nns.knn_index()

    def nearest(self, q: F) -> tuple[F, NDArray[np.int64]]:
        qt = o3d.core.Tensor.from_numpy(np.ascontiguousarray(q, dtype=np.float64))
        nb, d2 = self._nns.knn_search(qt, 1)
        return np.sqrt(d2.numpy().ravel()), nb.numpy().ravel().astype(np.int64)

    def top_z(self) -> float:
        return float(self._pts[:, 2].max()) if len(self._pts) else 0.0

    def distance(self, q: F) -> F:
        if len(self._pts) == 0:
            return np.full(len(q), np.inf)
        qt = o3d.core.Tensor.from_numpy(np.ascontiguousarray(q, dtype=np.float64))
        _, d2 = self._nns.knn_search(qt, 1)
        return np.sqrt(d2.numpy().ravel())


class FreeSpace:
    """Space known to be empty, from System's envelope (fixed cameras) and the survey map.
    Unsafe: an envelope cell nobody saw (unresolved), or a candidate cell the survey lidar did
    not explain (no mapped surface within unmapped_m), since an object part may hide there,
    such as the wall side of an object against a wall. Outside the envelope grid only the maps
    apply. Transits, sky columns and stances must stay out of unsafe cells."""

    UNRESOLVED, CANDIDATE = 3, 2

    def __init__(self, cls: NDArray[Any], origin_m: F, pitch_m: float, coarse: PointIndex,
                 unmapped_m: float = 2.0) -> None:  # fmt: skip
        self.cls, self.origin, self.pitch = cls, np.asarray(origin_m, float), pitch_m
        self.coarse, self.unmapped_m = coarse, unmapped_m

    def seen_free(self, s: F) -> bool:
        s = np.atleast_2d(s)
        ijk = np.rint((s - self.origin) / self.pitch).astype(np.int64)
        inside = np.all((ijk >= 0) & (ijk < self.cls.shape), axis=1)
        if not inside.any():
            return True
        c = self.cls[ijk[inside, 0], ijk[inside, 1], ijk[inside, 2]]
        if (c == self.UNRESOLVED).any():
            return False
        cand = c == self.CANDIDATE
        if not cand.any():
            return True
        return bool((self.coarse.distance(s[inside][cand]) <= self.unmapped_m).all())


@dataclass(frozen=True)
class Keepout:
    """Everything the planner must stay clear of: the sensed coarse map and the hangar map."""

    coarse: PointIndex
    hangar: MeshScene
    a: Airframe
    free: FreeSpace | None = None
    """When set, stances and transits stay in space the survey saw empty."""

    def clear(self, centre: F, sensor: F) -> bool:
        a = self.a
        return (
            centre[2] >= a.floor_z_m
            and self.coarse.distance(centre[None])[0] >= a.radius_m + a.margin_m
            and self.coarse.distance(sensor[None])[0] >= 0.6 * a.standoff_m
            and self.hangar.distance(centre[None])[0] >= a.radius_m + a.margin_m
            and in_hall(self.hangar, centre)
            and (self.free is None or self.free.seen_free(centre))
        )


def in_hall(hangar: MeshScene, p: F) -> bool:
    """Inside the hangar: rays along +-x, +-y and +z all meet the hangar map. A point beyond a
    wall can still be far from it, so a distance test alone lets a stance sit outside."""
    d = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1]], float)
    return bool(np.isfinite(hangar.cast(np.repeat(p[None], 5, 0), d).t).all())


def transit_height(box: Box, hangar: MeshScene, a: Airframe, standoff_m: float = 3.0) -> float:
    """Overhead role: transit 2 m over the envelope box when that is above the default, capped
    below the lowest hangar structure (roof, girders, crane) over the box and its survey ring."""
    want = max(a.transit_z_m, float(box.hi[2]) + 2.0)
    if want <= a.transit_z_m:
        return a.transit_z_m
    xs = np.linspace(box.lo[0] - standoff_m, box.hi[0] + standoff_m, 7)
    ys = np.linspace(box.lo[1] - standoff_m, box.hi[1] + standoff_m, 7)
    # Cast up from the box top: structure below it (catwalks) never blocks a crossing above it.
    z0 = float(box.hi[2])
    g = np.array([[x, y, z0] for x in xs for y in ys])
    g = g[[in_hall(hangar, q) for q in g]]
    if len(g) == 0:
        return a.transit_z_m
    t = hangar.cast(g, np.tile([0.0, 0.0, 1.0], (len(g), 1))).t
    roof = z0 + float(np.min(t[np.isfinite(t)], initial=np.inf))
    return float(max(a.transit_z_m, min(want, roof - a.radius_m - a.margin_m - 0.5)))


def local_transit(box: Box, hangar: MeshScene, a: Airframe, clear_m: float = 2.0,
                  standoff_m: float = 3.0) -> float:  # fmt: skip
    """Overhead role, work height: ``clear_m`` over the envelope box (never below the floor
    limit), capped below the lowest hangar structure over the box and at ``a.transit_z_m``.
    Entries, sky columns, crossings and holds near the object use it; the flight across the hall
    to and from home keeps the return height. Path evaluation (agents/research/path-eval) found
    every capture round on a 0.9 m object climbing to 18.5 m and back: 40-57 % of drone path
    vertical."""
    want = max(float(box.hi[2]) + clear_m + a.radius_m, a.floor_z_m + clear_m)
    if want >= a.transit_z_m:
        return transit_height(box, hangar, a, standoff_m)
    xs = np.linspace(box.lo[0] - standoff_m, box.hi[0] + standoff_m, 7)
    ys = np.linspace(box.lo[1] - standoff_m, box.hi[1] + standoff_m, 7)
    z0 = float(box.hi[2])
    g = np.array([[x, y, z0] for x in xs for y in ys])
    g = g[[in_hall(hangar, q) for q in g]]
    if len(g) == 0:
        return want
    t = hangar.cast(g, np.tile([0.0, 0.0, 1.0], (len(g), 1))).t
    roof = z0 + float(np.min(t[np.isfinite(t)], initial=np.inf))
    return float(min(want, roof - a.radius_m - a.margin_m - 0.5))


def leg(path: F, action: str | None, look: F) -> dict[str, Any]:
    return {"path": np.asarray(path, float).reshape(-1, 3), "action": action, "look": look}


def survey_legs(box: Box, hangar: MeshScene, a: Airframe, standoff_m: float = 3.0
                ) -> list[dict[str, Any]]:  # fmt: skip
    """Rings of lidar stops around an envelope region's box: a low ring and one above the top."""
    lo, hi, spacing_m = box.lo, box.hi, 2.0
    x0, y0 = lo[:2] - standoff_m
    x1, y1 = hi[:2] + standoff_m
    corners = np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]])
    ring = []
    for p, q in zip(corners[:-1], corners[1:], strict=True):
        n = max(1, int(math.ceil(np.linalg.norm(q - p) / spacing_m)))
        ring += [p + (q - p) * k / n for k in range(n)]
    ring_xy = np.array(ring)
    heights = sorted({max(a.floor_z_m + 0.5, (lo[2] + hi[2]) / 2), hi[2] + 2.0})
    if a.role == "overhead":
        # Above the box only: a mid-height ring is blind (no map yet) and the side surfaces
        # it serves are the ground robot's.
        heights = [min(hi[2] + 2.0, a.transit_z_m)]  # under the roof or girders
    centre = (lo + hi) / 2
    legs = []
    for z in heights:
        pts = np.column_stack([ring_xy, np.full(len(ring_xy), z)])
        ok = np.array([hangar.distance(p[None])[0] >= a.radius_m + a.margin_m
                       and in_hall(hangar, p) for p in pts])  # fmt: skip
        if not ok.all():
            # Open the ring at its gap (an object against a wall): start just after the first
            # blocked stop so the drone never cuts across the box to close the loop.
            pts = np.roll(pts, -int(np.flatnonzero(~ok)[0]), axis=0)[
                np.roll(ok, -int(np.flatnonzero(~ok)[0]))
            ]
        for p in pts:
            legs.append(leg(p, "lidar", centre - p))
    # A lawnmower over the top so the lidar sees down onto it.
    z = heights[-1]
    if z < hi[2] + 0.3:
        return legs  # cannot pass over the envelope: it is the safe hull, so stay outside it
    for x in np.arange(lo[0], hi[0] + 1e-9, spacing_m):
        p = np.array([x, centre[1], z])
        if hangar.distance(p[None])[0] >= a.radius_m + a.margin_m and in_hall(hangar, p):
            legs.append(leg(p, "lidar", np.array([1.0, 0.0, 0.0])))
    return legs


def coarse_map(
    obs: list[dict[str, Any]], hangar: MeshScene, box: Box, pad_m: float = 0.5
) -> tuple[F, F]:
    """Foreground lidar points near the region, and the sensor origin each came from."""
    pts, org = [], []
    for o in obs:
        if o["kind"] != "lidar":
            continue
        w = o["points_local"].astype(np.float64) @ o["R_est"].T + o["c_est"]
        w = w[box.contains(w, pad_m)]
        pts.append(w)
        org.append(np.repeat(o["c_est"][None], len(w), 0))
    if not pts:
        return np.zeros((0, 3)), np.zeros((0, 3))
    p, c = np.concatenate(pts), np.concatenate(org)
    fg = hangar.distance(p) > 0.08  # 4 sigma of lidar range noise off the mapped structure
    return p[fg], c[fg]


def surface_targets(pts: F, origins: F, spacing_m: float) -> tuple[F, F]:
    """Voxel targets with outward normals (towards where the lidar saw them from)."""
    pc = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(pts))
    pc.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=0.25, max_nn=40))
    n = np.asarray(pc.normals)
    flip = np.einsum("ij,ij->i", n, origins - pts) < 0
    n[flip] *= -1
    key = np.floor(pts / spacing_m).astype(np.int64)
    _, inv, counts = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    inv = inv.ravel()
    tp = np.zeros((len(counts), 3))
    tn = np.zeros((len(counts), 3))
    np.add.at(tp, inv, pts)
    np.add.at(tn, inv, n)
    tp /= counts[:, None]
    norm = np.linalg.norm(tn, axis=1)
    ok = (counts >= 3) & (norm > 0.5 * counts)
    return tp[ok], tn[ok] / norm[ok, None]


def capture_legs(
    surface: tuple[F, F],
    keep: Keepout,
    views: int = 1,
    *,
    selected: bool = False,
    start: F | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """Up to `views` structured-light captures per target, tilting the view when the straight-on
    stance is blocked by the floor, the map or sensed surface. The tour is nearest-neighbour
    from the lowest stance, or from the stance nearest `start` (fleets sweep one way). Returns
    legs and the number of targets with no feasible stance."""
    targets, normals = (
        surface if selected else overhead_targets(surface, keep.a)  # caller already chose
    )
    centroid = targets.mean(axis=0) if len(targets) else np.zeros(3)
    stops, looks = [], []
    dropped = 0
    for p, n in zip(targets, normals, strict=True):
        chosen = _stances(p, n, centroid, keep, views)
        dropped += not chosen
        for centre, look in chosen:
            stops.append(centre)
            looks.append(look)
    order = _greedy_order(np.array(stops), start, improve=keep.a.two_opt)
    legs = []
    prev = None
    for i in order:
        if prev is None and keep.a.role == "overhead":
            # Enter from above: descend the stance's clear column from transit height.
            path = np.stack([np.array([*stops[i][:2], keep.a.transit_z_m]), stops[i]])
        elif prev is None:
            # Enter from above everything sensed, then descend: the drone starts elsewhere.
            top = max(float(stops[i][2]), keep.coarse.top_z() + keep.a.radius_m + 1.0)
            path = np.stack([np.array([*stops[i][:2], top]), stops[i]])
        elif keep.a.role == "overhead":
            over = _route_over(prev, stops[i], keep)
            if over is None:  # no transit clear of what is sensed: skip it, never fly blind
                dropped += 1
                continue
            path = over
        else:
            path = _route(prev, stops[i], keep.coarse, keep.a)
        legs.append(leg(path, "scan", looks[i]))
        prev = stops[i]
    return legs, dropped


def overhead_targets(surface: tuple[F, F], a: Airframe) -> tuple[F, F]:
    """The targets this airframe's role takes. From sensed normals and heights only."""
    targets, normals = surface
    if a.role == "all" or len(targets) == 0:
        return targets, normals
    mine = (normals[:, 2] >= a.up_min) | (targets[:, 2] >= a.ground_reach_m)
    return targets[mine], normals[mine]


def residual_targets(surface: tuple[F, F], residual: F | None) -> tuple[F, F]:
    """Keep the targets whose nearest residual face the ground robot does not cover densely
    (hsc.coverage-residual rows x, y, z, nx, ny, nz, ground_owned, ground_dense; truth-free).
    The drone's job is what the ground leaves, not a fixed share (D33)."""
    targets, normals = surface
    if residual is None or len(targets) == 0 or len(residual) == 0:
        return targets, normals
    idx = PointIndex(residual[:, :3])
    _, nn = idx.nearest(targets)
    keep = residual[nn, 7] < 0.5
    return targets[keep], normals[keep]


def anchor_targets(surface: tuple[F, F], mine: tuple[F, F], frac: float = 0.1) -> tuple[F, F]:
    """FU-4: add side targets in the 3-6 m band that the ground robot also scans, at least
    `frac` of the drone's targets, spread along the object in 5 m bins and preferring varied
    normals (each pick is the band target least like the ones already picked in its bin), so
    drone-to-ground anchor ICP constrains every leg. Viewed from above at a tilt."""
    targets, normals = surface
    band = (targets[:, 2] >= 3.0) & (targets[:, 2] <= 6.0) & (np.abs(normals[:, 2]) < 0.25)
    bt, bn = targets[band], normals[band]
    want = int(math.ceil(frac * len(mine[0])))
    if want == 0 or len(bt) == 0:
        return mine
    bins = np.floor(bt[:, 0] / 5.0).astype(np.int64)
    keys = np.unique(bins)
    per = max(1, int(math.ceil(want / len(keys))))
    picks: list[int] = []
    for k in keys:
        idx = np.flatnonzero(bins == k)
        chosen: list[int] = []
        for _ in range(min(per, len(idx))):
            if not chosen:
                chosen.append(int(idx[0]))
                continue
            sim = np.max(np.abs(bn[idx] @ bn[chosen].T), axis=1)
            sim[np.isin(idx, chosen)] = np.inf
            chosen.append(int(idx[int(np.argmin(sim))]))
        picks += chosen
    sel = np.array(picks[: max(want, len(keys))], dtype=np.int64)
    return np.vstack([mine[0], bt[sel]]), np.vstack([mine[1], bn[sel]])


def _leg_time(path: F, a: Airframe) -> float:
    v, acc = a.speed_mps, a.accel_mps2
    t = 0.0
    for d in np.linalg.norm(np.diff(path, axis=0), axis=1):
        t += d / v + v / acc if d >= v * v / acc else 2 * math.sqrt(d / acc)
    return t


def target_values(targets: F, scan_targets: dict[str, Any] | None) -> F:
    """Value per drone target from hsc.scan_targets/1 (truth-free): each patch's `value`
    (E-6), else its `priority`, else its area, shared among the targets nearest to it (within
    3 m). Targets with no patch nearby get the median, and all are 1 without a file."""
    if scan_targets is None or not scan_targets.get("patches") or len(targets) == 0:
        return np.ones(len(targets))
    ps = scan_targets["patches"]
    c = np.array([q["centroid_m"] for q in ps], float)
    v = np.array([float(q.get("value", q.get("priority", q.get("area_m2", 1.0)))) for q in ps])
    d = np.linalg.norm(targets[:, None, :] - c[None, :, :], axis=2) if len(targets) * len(c) < 4e7 \
        else np.stack([np.linalg.norm(c - t, axis=1) for t in targets])  # fmt: skip
    near = np.argmin(d, axis=1)
    ok = d[np.arange(len(targets)), near] <= 3.0
    count = np.bincount(near[ok], minlength=len(c)).astype(float)
    out = np.full(len(targets), np.nan)
    out[ok] = v[near[ok]] / np.maximum(count[near[ok]], 1.0)
    fill = float(np.nanmedian(out)) if ok.any() else 1.0
    return np.where(np.isnan(out), fill, out)


def value_cut(surface: tuple[F, F], values: F, a: Airframe, home: F, budget_s: float
              ) -> tuple[tuple[F, F], int]:  # fmt: skip
    """Highest value first under one battery: while a quick tour estimate (greedy order
    from the survey's end, straight legs, a stop per target, the flight home) is over budget, drop
    the lowest-value 5 % of targets. budget_cut then trims the real routed plan."""
    t, n = surface
    keep = np.arange(len(t))
    while len(keep):
        p = t[keep]
        order = _greedy_order(p, improve=a.two_opt)
        d = float(np.linalg.norm(np.diff(p[order], axis=0), axis=1).sum())  # the survey ends here
        back = float(np.linalg.norm(p[order[-1]] - home)) + a.transit_z_m
        est = (d + back) / a.speed_mps + len(p) * (a.capture_s + a.speed_mps / a.accel_mps2)
        if est <= budget_s:
            break
        k = max(1, int(0.05 * len(keep)))
        keep = keep[np.argsort(values[keep])[k:]]
        keep.sort()
    return (t[keep], n[keep]), len(t) - len(keep)


def budget_cut(
    legs: list[dict[str, Any]], a: Airframe, home: F
) -> tuple[list[dict[str, Any]], int]:
    """One sortie: keep legs in tour order while elapsed + flight home (up to transit height,
    across, down) fits the battery budget. Returns the kept legs and how many were cut."""
    if a.budget_s is None or not legs:
        return legs, 0
    t, pos = 0.0, home
    for k, lg in enumerate(legs):
        path = np.vstack([pos[None], lg["path"]])
        t += _leg_time(path, a) + a.capture_s
        end = lg["path"][-1]
        z = a.transit_z_m
        back = np.array([end, [*end[:2], z], [*home[:2], z], home])
        if t + _leg_time(back, a) > a.budget_s:
            return legs[:k], len(legs) - k
        pos = end
    return legs, 0


def _stances(p: F, n: F, centroid: F, keep: Keepout, views: int) -> list[tuple[F, F]]:
    """Feasible (airframe centre, look) pairs for one target: straight on first, then tilted
    outwards or upwards (looking down) by 25-70 degrees, each at least 30 degrees apart."""
    h = p[:2] - centroid[:2]
    h = np.append(h / (np.linalg.norm(h) + 1e-9), 0.0)
    up = np.array([0.0, 0.0, 1.0])
    out: list[tuple[F, F]] = []
    if keep.a.mount_down_deg is not None:
        return _fixed_mount_stances(p, n, h, keep, views)
    for tilt in (0, 25, 50, 70):
        t = math.radians(tilt)
        for axis in (h, up) if tilt else (h,):
            v = n * math.cos(t) + axis * math.sin(t)
            v /= np.linalg.norm(v)
            if float(v @ n) < math.cos(math.radians(65)):
                continue
            if any(float(v @ -look) > math.cos(math.radians(30)) for _, look in out):
                continue
            sensor = p + v * keep.a.standoff_m
            centre = sensor + v * keep.a.boom_m
            if keep.a.role == "overhead" and (centre[2] < p[2] + 0.2 or not _sky(centre, keep)):
                continue  # never below anything sensed: no flight under the object
            if keep.clear(centre, sensor):
                out.append((centre, -v))
                if len(out) >= views:
                    return out
    return out


def _fixed_mount_stances(p: F, n: F, h: F, keep: Keepout, views: int) -> list[tuple[F, F]]:
    """Body-fixed scanner: the look's elevation is fixed, so only the heading is free. Try the
    heading facing the target's normal, facing it from outside the object, then 8 more."""
    a = keep.a
    e = math.radians(a.mount_down_deg or 0.0)
    nh = np.array([n[0], n[1], 0.0])
    heads = [-nh / np.linalg.norm(nh)] if np.linalg.norm(nh) > 0.1 else []
    heads += [-h] + [np.array([math.cos(t), math.sin(t), 0.0]) for t in np.arange(8) * math.pi / 4]
    out: list[tuple[F, F]] = []
    for d in heads:
        look = np.array([d[0] * math.cos(e), d[1] * math.cos(e), -math.sin(e)])
        v = -look
        if float(v @ n) < math.cos(math.radians(65)):
            continue
        if any(float(look @ lk) > math.cos(math.radians(30)) for _, lk in out):
            continue
        sensor = p + v * a.standoff_m
        centre = sensor + v * a.boom_m
        if a.role == "overhead" and (centre[2] < p[2] + 0.2 or not _sky(centre, keep)):
            continue
        if keep.clear(centre, sensor):
            out.append((centre, look))
            if len(out) >= views:
                break
    return out


def _sky(centre: F, keep: Keepout) -> bool:
    """Overhead role: the column above the airframe is clear of sensed surface and of the
    hangar map (catwalk decks along the walls) up to the transit height, so the drone can
    always leave a stance straight up."""
    zs = np.append(np.arange(centre[2], keep.a.transit_z_m, 0.25), centre[2])
    col = np.column_stack([np.full_like(zs, centre[0]), np.full_like(zs, centre[1]), zs])
    clearance = keep.a.radius_m + keep.a.margin_m
    return bool(keep.coarse.distance(col).min() >= clearance
                and keep.hangar.distance(col).min() >= clearance
                and (keep.free is None or keep.free.seen_free(col)))  # fmt: skip


def _route_over(p0: F, p1: F, keep: Keepout) -> F | None:
    """Overhead role: straight when the sensed map allows it with margin, else straight up,
    across above everything sensed under the corridor, and straight down. Both columns are
    clear by construction (_sky). None when no crossing within 12 m above is clear."""
    a = keep.a
    clearance = a.radius_m + a.margin_m

    def clear(q0: F, q1: F) -> bool:
        k = max(2, int(np.linalg.norm(q1 - q0) / 0.1))
        s = q0 + (q1 - q0) * np.linspace(0, 1, k)[:, None]
        return bool(keep.coarse.distance(s).min() >= clearance
                    and keep.hangar.distance(s).min() >= clearance
                    and (keep.free is None or keep.free.seen_free(s)))  # fmt: skip

    if clear(p0, p1):
        return p1[None]
    for top in max(p0[2], p1[2]) + np.arange(1.0, 12.0, 0.5):
        u0, u1 = np.array([*p0[:2], top]), np.array([*p1[:2], top])
        if clear(u0, u1):
            return np.stack([u0, u1, p1])
    return None


def _greedy_order(p: F, start: F | None = None, *, improve: bool = True) -> list[int]:
    if len(p) == 0:
        return []
    left = set(range(len(p)))
    if start is None:
        cur = int(np.argmin(p[:, 2] + 1e-3 * p[:, 0]))
    else:
        cur = int(np.argmin(np.linalg.norm(p - np.asarray(start, float), axis=1)))
    order = [cur]
    left.remove(cur)
    while left:
        idx = np.fromiter(left, int)
        nxt = int(idx[np.argmin(np.linalg.norm(p[idx] - p[cur], axis=1))])
        order.append(nxt)
        left.remove(nxt)
        cur = nxt
    return two_opt(p, order) if improve else order


def two_opt(p: F, order: list[int], passes: int = 8) -> list[int]:
    """Improve an open tour (first stop fixed, free end) by reversing segments while that
    shortens it. Nearest-neighbour alone left drone tours 1.3-1.9x their spanning tree
    (agents/research/path-eval)."""
    if len(order) < 4:
        return order
    q = p[np.asarray(order)]
    idx = np.asarray(order)
    for _ in range(passes):
        improved = False
        for i in range(1, len(q) - 1):
            a, b = q[i - 1], q[i]
            c = q[i:]  # candidate segment ends j >= i
            d = np.vstack([q[i + 1 :], q[-1:] * np.nan])  # node after j (nan at the open end)
            old = np.linalg.norm(b - a) + np.nan_to_num(np.linalg.norm(d - c, axis=1))
            new = np.linalg.norm(c - a, axis=1) + np.nan_to_num(np.linalg.norm(d - b, axis=1))
            gain = old - new
            j = int(np.argmax(gain))
            if gain[j] > 1e-6:
                q[i : i + j + 1] = q[i : i + j + 1][::-1].copy()
                idx[i : i + j + 1] = idx[i : i + j + 1][::-1].copy()
                improved = True
        if not improved:
            break
    return idx.tolist()


def _route(p0: F, p1: F, coarse: PointIndex, a: Airframe) -> F:
    """Straight if the sensed map allows, else climb over: up, across, down."""

    def clear(q0: F, q1: F) -> bool:
        k = max(2, int(np.linalg.norm(q1 - q0) / 0.1))
        s = q0 + (q1 - q0) * np.linspace(0, 1, k)[:, None]
        return bool(coarse.distance(s).min() >= a.radius_m + a.margin_m)

    if clear(p0, p1):
        return p1[None]
    for top in max(p0[2], p1[2]) + np.arange(1.0, 7.0):
        u0, u1 = np.array([*p0[:2], top]), np.array([*p1[:2], top])
        if clear(p0, u0) and clear(u0, u1) and clear(u1, p1):
            return np.stack([u0, u1, p1])
    # No clear climb found within 6 m: take the highest one; Sim logs any contact.
    top = max(p0[2], p1[2]) + 6.0
    return np.stack([np.array([*p0[:2], top]), np.array([*p1[:2], top]), p1])
