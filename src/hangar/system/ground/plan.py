"""Viewpoint and route planning for ground mobile scanners, from the envelope and the map only.

Targets are the exposed faces of the envelope's search cells (candidate cells plus the
unresolved cells next to them). A face stands in for the object surface somewhere inside
that cell. Stations are floor positions at the platform's head heights; each must keep the
platform's body and mast clear of the map and of every search cell. A greedy set cover picks
stations that see the most faces at scan density, then a nearest-neighbour tour on a floor
grid orders them. Nothing here reads the object or Sim's private files.
"""

from __future__ import annotations

import heapq
import math
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray

from hangar.artifacts.envelope import CANDIDATE, UNRESOLVED, Envelope
from hangar.kernel.raycast import MeshScene
from hangar.site import HangarMap

FACE_DIRS = np.array(
    [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], dtype=np.int64
)
HOME_XY = (36.0, -32.0)
# Drone pads (public site layout, acquire/drone.homes: 3 m apart west of home, two Spirits).
# Parked drones are obstacles to Spot: a Spot-only run walked straight over them (blind small b).
DRONE_PADS_XY = np.array([[33.0, -32.0], [30.0, -32.0]])
PAD_RADIUS_M = 0.5
"""Home and charger: the SE corner (UI viewport axes: +x east, +y north). Corey 12/17 18:58 PT:
"All bots need to budget for return to home (SE corner)"."""


@dataclass(frozen=True)
class Platform:
    """A commercial carrier plus scanner, reduced to what planning and timing need."""

    id: str
    label: str
    heads_m: tuple[float, ...]
    """Scanner optical-centre heights the platform can hold still at."""
    body_radius_m: float
    body_height_m: float
    """Envelope of the base while driving (mast retracted, scanner on top)."""
    mast_radius_m: float
    drive_mps: float
    mast_s: float
    """Time to raise plus lower the mast once (0 for a fixed head)."""
    overhead: bool = False
    """True for a carrier that moves above the floor (cable robot): straight moves, no floor route."""


@dataclass(frozen=True)
class Scanner:
    id: str
    step_rad: float
    """Angular step of the chosen setting (3 mm at 10 m is 0.3 mrad)."""
    rate_pps: float
    setup_s: float
    """Per-station levelling, target scan and housekeeping time."""
    max_range_m: float
    el_min_deg: float = -90.0
    el_max_deg: float = 90.0
    """Vertical field in the levelled frame; faces outside it are not seen."""
    line_s_per_rad: float | None = None
    """Line scanners (RIEGL VZ): the mirror sweeps the full vertical line, so a window costs
    its azimuth width times this, whatever its height. None: time = rays / rate_pps."""
    dome_only: bool = False
    """True when the instrument can't scan windows: every station costs a full dome."""
    window_overhead_s: float = 0.0
    """Start/stop per window (assumed where not published)."""

    def window_s(self, win: tuple[float, float, float, float]) -> float:
        """Scan time (s) of one az/el window in degrees, without setup."""
        if self.dome_only:
            win = (-180.0, 180.0, self.el_min_deg, self.el_max_deg)
        w = math.radians(win[1] - win[0])
        if self.line_s_per_rad is not None:
            return w * self.line_s_per_rad + self.window_overhead_s
        rays = w * math.radians(win[3] - win[2]) / self.step_rad**2
        return rays / self.rate_pps + self.window_overhead_s


@dataclass(frozen=True)
class PlanParams:
    clearance_m: float = 0.5
    """Extra gap kept between the platform and any search cell or map surface."""
    compact: bool = False
    """Reward point density and shorten the closed walk on the actual floor grid."""
    station_grid_m: float = 2.0
    max_stations: int = 20
    min_gain: float = 0.01
    """Stop when a station adds fewer than this fraction of all targets."""
    good_spacing_mm: float = 4.0
    """A face is 'dense' from a station if the expected point spacing is at most this."""
    min_cos: float = 0.2
    target_samples: int = 4000
    window_margin_deg: float = 3.0
    seed: int = 0
    access: str = "all"
    """Which target faces this platform owns. "all": every exposed search-cell face. "ground"
    (ground robot alongside a drone, D27): down-facing faces at any height plus side faces
    with centre below ``ground_reach_m``; up-facing faces and high sides are left to the drone."""
    ground_reach_m: float = 6.0
    fill: bool = False
    """With a time box: pick stations by gain in view quality, not only new dense faces, so the
    plan keeps adding closer and second views while the box allows instead of stopping once
    every envelope face is dense (path-eval: Spot used 17 of 30 min on the small part, its
    median station 8.7 m from the surface). Quality of a view is ``quality_spacing_mm`` over
    the expected point spacing, capped at 1; a face's value is 1 - prod(1 - q) over stations."""
    quality_spacing_mm: float = 1.5
    quality_max: float = 1.0
    """Cap on one view's quality. At 1 a single close view saturates a face and fill stops
    once every face has one (tight envelopes: Spot stopped after 7 of 30 min); below 1 each
    further view from a new station still adds value."""
    budget_s: float | None = None
    """Time box for the whole mission, return home included (Corey 12/17: the drone's single
    sortie is the stop point for every robot). None: no box, stop on min_gain/max_stations.
    With a box, stations are picked by new dense faces per second of scan, setup and walk."""
    exclusion_disk: tuple[float, float, float] | None = None
    """Optional ground keep-out (centre x, y and radius, metres), independent of scan targets."""
    landing_pads: tuple[tuple[float, float], ...] = ()
    """Drone pad centres in metres. Reserve each even when the drone is away."""
    stop_penalty_s: float = 0.0
    """Ranking only. Discourage extra stops when fusion must heavily thin overlapping views."""


