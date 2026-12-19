"""Conservative silhouette carve. See README.md in this folder for the rules.

Reads only the hangar map, the installation and the measurements (E1). No Sim import.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np
from numpy.typing import NDArray

from hangar.artifacts import (
    CANDIDATE,
    CHANGE,
    EXCLUDED,
    NO_CHANGE,
    NO_DATA,
    RULED_OUT,
    UNRESOLVED,
    Envelope,
    GridSpec,
    Installation,
    Measurements,
    Region,
)
from hangar.artifacts.measurements import map_features
from hangar.kernel.camera import Camera, pixel_centre
from hangar.kernel.coverage import IN_VOLUME, NODE_STATUS, STRUCTURE, sample_volume
from hangar.kernel.raycast import MeshScene
from hangar.site import HALL, HangarMap

from .floor import MARGIN_PX, MIN_VIEWS, FloorView, clear_cells
from .registration import register

F64 = NDArray[np.float64]
NEAR_M = 0.05
RECOVERY_COVER_FRACTION = 0.9


@dataclass(frozen=True)
class CarveParams:
    pitch_m: float = 0.5
    structure_margin_m: float = 0.05
    """Nodes this close to a map triangle are EXCLUDED as structure."""
    min_support: int = 3
    """Supporting views for CANDIDATE. 3 vs 2 cut 787 regions 88 -> 31 at equal retention."""
    min_contradictions: int = 1
    crane_margin_px: int = 2
    """Dilation of the reported crane silhouettes, in mask pixels, for position error."""
    gap_m: float = 1.0
    exclude_inside: bool = True
    """Also exclude nodes inside closed map meshes. Off for a closed analytic hall shell."""
    seen_empty_views: int = 2
    """Rule out an unresolved cell that at least this many cameras view cleanly (window fully
    in frame, no NO_DATA) while none sees any change ("seen empty", E-7). 0 turns it off."""


# --- pyramids --------------------------------------------------------------------------------


def _reduce(a: NDArray, op: str, pad: float | bool) -> NDArray:
    h, w = a.shape
    if h % 2 or w % 2:
        a = np.pad(a, ((0, h % 2), (0, w % 2)), constant_values=pad)
    q = a.reshape(a.shape[0] // 2, 2, a.shape[1] // 2, 2)
    return q.min(axis=(1, 3)) if op == "min" else q.max(axis=(1, 3))


@dataclass(frozen=True)
class _Pyramids:
    change: list[NDArray[np.bool_]]
    """Any CHANGE in the block."""
    dirty: list[NDArray[np.bool_]]
    """Any pixel that is not NO_CHANGE (CHANGE or NO_DATA) in the block."""
    range_min: list[NDArray[np.float32]]
    """Smallest expected map range in the block."""

    @staticmethod
    def build(mask: NDArray[np.uint8], expected: NDArray[np.float32]) -> _Pyramids:
        ch, di, rm = [mask == CHANGE], [mask != NO_CHANGE], [expected]
        while ch[-1].shape[0] > 1 or ch[-1].shape[1] > 1:
            # Padding is conservative: padded pixels are dirty and at range 0.
            ch.append(_reduce(ch[-1], "max", False))
            di.append(_reduce(di[-1], "max", True))
            rm.append(_reduce(rm[-1], "min", 0.0))
        return _Pyramids(ch, di, rm)

    def query(
        self, i0: NDArray[np.int64], i1: NDArray[np.int64], j0: NDArray[np.int64],
        j1: NDArray[np.int64],
    ) -> tuple[NDArray[np.bool_], NDArray[np.bool_], NDArray[np.float32]]:  # fmt: skip
        """Any change, any dirty and min range over rows [i0, i1] x cols [j0, j1] (inclusive),
        read at the smallest level whose blocks cover the window in at most 2 x 2 blocks."""
        n = len(i0)
        any_ch = np.zeros(n, bool)
        any_di = np.zeros(n, bool)
        rmin = np.full(n, np.inf, np.float32)
        span = np.maximum(i1 - i0, j1 - j0) + 1
        level = np.ceil(np.log2(np.maximum(span, 1))).astype(np.int64)
        level = np.minimum(level, len(self.change) - 1)
        for lv in np.unique(level):
            sel = np.flatnonzero(level == lv)
            ch, di, rm = self.change[lv], self.dirty[lv], self.range_min[lv]
            rows = (i0[sel] >> lv, i1[sel] >> lv)
            cols = (j0[sel] >> lv, j1[sel] >> lv)
            for r in rows:
                for c in cols:
                    r_ = np.minimum(r, ch.shape[0] - 1)
                    c_ = np.minimum(c, ch.shape[1] - 1)
                    any_ch[sel] |= ch[r_, c_]
                    any_di[sel] |= di[r_, c_]
                    rmin[sel] = np.minimum(rmin[sel], rm[r_, c_])
        return any_ch, any_di, rmin


# --- expected background -----------------------------------------------------------------------


def expected_range(camera: Camera, scene: MeshScene, downsample: int) -> NDArray[np.float32]:
    """Map-only range image at the mask resolution (same ray convention as Sim)."""
    k = camera.intrinsics
    rows, cols = k.height_px // downsample, k.width_px // downsample
    jj, ii = np.meshgrid(np.arange(cols), np.arange(rows))
    origins, dirs = camera.pixel_to_ray(pixel_centre(jj.ravel(), ii.ravel()) * downsample)
    return scene.cast(origins, dirs).t.astype(np.float32).reshape(rows, cols)


def _sat(a: NDArray[np.bool_]) -> NDArray[np.int64]:
    """Summed-area table with a zero row and column in front."""
    out = np.zeros((a.shape[0] + 1, a.shape[1] + 1), np.int64)
    out[1:, 1:] = a.astype(np.int64).cumsum(0).cumsum(1)
    return out


def _window_sum(
    sat: NDArray[np.int64], i0: NDArray[np.int64], i1: NDArray[np.int64],
    j0: NDArray[np.int64], j1: NDArray[np.int64],
) -> NDArray[np.int64]:  # fmt: skip
    """Exact count over rows [i0, i1] x cols [j0, j1], inclusive."""
    return sat[i1 + 1, j1 + 1] - sat[i0, j1 + 1] - sat[i1 + 1, j0] + sat[i0, j0]


def crane_pixels(
    camera: Camera, hangar: HangarMap, crane_xs: list[float], downsample: int, margin_px: int
) -> NDArray[np.bool_]:
    """Mask pixels whose map ray first hits the crane at any reported crane position.

    Change there may be the crane moving, not the object, so those pixels are no evidence.
    """
    out: NDArray[np.bool_] | None = None
    for x in sorted(set(crane_xs)):
        m = hangar.with_crane_at(x)
        s = m.scene()
        k = camera.intrinsics
        rows, cols = k.height_px // downsample, k.width_px // downsample
        jj, ii = np.meshgrid(np.arange(cols), np.arange(rows))
        o, dirs = camera.pixel_to_ray(pixel_centre(jj.ravel(), ii.ravel()) * downsample)
        hits = s.cast(o, dirs)
        crane = np.zeros(len(hits.t), bool)
        ok = hits.primitive_id >= 0
        crane[ok] = m.crane[hits.primitive_id[ok]]
        crane = crane.reshape(rows, cols)
        out = crane if out is None else out | crane
    assert out is not None
    for _ in range(margin_px):  # 4-neighbour dilation
        d = out.copy()
        d[1:] |= out[:-1]
        d[:-1] |= out[1:]
        d[:, 1:] |= out[:, :-1]
        d[:, :-1] |= out[:, 1:]
        out = d
    return out


# --- per-camera evidence -----------------------------------------------------------------------


def camera_evidence(
    camera: Camera,
    mask: NDArray[np.uint8],
    expected: NDArray[np.float32],
    downsample: int,
    centres: F64,
    radius_m: float,
    near_structure: NDArray[np.bool_],
) -> tuple[NDArray[np.bool_], NDArray[np.bool_], NDArray[np.bool_], NDArray[np.bool_]]:
    """(views, supports, contradicts, clean views) for every cell centre."""
    n = len(centres)
    views = np.zeros(n, bool)
    supports = np.zeros(n, bool)
    contra = np.zeros(n, bool)
    clean_views = np.zeros(n, bool)
    rows, cols = mask.shape
    proj = camera.world_to_pixel(centres)
    front = proj.depth_m > NEAR_M + radius_m
    idx = np.flatnonzero(front)
    if not len(idx):
        return views, supports, contra, clean_views
    u = proj.uv[idx, 0] / downsample
    v = proj.uv[idx, 1] / downsample
    rng = proj.range_m[idx]
    r_px = radius_m * camera.intrinsics.f_px / proj.depth_m[idx] / downsample
    u0, u1, v0, v1 = u - r_px, u + r_px, v - r_px, v + r_px
    inside = (u1 >= 0) & (u0 < cols) & (v1 >= 0) & (v0 < rows)
    full = (u0 >= 0) & (u1 < cols) & (v0 >= 0) & (v1 < rows)
    centre_in = (u >= 0) & (u < cols) & (v >= 0) & (v < rows)

    keep = np.flatnonzero(inside)
    j0 = np.clip(np.floor(u0[keep]), 0, cols - 1).astype(np.int64)
    j1 = np.clip(np.floor(u1[keep]), 0, cols - 1).astype(np.int64)
    i0 = np.clip(np.floor(v0[keep]), 0, rows - 1).astype(np.int64)
    i1 = np.clip(np.floor(v1[keep]), 0, rows - 1).astype(np.int64)
    pyr = _Pyramids.build(mask, expected)
    _, _, rmin = pyr.query(i0, i1, j0, j1)
    any_ch = _window_sum(_sat(mask == CHANGE), i0, i1, j0, j1) > 0
    any_di = _window_sum(_sat(mask != NO_CHANGE), i0, i1, j0, j1) > 0

    ci = np.clip(np.floor(v[keep]), 0, rows - 1).astype(np.int64)
    cj = np.clip(np.floor(u[keep]), 0, cols - 1).astype(np.int64)
    view = centre_in[keep] & (expected[ci, cj] > rng[keep]) & (mask[ci, cj] != 255)
    sup = view & any_ch
    # Rays must cross the whole cell near interior structure; elsewhere (open space or the
    # solid hall shell) reaching the cell's near side is enough.
    far = np.where(near_structure[idx[keep]], rng[keep] + radius_m, rng[keep] - radius_m)
    con = full[keep] & ~any_di & (rmin > far)
    # A clean view sees the whole window in frame with no NO_DATA (E2); seen-empty counts these.
    clean = view & full[keep] & ~any_di

    cells = idx[keep]
    views[cells], supports[cells], contra[cells] = view, sup, con
    clean_views[cells] = clean
    return views, supports, contra, clean_views


# --- connected components ----------------------------------------------------------------------

_OFFSETS = [
    (dx, dy, dz)
    for dx in (-1, 0, 1)
    for dy in (-1, 0, 1)
    for dz in (-1, 0, 1)
    if (dx, dy, dz) > (0, 0, 0)
]


def _pair_slices(o: int, n: int) -> tuple[slice, slice]:
    return slice(max(0, -o), n - max(0, o)), slice(max(0, o), n - max(0, -o))


def components(occupied: NDArray[np.bool_]) -> NDArray[np.int64]:
    """26-connected labels on a 3-D boolean grid: -1 outside, else the smallest flat index in
    the component. Label propagation plus pointer jumping; no component is ever dropped."""
    shape = occupied.shape
    flat = np.where(occupied.ravel(), np.arange(occupied.size), -1).astype(np.int64)
    lab = flat.reshape(shape)
    big = np.iinfo(np.int64).max
    while True:
        before = lab.copy()
        for o in _OFFSETS:
            sa = tuple(_pair_slices(o[a], shape[a])[0] for a in range(3))
            sb = tuple(_pair_slices(o[a], shape[a])[1] for a in range(3))
            a, b = lab[sa], lab[sb]
            both = (a >= 0) & (b >= 0)
            m = np.where(both, np.minimum(a, b), big)
            lab[sa] = np.where(both, m, a)
            lab[sb] = np.where(both, m, lab[sb])
        f = lab.ravel()
        on = f >= 0
        while True:  # pointer jumping: a label is a cell of the same component
            nxt = f.copy()
            nxt[on] = f[f[on]]
            if np.array_equal(nxt, f):
                break
            f = nxt
        lab = f.reshape(shape)
        if np.array_equal(lab, before):
            return lab


def explain_away(
    grid: GridSpec,
    cls: NDArray[np.int8],
    supporters: list[tuple[F64, NDArray[np.bool_]]],
    min_support: int,
    gap_m: float,
) -> NDArray[np.int64]:
    """Return flat IDs with insufficient independent support behind other components.

    Freeze labels throughout, so downgrades do not depend on traversal order.
    Only a supporting camera can lose its vote.
    """
    labels = components((cls == CANDIDATE).reshape(grid.shape)).ravel()
    ids, counts = np.unique(labels[labels >= 0], return_counts=True)
    if len(ids) < 2:
        return np.empty(0, np.int64)
    other = np.flatnonzero((labels >= 0) & (labels != ids[counts.argmax()]))
    origin, pitch = np.asarray(grid.origin_m), grid.pitch_m
    independent = np.zeros(len(other), int)
    for eye, supports in supporters:
        active = np.flatnonzero(supports[other])
        target = other[active]
        delta = origin + pitch * np.stack(np.unravel_index(target, grid.shape), 1) - eye
        distance = np.linalg.norm(delta, axis=1)
        direction = delta / np.maximum(distance[:, None], 1e-12)
        blocked = np.zeros(len(active), bool)
        for step in np.arange(pitch / 2, distance.max(initial=0) - gap_m, pitch / 2):
            use = np.flatnonzero(~blocked & (step < distance - gap_m))
            if not len(use):
                break
            q = np.floor((eye + direction[use] * step - origin) / pitch + 0.5).astype(int)
            inside = np.all((q >= 0) & (q < grid.shape), axis=1)
            hit = labels[np.ravel_multi_index(tuple(q[inside].T), grid.shape)]
            blocked[use[inside]] = (hit >= 0) & (hit != labels[target[use[inside]]])
        independent[active] += ~blocked
    return other[independent < min_support]


def _regions(
    grid: GridSpec, cls: NDArray[np.int8], support: NDArray[np.uint8], centres: F64
) -> tuple[Region, ...]:
    lab = components((cls == CANDIDATE).reshape(grid.shape)).ravel()
    on = np.flatnonzero(lab >= 0)
    if not len(on):
        return ()
    _, inv = np.unique(lab[on], return_inverse=True)
    counts = np.bincount(inv)
    order = np.argsort(-counts, kind="stable")
    cell_v = grid.pitch_m**3
    half = grid.pitch_m / 2
    out = []
    for rank, k in enumerate(order, start=1):
        members = on[inv == k]
        p = centres[members]
        lo, hi = p.min(0) - half, p.max(0) + half
        c = p.mean(0)
        out.append(
            Region(
                rank,
                int(counts[k]),
                float(counts[k] * cell_v),
                (float(lo[0]), float(lo[1]), float(lo[2])),
                (float(hi[0]), float(hi[1]), float(hi[2])),
                (float(c[0]), float(c[1]), float(c[2])),
                float(support[members].mean()),
            )
        )
    return tuple(out)


SHELL_TOL_M = 0.05


def _near_interior_structure(hangar: HangarMap, centres: F64, radius_m: float) -> NDArray[np.bool_]:
    """Cells whose bounding sphere reaches map structure other than the hall shell.

    The shell (floor z = 0, the four walls and the roof planes of the gable hall) is a solid
    boundary: the part of a cell beyond it cannot hold the object, so a ray only has to reach
    the cell's near side there. Interior structure (decks, rails, crane, stairs) can hide open
    space inside a cell, so a ray must cross the whole cell. Shell triangles are those whose
    vertices all lie on the hall boundary within SHELL_TOL_M.
    """
    tv = hangar.vertices[hangar.triangles]
    x, y, z = tv[..., 0], tv[..., 1], tv[..., 2]
    on = (
        (np.abs(z) < SHELL_TOL_M)
        | (np.abs(np.abs(x) - HALL.half_x_m) < SHELL_TOL_M)
        | (np.abs(np.abs(y) - HALL.half_y_m) < SHELL_TOL_M)
        | (np.abs(z - HALL.roof_z(y)) < SHELL_TOL_M)
    )
    interior = ~on.all(1)
    if not interior.any():
        return np.zeros(len(centres), bool)
    s = MeshScene()
    s.add_mesh(hangar.vertices, hangar.triangles[interior], "interior structure")
    return s.distance(centres) < radius_m


# --- entry point -------------------------------------------------------------------------------


def _floor_review(
    grid: GridSpec, survey: NDArray[np.int8], points: F64, floor_views: list[FloorView]
) -> NDArray[np.int64]:
    floor = np.flatnonzero((survey == CANDIDATE) & (points[:, 2] == grid.origin_m[2]))
    counts = np.zeros(len(floor), np.uint8)
    for view in floor_views:
        counts += clear_cells(view, points[floor], grid.pitch_m)
    return floor[counts >= MIN_VIEWS]


def carve(
    hangar: HangarMap,
    installation: Installation,
    measurements: Measurements,
    params: CarveParams | None = None,
) -> Envelope:
    p = params or CarveParams()
    if measurements.installation != installation.name:
        raise ValueError(
            f"measurements are for {measurements.installation!r}, not {installation.name!r}"
        )
    scene = hangar.scene()
    vol = sample_volume(
        HALL,
        p.pitch_m,
        structure=scene if p.exclude_inside else None,
        structure_margin_m=p.structure_margin_m,
    )
    if not p.exclude_inside:
        near = np.flatnonzero(vol.status == IN_VOLUME)
        dist = scene.distance(vol.points[near])
        vol.status[near[dist < p.structure_margin_m]] = STRUCTURE
    xs, ys, zs = vol.axes
    grid = GridSpec((float(xs[0]), float(ys[0]), float(zs[0])), p.pitch_m, vol.shape)
    in_vol = vol.status == IN_VOLUME
    cells = np.flatnonzero(in_vol)
    centres = vol.points[cells]
    radius = p.pitch_m * math.sqrt(3) / 2
    near_structure = _near_interior_structure(hangar, centres, radius)

    n = len(vol.points)
    views = np.zeros(n, np.uint8)
    support = np.zeros(n, np.uint8)
    contra = np.zeros(n, np.uint8)
    clean = np.zeros(n, np.uint8)
    d = measurements.downsample
    crane_meta = measurements.meta.get("crane_x_m")
    crane_xs = [float(crane_meta["background"]), float(crane_meta["capture"])] if crane_meta else []
    # Only mask when the reported positions differ by more than the reporting noise.
    crane_moved = bool(crane_xs) and abs(crane_xs[0] - crane_xs[1]) > 3 * float(
        crane_meta.get("sigma_m", 0.0) if crane_meta else 0.0
    )
    floor_views = []
    calibration = {}
    supporters = []
    for cam in installation.kernel_cameras():
        mask = measurements.masks.get(cam.name)
        if mask is None:
            continue  # a camera with no frame gives no evidence (E2)
        fitted, report = register(
            cam, map_features(cam, scene, hangar.crane), measurements.landmarks.get(cam.name, {})
        )
        calibration[cam.name] = report
        if fitted is None:
            continue
        cam = fitted
        if crane_moved:
            mask = mask.copy()
            mask[crane_pixels(cam, hangar, crane_xs, d, p.crane_margin_px)] = NO_DATA
        exp = expected_range(cam, scene, d)
        if exp.shape != mask.shape:
            raise ValueError(f"{cam.name}: mask {mask.shape} vs expected {exp.shape}")
        vw, sp, ct, cl = camera_evidence(cam, mask, exp, d, centres, radius, near_structure)
        floor_views.append(FloorView(cam, mask, exp, d))
        views[cells] += vw
        support[cells] += sp
        votes = np.zeros(n, bool)
        votes[cells] = sp
        supporters.append((np.asarray(cam.pose.position), votes))
        contra[cells] += ct
        clean[cells] += cl

    cls = np.full(n, EXCLUDED, np.int8)
    c = np.full(len(cells), UNRESOLVED, np.int8)
    c[support[cells] >= p.min_support] = CANDIDATE
    c[contra[cells] >= p.min_contradictions] = RULED_OUT
    # One contradictory view is not enough to discard a multi-view detection
    # under residual registration and sampling error. Preserve the disagreement.
    conflict = (support[cells] >= p.min_support) & (contra[cells] == 1)
    if p.min_contradictions == 1:
        c[conflict] = UNRESOLVED
    # Seen empty: an opaque object in the cell projects change into the cell's window from
    # every camera that views it, also when the object stands in front of the cell. Cells
    # near the floor, walls and decks fail the contradiction test only because part of their
    # window lands on nearer structure; two clean views (window fully in frame, no NO_DATA)
    # with no change rule them out too. Residual risk: an object hidden behind structure over
    # its whole footprint in both views, or low-contrast object pixels read as NO_CHANGE.
    seen_empty = np.zeros(len(cells), bool)
    if p.seen_empty_views > 0:
        seen_empty = (
            (c == UNRESOLVED) & (clean[cells] >= p.seen_empty_views) & (support[cells] == 0)
        )
        c[seen_empty] = RULED_OUT
    cls[cells] = c

    downgraded = explain_away(grid, cls, supporters, p.min_support, p.gap_m)
    cls[downgraded] = UNRESOLVED
    # Freeze conservative acquisition and avoidance inputs before estimating the object.
    survey = cls.copy()
    clearance = cls.copy()
    survey_regions = _regions(grid, survey, support, vol.points)
    deferred = _floor_review(grid, survey, vol.points, floor_views)
    cls[deferred] = UNRESOLVED
    c = cls[cells]
    regions = _regions(grid, cls, support, vol.points) if len(deferred) else survey_regions
    n_vol = len(cells)
    n_cand = int((c == CANDIDATE).sum())
    n_open = n_cand + int((c == UNRESOLVED).sum())
    reason = None
    if n_cand == 0:
        reason = (
            "no candidate cells: the object is absent, hidden from every camera pair, or every "
            "view contradicts it (check lost or drifted cameras)"
        )
    elif n_open >= RECOVERY_COVER_FRACTION * n_vol:
        reason = (
            f"candidate plus unresolved cover {100 * n_open / n_vol:.1f}% of the search volume: "
            "too little evidence to localise"
        )
    method = {
        "name": "system.envelope.carve",
        "params": asdict(p),
        "calibration": calibration,
        "single_view_conflicts": int(conflict.sum()),
        "floor_review": dict(margin_px=MARGIN_PX, min_views=MIN_VIEWS, deferred=len(deferred)),
        "seen_empty_cells": int(seen_empty.sum()),
        "downgraded_cells": downgraded.tolist(),
        "downgraded_count": len(downgraded),
        "cell_radius_m": radius,
        "downsample": d,
        "excluded_reason": {str(k): name for k, name in NODE_STATUS.items() if k != IN_VOLUME},
        "node_counts": vol.counts(),
        "search_cells": n_vol,
        "crane_telemetry_available": bool(crane_xs),
        "crane_masked": crane_moved,
    }
    return Envelope(
        grid,
        cls,
        support,
        contra,
        views,
        regions,
        installation.name,
        method,
        reason,
        survey,
        survey_regions,
        clearance,
    )