@dataclass
class Station:
    index: int
    xyz: tuple[float, float, float]
    window_deg: tuple[float, float, float, float]
    """az_lo, az_hi, el_lo, el_hi in the scanner's levelled frame (az_hi may exceed 180)."""
    expected_rays: int
    dense_targets: int
    seen_targets: int


@dataclass
class ScanPlan:
    platform: str
    scanner: str
    step_rad: float
    stations: list[Station]
    route_m: list[float]
    """Path length driven to reach each station from the previous one (the first from home)."""
    paths: list[list[tuple[float, float]]]
    """Floor waypoints of each leg (a straight line when overhead), for Sim's collision check."""
    home_xy: tuple[float, float]
    targets: int
    dense_fraction: float
    """The planner's own estimate: share of target faces seen at scan density. Not a score."""
    seen_fraction: float
    notes: list[str] = field(default_factory=list)
    residual: list[list[float]] = field(default_factory=list)
    return_m: float = 0.0
    """Floor path from the last station back home (Corey 12/17: budget the return home)."""
    return_path: list[tuple[float, float]] = field(default_factory=list)
    est_s: float = 0.0
    """Planner's mission time: route, return, setup and per-window scan time."""
    """Coverage hand-off for the drone planner (D27): sampled exposed search-cell faces as
    [x, y, z, nx, ny, nz, ground_owned, ground_dense]. Written separately, not in plan.json."""

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("residual")
        d["schema"] = "hsc.scanplan/0-experimental"
        return d


def ground_owned(
    centres: NDArray[np.float64], normals: NDArray[np.float64], reach_m: float = 6.0
) -> NDArray[np.bool_]:
    """Faces a ground robot owns when a drone shares the job (D27): down-facing at any height
    (the drone never flies under the object) and side-facing below ``reach_m``."""
    nz = normals[:, 2]
    return (nz < -0.5) | ((np.abs(nz) <= 0.5) & (centres[:, 2] < reach_m))


def search_mask(env: Envelope, grow_m: float = 2.0) -> NDArray[np.bool_]:
    """Candidate cells plus unresolved cells within grow_m of a candidate cell (3-D grid)."""
    return _expanded(env, env.survey, grow_m)


def collision_mask(env: Envelope) -> NDArray[np.bool_]:
    """Protect low obstacles and nearby uncertainty independently of target expansion."""
    return _expanded(env, env.clearance, 2.0)


def _expanded(env: Envelope, evidence: NDArray[np.int8], grow_m: float) -> NDArray[np.bool_]:
    cls = evidence.reshape(env.grid.shape)
    cand = cls == CANDIDATE
    near = cand.copy()
    for _ in range(max(1, round(grow_m / env.grid.pitch_m))):
        near = dilate(near)
    return cand | (near & (cls == UNRESOLVED))


def dilate(m: NDArray[np.bool_]) -> NDArray[np.bool_]:
    """6-neighbour binary dilation without wrap-around."""
    out = m.copy()
    out[1:] |= m[:-1]
    out[:-1] |= m[1:]
    out[:, 1:] |= m[:, :-1]
    out[:, :-1] |= m[:, 1:]
    out[:, :, 1:] |= m[:, :, :-1]
    out[:, :, :-1] |= m[:, :, 1:]
    return out


def _faces(
    env: Envelope, occ: NDArray[np.bool_], open_: NDArray[np.bool_]
) -> tuple[NDArray[np.int64], NDArray[np.int64]]:
    """(cell ijk, direction index) of each face between an occupied cell and an `open_` cell."""
    shape = np.array(env.grid.shape)
    ijk = np.argwhere(occ)
    cells = []
    dirs = []
    for k, d in enumerate(FACE_DIRS):
        nb = ijk + d
        inside = np.all((nb >= 0) & (nb < shape), axis=1)
        ok = np.zeros(len(ijk), bool)
        ok[inside] = open_[tuple(nb[inside].T)]
        cells.append(ijk[ok])
        dirs.append(np.full(ok.sum(), k))
    return np.concatenate(cells), np.concatenate(dirs)


def exposed_faces(
    env: Envelope, occ: NDArray[np.bool_]
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Centres and outward normals of search-cell faces next to ruled-out or unresolved space."""
    cls = env.survey.reshape(env.grid.shape)
    cells, dirs = _faces(env, occ, ~occ & (cls != 0))
    g = env.grid
    n = FACE_DIRS[dirs].astype(float)
    return np.asarray(g.origin_m) + g.pitch_m * cells + 0.5 * g.pitch_m * n, n


def occupied_surface(
    env: Envelope, occ: NDArray[np.bool_]
) -> tuple[NDArray[np.float64], NDArray[np.int64]]:
    """Triangle mesh of the boundary of the occupied cells (two triangles per face)."""
    cells, dirs = _faces(env, occ, ~occ)
    if not len(cells):
        return np.zeros((0, 3)), np.zeros((0, 3), np.int64)
    g = env.grid
    h = 0.5 * g.pitch_m
    n = FACE_DIRS[dirs].astype(float)
    c = np.asarray(g.origin_m) + g.pitch_m * cells + h * n
    a = np.argmax(np.abs(n), axis=1)
    u = np.zeros_like(c)
    v = np.zeros_like(c)
    u[np.arange(len(c)), (a + 1) % 3] = h
    v[np.arange(len(c)), (a + 2) % 3] = h
    verts = np.stack([c - u - v, c + u - v, c + u + v, c - u + v], 1).reshape(-1, 3)
    k = 4 * np.arange(len(c))[:, None]
    tris = np.concatenate([k + [0, 1, 2], k + [0, 2, 3]]).astype(np.int64)
    return verts, tris


def _near_mask(
    col: NDArray[np.bool_], origin: tuple[float, ...], pitch: float, xy: NDArray[np.float64],
    r: float,
) -> NDArray[np.bool_]:  # fmt: skip
    """True where any True cell of a 2-D grid lies within r (plus half a cell diagonal) of xy."""
    pts = np.argwhere(col)
    if not len(pts):
        return np.zeros(len(xy), bool)
    centres = np.asarray(origin[:2]) + pitch * pts
    out = np.zeros(len(xy), bool)
    reach = r + pitch * 0.71
    for s in range(0, len(xy), 1024):
        d = np.linalg.norm(xy[s : s + 1024, None, :] - centres[None], axis=2)
        out[s : s + 1024] = (d <= reach).any(axis=1)
    return out


def floor_free(
    env: Envelope, occ: NDArray[np.bool_], plat: Platform, p: PlanParams, xy: NDArray[np.float64]
) -> NDArray[np.bool_]:
    """Can the base sit or drive at xy: inside the walls, clear of low search cells."""
    g = env.grid
    r = plat.body_radius_m + p.clearance_m
    lim = np.array([40.0, 36.0]) - r
    ok = np.all(np.abs(xy) <= lim, axis=1)
    for px, py in p.landing_pads:
        ok &= np.hypot(xy[:, 0] - px, xy[:, 1] - py) > 0.4 + r + 0.36
    if p.exclusion_disk is not None:
        x, y, radius = p.exclusion_disk
        # Round up the half-diagonal on the 0.5 m floor grid.
        ok &= np.hypot(xy[:, 0] - x, xy[:, 1] - y) > radius + r + 0.36
    top = plat.body_height_m + p.clearance_m
    kz = int(math.ceil((top - (g.origin_m[2] - g.pitch_m / 2)) / g.pitch_m))
    col = occ[:, :, : max(kz, 1)].any(axis=2)
    ok &= ~_near_mask(col, g.origin_m, g.pitch_m, xy, r)
    pad = np.linalg.norm(xy[:, None, :] - DRONE_PADS_XY[None], axis=2).min(axis=1)
    ok &= pad > r + PAD_RADIUS_M
    return ok


def _column_free(
    map_scene: MeshScene, space: tuple[Envelope, NDArray[np.bool_]], plat: Platform,
    p: PlanParams, xyz: NDArray[np.float64],
) -> NDArray[np.bool_]:  # fmt: skip
    """The raised mast and head stay clear of search cells and the map (catwalks, crane)."""
    env, occ = space
    g = env.grid
    shape = np.array(g.shape)
    ok = np.ones(len(xyz), bool)
    r = plat.mast_radius_m + p.clearance_m
    n = math.ceil(r / g.pitch_m)
    for i, s in enumerate(xyz):
        zs = np.arange(plat.body_height_m, s[2] + 0.31, 0.25)
        pts = np.column_stack([np.full(len(zs), s[0]), np.full(len(zs), s[1]), zs])
        if (map_scene.distance(pts) < r).any():
            ok[i] = False
            continue
        k = np.floor((pts - np.asarray(g.origin_m) + g.pitch_m / 2) / g.pitch_m).astype(int)
        lo = np.clip(k.min(0) - n, 0, shape - 1)
        hi = np.clip(k.max(0) + n, 0, shape - 1)
        if occ[lo[0] : hi[0] + 1, lo[1] : hi[1] + 1, lo[2] : hi[2] + 1].any():
            ok[i] = False
    return ok


def plan(
    hmap: HangarMap, env: Envelope, plat: Platform, scanner: Scanner, p: PlanParams | None = None
) -> ScanPlan:
    p = p or PlanParams()
    occ = search_mask(env)
    if not occ.any():
        return ScanPlan(plat.id, scanner.id, scanner.step_rad, [], [], [], HOME_XY, 0, 0.0, 0.0,
                        ["no search cells: nothing to scan"])  # fmt: skip
    centres, normals = exposed_faces(env, occ)
    rng0 = np.random.default_rng([p.seed, 1])
    pick0 = rng0.choice(len(centres), min(len(centres), p.target_samples), replace=False)
    all_c, all_n = centres[pick0], normals[pick0]
    if p.access == "ground":
        keep = ground_owned(centres, normals, p.ground_reach_m)
        centres, normals = centres[keep], normals[keep]
    rng = np.random.default_rng(p.seed)
    if len(centres) > p.target_samples:
        pick = rng.choice(len(centres), p.target_samples, replace=False)
        centres, normals = centres[pick], normals[pick]
    sv, st = occupied_surface(env, occ)
    vis_scene = MeshScene()
    vis_scene.add_mesh(hmap.vertices, hmap.triangles, "map")
    vis_scene.add_mesh(sv, st, "search")
    map_scene = hmap.scene()

    blocked = collision_mask(env)
    xyz = candidate_stations(map_scene, env, occ, plat, p)
    n = len(centres)
    if not len(xyz):
        return ScanPlan(plat.id, scanner.id, scanner.step_rad, [], [], [], HOME_XY, n, 0.0, 0.0,
                        ["no collision-free station"])  # fmt: skip
    dense, seen = visibility(vis_scene, xyz, (centres, normals), scanner, p)

    wins = [scan_window(xyz[i], centres[seen[i]], p.window_margin_deg) for i in range(len(xyz))]
    station_s = np.array([scanner.window_s(w) + scanner.setup_s + _mast_s(plat, xyz[i])
                          for i, w in enumerate(wins)])  # fmt: skip
    if p.budget_s is None:
        chosen = _greedy(dense, seen, p, n)
    elif p.fill or p.compact:
        q = quality(vis_scene, xyz, (centres, normals), scanner, p)
        if p.compact:
            # Expected samples per surface area scale with inverse spacing squared.
            q *= q
        chosen = _greedy_budget(env, blocked, plat, p, (xyz, dense, station_s, q))
    else:
        chosen = _greedy_budget(env, blocked, plat, p, (xyz, dense, station_s, None))

    got_dense = dense[chosen].any(0) if chosen else np.zeros(n, bool)
    got_seen = seen[chosen].any(0) if chosen else np.zeros(n, bool)
    residual = _residual(vis_scene, xyz[chosen], (all_c, all_n), scanner, p)
    tour = _tour(env, blocked, plat, p, xyz[chosen])
    out = []
    for k, j in enumerate(tour.order):
        c = chosen[j]
        win = wins[c]
        rays = int(
            math.radians(win[1] - win[0]) * math.radians(win[3] - win[2]) / scanner.step_rad**2
        )
        out.append(Station(k, (float(xyz[c][0]), float(xyz[c][1]), float(xyz[c][2])), win, rays,
                           int(dense[c].sum()), int(seen[c].sum())))  # fmt: skip
    est = float(station_s[chosen].sum() + (sum(tour.legs) + tour.back_m) / plat.drive_mps)
    notes = [f"{len(xyz)} collision-free candidate stations, {n} target faces ({p.access})"]
    if p.budget_s is not None:
        notes.append(f"time box {p.budget_s / 60:.1f} min, planned {est / 60:.1f} min")
    return ScanPlan(
        plat.id, scanner.id, scanner.step_rad, out, tour.legs, tour.paths, HOME_XY, n,
        float(got_dense.mean()), float(got_seen.mean()), notes, residual,
        tour.back_m, tour.back_path, est,
    )  # fmt: skip


def _mast_s(plat: Platform, xyz: NDArray[np.float64]) -> float:
    return plat.mast_s if xyz[2] > plat.body_height_m + 0.3 else 0.0


def _greedy(dense: NDArray[np.bool_], seen: NDArray[np.bool_], p: PlanParams, n: int) -> list[int]:
    """Untimed set cover: most new dense faces first, until a station adds under min_gain."""
    chosen: list[int] = []
    got_dense = np.zeros(n, bool)
    got_seen = np.zeros(n, bool)
    while len(chosen) < p.max_stations:
        gain = (dense & ~got_dense).sum(1) + 0.1 * (seen & ~got_seen).sum(1)
        best = int(np.argmax(gain))
        if gain[best] < p.min_gain * n:
            break
        chosen.append(best)
        got_dense |= dense[best]
        got_seen |= seen[best]
    return chosen


def _greedy_budget(
    env: Envelope, occ: NDArray[np.bool_], plat: Platform, p: PlanParams,
    cand: tuple[NDArray[np.float64], NDArray[np.bool_], NDArray[np.float64],
                NDArray[np.float32] | None],
) -> list[int]:  # fmt: skip
    """Time-boxed cover: new dense faces per second of (station time + straight walk from the
    nearest chosen point), re-toured on the floor grid with the walk home after each pick. A
    pick that breaks the box is skipped; the next eight by rate are tried before stopping.
    With view quality ``q`` (station x face), the gain is the rise in summed face value
    1 - prod(1 - q), stopping when a station adds under min_gain/10 of the faces."""
    xyz, dense, station_s, q = cand
    assert p.budget_s is not None
    chosen: list[int] = []
    got = np.zeros(dense.shape[1], bool)
    miss = np.ones(dense.shape[1], np.float32)  # prod(1 - q) over chosen stations
    blocked = np.zeros(len(xyz), bool)
    while len(chosen) < p.max_stations:
        anchors = np.vstack([np.array([HOME_XY]), xyz[chosen, :2]])
        walk = np.linalg.norm(xyz[:, None, :2] - anchors[None], axis=2).min(1) / plat.drive_mps
        if q is None:
            gain = (dense & ~got).sum(1).astype(float)
        else:
            gain = (q * miss[None]).sum(1).astype(float)
            gain[gain < 0.1 * p.min_gain * dense.shape[1]] = 0.0
        rate = np.where(blocked | (gain <= 0), -1.0, gain / (station_s + walk + p.stop_penalty_s))
        rate[chosen] = -1.0
        picked = None
        for c in np.argsort(-rate)[:8]:
            if rate[c] <= 0:
                break
            trial = [*chosen, int(c)]
            tour = _tour(env, occ, plat, p, xyz[trial])
            total = station_s[trial].sum() + (sum(tour.legs) + tour.back_m) / plat.drive_mps
            if total <= p.budget_s:
                picked = int(c)
                break
            blocked[c] = True
        if picked is None:
            break
        chosen.append(picked)
        got |= dense[picked]
        if q is not None:
            miss *= 1 - q[picked]
    return chosen


def quality(
    scene: MeshScene, stations: NDArray[np.float64],
    targets: tuple[NDArray[np.float64], NDArray[np.float64]], scanner: Scanner, p: PlanParams,
) -> NDArray[np.float32]:  # fmt: skip
    """Per station and target face: view quality in [0, 1], ``quality_spacing_mm`` over the
    expected point spacing (range and incidence), 0 where unseen."""
    centres, normals = targets
    out = np.zeros((len(stations), len(centres)), np.float32)
    probe = centres + 0.02 * normals
    for i, s in enumerate(stations):
        d = probe - s
        r = np.linalg.norm(d, axis=1)
        u = d / r[:, None]
        cos = -(u * normals).sum(1)
        el = np.degrees(np.arcsin(np.clip(u[:, 2], -1, 1)))
        in_fov = (el >= scanner.el_min_deg) & (el <= scanner.el_max_deg)
        idx = np.flatnonzero((cos > p.min_cos) & (r < scanner.max_range_m) & (r > 0.6) & in_fov)
        if not len(idx):
            continue
        hits = scene.cast(np.broadcast_to(s, (len(idx), 3)), u[idx])
        ok = idx[hits.t >= r[idx] - 0.03]
        spacing_mm = 1000 * scanner.step_rad * r[ok] / np.sqrt(cos[ok])
        out[i, ok] = np.clip(p.quality_spacing_mm / spacing_mm, 0.0, p.quality_max)
    return out


def _residual(
    vis_scene: MeshScene, stations: NDArray[np.float64],
    faces: tuple[NDArray[np.float64], NDArray[np.float64]], scanner: Scanner, p: PlanParams,
) -> list[list[float]]:  # fmt: skip
    """Rows [x, y, z, nx, ny, nz, ground_owned, ground_dense] for the drone planner."""
    centres, normals = faces
    if len(stations):
        dense = visibility(vis_scene, stations, (centres, normals), scanner, p)[0].any(0)
    else:
        dense = np.zeros(len(centres), bool)
    owned = ground_owned(centres, normals, p.ground_reach_m)
    rows = np.column_stack([np.round(centres, 3), np.round(normals, 3), owned, dense])
    return rows.tolist()


def candidate_stations(
    map_scene: MeshScene, env: Envelope, occ: NDArray[np.bool_], plat: Platform, p: PlanParams
) -> NDArray[np.float64]:
    g = env.grid
    ijk = np.argwhere(occ)
    blocked = collision_mask(env)
    o = np.asarray(g.origin_m)
    lo = o[:2] + g.pitch_m * ijk[:, :2].min(0) - 25
    hi = o[:2] + g.pitch_m * ijk[:, :2].max(0) + 25
    xs = np.arange(max(lo[0], -39.0), min(hi[0], 39.0), p.station_grid_m)
    ys = np.arange(max(lo[1], -35.0), min(hi[1], 35.0), p.station_grid_m)
    xy = np.stack(np.meshgrid(xs, ys, indexing="ij"), -1).reshape(-1, 2)
    if plat.overhead:
        top = o[2] + g.pitch_m * (ijk[:, 2].max() + 0.5)
        zs = [z for z in plat.heads_m if z > top + p.clearance_m + 1.0] or [max(plat.heads_m)]
        xyz = np.array([(x, y, z) for x, y in xy for z in zs])
        k = np.floor((xyz - o + g.pitch_m / 2) / g.pitch_m).astype(int)
        inside = np.all((k >= 0) & (k < np.array(g.shape)), axis=1)
        ok = np.ones(len(xyz), bool)
        ok[inside] = ~blocked[tuple(k[inside].T)]
        ok &= map_scene.distance(xyz) > 1.0
        return xyz[ok]
    xy = xy[floor_free(env, blocked, plat, p, xy)]
    xy = xy[_reachable(env, blocked, plat, p, xy)]
    xyz = np.array([(x, y, h) for x, y in xy for h in plat.heads_m]).reshape(-1, 3)
    tall = xyz[:, 2] > plat.body_height_m + 0.3
    if tall.any():
        ok = np.ones(len(xyz), bool)
        ok[tall] = _column_free(map_scene, (env, blocked), plat, p, xyz[tall])
        xyz = xyz[ok]
    return xyz


def _reachable(
    env: Envelope, occ: NDArray[np.bool_], plat: Platform, p: PlanParams, xy: NDArray[np.float64]
) -> NDArray[np.bool_]:
    """Stations the base can drive to from home on the 0.5 m floor grid (8-connected flood
    fill). Without this the planner can pick a free pocket enclosed by the object, e.g.
    between landing gear, which no route reaches."""
    s = _FloorGrid.step
    xs = np.arange(-39.75, 40.0, s)
    ys = np.arange(-35.75, 36.0, s)
    grid = np.stack(np.meshgrid(xs, ys, indexing="ij"), -1).reshape(-1, 2)
    free = floor_free(env, occ, plat, p, grid).reshape(len(xs), len(ys))

    def cell(x: float, y: float) -> tuple[int, int]:
        i = min(max(round((x - xs[0]) / s), 0), len(xs) - 1)
        return i, min(max(round((y - ys[0]) / s), 0), len(ys) - 1)

    seen = np.zeros_like(free)
    stack = [cell(*HOME_XY)]
    seen[stack[0]] = True
    while stack:
        i, j = stack.pop()
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                a, b = i + di, j + dj
                if 0 <= a < len(xs) and 0 <= b < len(ys) and free[a, b] and not seen[a, b]:
                    seen[a, b] = True
                    stack.append((a, b))
    # A 2 m station sits between 0.5 m floor cells, so accept any reached cell next to it
    # (the route planner snaps the same way).
    near = np.zeros_like(seen)
    near[1:-1, 1:-1] = np.lib.stride_tricks.sliding_window_view(seen, (3, 3)).any((2, 3))
    return np.array([bool(near[cell(x, y)]) for x, y in xy], bool)


def visibility(
    scene: MeshScene, stations: NDArray[np.float64],
    targets: tuple[NDArray[np.float64], NDArray[np.float64]], scanner: Scanner, p: PlanParams,
) -> tuple[NDArray[np.bool_], NDArray[np.bool_]]:  # fmt: skip
    """Per station and target face (centres, normals): dense (spacing at most good_spacing) and
    seen (in range, unblocked)."""
    centres, normals = targets
    dense = np.zeros((len(stations), len(centres)), bool)
    seen = np.zeros_like(dense)
    probe = centres + 0.02 * normals
    for i, s in enumerate(stations):
        d = probe - s
        r = np.linalg.norm(d, axis=1)
        u = d / r[:, None]
        cos = -(u * normals).sum(1)
        el = np.degrees(np.arcsin(np.clip(u[:, 2], -1, 1)))
        in_fov = (el >= scanner.el_min_deg) & (el <= scanner.el_max_deg)
        idx = np.flatnonzero((cos > p.min_cos) & (r < scanner.max_range_m) & (r > 0.6) & in_fov)
        if not len(idx):
            continue
        hits = scene.cast(np.broadcast_to(s, (len(idx), 3)), u[idx])
        ok = idx[hits.t >= r[idx] - 0.03]
        seen[i, ok] = True
        spacing_mm = 1000 * scanner.step_rad * r[ok] / np.sqrt(cos[ok])
        dense[i, ok[spacing_mm <= p.good_spacing_mm]] = True
    return dense, seen


def scan_window(
    s: NDArray[np.float64], pts: NDArray[np.float64], margin: float
) -> tuple[float, float, float, float]:
    """Smallest az/el box (degrees, levelled frame) holding the station's seen targets."""
    if not len(pts):
        return (0.0, 0.0, 0.0, 0.0)
    d = pts - s
    az = np.sort(np.degrees(np.arctan2(d[:, 1], d[:, 0])))
    el = np.degrees(np.arctan2(d[:, 2], np.hypot(d[:, 0], d[:, 1])))
    gaps = np.diff(np.concatenate([az, [az[0] + 360]]))
    k = int(np.argmax(gaps))
    lo = az[(k + 1) % len(az)]
    hi = az[k] if az[k] >= lo else az[k] + 360
    lo, hi = lo - margin, hi + margin
    if hi - lo >= 360 - 2 * margin:
        lo, hi = -180.0, 180.0
    return (
        float(lo),
        float(hi),
        float(max(el.min() - margin, -60)),
        float(min(el.max() + margin, 90)),
    )


@dataclass
class Tour:
    order: list[int]
    legs: list[float]
    paths: list[list[tuple[float, float]]]
    back_m: float = 0.0
    """From the last station back home."""
    back_path: list[tuple[float, float]] = field(default_factory=list)


def pad_approach(
    route: list[int],
    nodes: NDArray[np.float64],
    dist: NDArray[np.float64],
    pads: tuple[tuple[float, float], ...],
    margin: float,
) -> list[int]:
    """Reverse the cheapest suffix with a clear final chord. The floor grid protects the walk."""
    if not pads or not route:
        return route
    offsets = np.asarray(pads) - nodes[0]

    def clear(i: int) -> bool:
        leg = nodes[i] - nodes[0]
        u = np.clip(offsets @ leg / max(1e-12, float(leg @ leg)), 0, 1)
        return bool(np.all(np.linalg.norm(offsets - u[:, None] * leg, axis=1) >= margin))

    if clear(route[-1]):
        return route

    # Only the edge entering the suffix and the edge back to home change.
    def cost(i: int) -> float:
        before = route[i - 1] if i else 0
        return float(dist[before, route[-1]] + dist[route[i], 0] - dist[before, route[i]])

    cut = min((i for i, j in enumerate(route) if clear(j)), key=cost, default=None)
    return route if cut is None else route[:cut] + route[cut:][::-1]


def shorten_loop(order: list[int], dist: NDArray[np.float64]) -> list[int]:
    """Best improving 2-opt move on a symmetric floor metric, including both home legs."""
    loop = [0, *order, 0]
    while True:
        saving = 1e-8
        move = None
        for i in range(1, len(loop) - 2):
            a, b = loop[i - 1], loop[i]
            for j in range(i + 1, len(loop) - 1):
                c, d = loop[j], loop[j + 1]
                delta = dist[a, b] + dist[c, d] - dist[a, c] - dist[b, d]
                if delta > saving:
                    saving, move = delta, (i, j)
        if move is None:
            return loop[1:-1]
        left, right = move
        loop[left : right + 1] = reversed(loop[left : right + 1])


def _tour(
    env: Envelope, occ: NDArray[np.bool_], plat: Platform, p: PlanParams, pts: NDArray[np.float64]
) -> Tour:
    """Nearest-neighbour order from home and back, with floor-grid paths (straight lines when
    overhead)."""
    if not len(pts):
        return Tour([], [], [])
    nodes = np.vstack([np.array([HOME_XY]), pts[:, :2]])
    grid = None
    if plat.overhead:
        dist = np.linalg.norm(nodes[:, None] - nodes[None], axis=2)
    else:
        grid = _FloorGrid(env, occ, plat, p, nodes)
        dist = grid.dist
    order: list[int] = []
    legs: list[float] = []
    paths: list[list[tuple[float, float]]] = []
    cur = 0
    left = set(range(1, len(nodes)))
    while left:
        nxt = min(left, key=lambda j: dist[cur, j])
        order.append(nxt)
        left.remove(nxt)
        cur = nxt
    if p.compact:
        order = shorten_loop(order, dist)
    order = pad_approach(
        order, nodes, dist, p.landing_pads, plat.body_radius_m + 0.4 + p.clearance_m
    )
    cur = 0
    for nxt in order:
        legs.append(float(dist[cur, nxt]))
        if grid is None:
            paths.append([(float(nodes[cur][0]), float(nodes[cur][1])),
                          (float(nodes[nxt][0]), float(nodes[nxt][1]))])  # fmt: skip
        else:
            paths.append(grid.path(cur, nxt))
        cur = nxt
    if grid is None:
        back = [(float(nodes[cur][0]), float(nodes[cur][1])), (HOME_XY[0], HOME_XY[1])]
    else:
        back = grid.path(cur, 0)
    return Tour([j - 1 for j in order], legs, paths, float(dist[cur, 0]), back)


class _FloorGrid:
    """8-connected Dijkstra on a 0.5 m floor grid of places the base may occupy."""

    step = 0.5

    def __init__(
        self, env: Envelope, occ: NDArray[np.bool_], plat: Platform, p: PlanParams,
        nodes: NDArray[np.float64],
    ) -> None:  # fmt: skip
        s = self.step
        self.xs = np.arange(-39.75, 40.0, s)
        self.ys = np.arange(-35.75, 36.0, s)
        xy = np.stack(np.meshgrid(self.xs, self.ys, indexing="ij"), -1).reshape(-1, 2)
        free = floor_free(env, occ, plat, p, xy).reshape(len(self.xs), len(self.ys))
        self.cells = [
            (int(round((x - self.xs[0]) / s)), int(round((y - self.ys[0]) / s))) for x, y in nodes
        ]
        for c in self.cells:
            free[c] = True  # stations and home were checked; snap tolerance
        nbrs = [(dx, dy, s * math.hypot(dx, dy)) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                if dx or dy]  # fmt: skip
        shape = free.shape
        self.parents: list[NDArray[np.int64]] = []
        self.dist = np.full((len(nodes), len(nodes)), np.inf)
        for a, src in enumerate(self.cells):
            dist = np.full(shape, np.inf)
            parent = np.full(shape, -1, np.int64)
            dist[src] = 0.0
            heap = [(0.0, src)]
            while heap:
                d, (i, j) = heapq.heappop(heap)
                if d > dist[i, j]:
                    continue
                for dx, dy, w in nbrs:
                    ii, jj = i + dx, j + dy
                    if 0 <= ii < shape[0] and 0 <= jj < shape[1] and free[ii, jj]:
                        nd = d + w
                        if nd < dist[ii, jj]:
                            dist[ii, jj] = nd
                            parent[ii, jj] = i * shape[1] + j
                            heapq.heappush(heap, (nd, (ii, jj)))
            self.dist[a] = [dist[c] for c in self.cells]
            self.parents.append(parent)

    def path(self, a: int, b: int) -> list[tuple[float, float]]:
        parent = self.parents[a]
        ny = parent.shape[1]
        i, j = self.cells[b]
        out = [(float(self.xs[i]), float(self.ys[j]))]
        while (i, j) != self.cells[a]:
            k = int(parent[i, j])
            if k < 0:
                break
            i, j = divmod(k, ny)
            out.append((float(self.xs[i]), float(self.ys[j])))
        return out[::-1]
