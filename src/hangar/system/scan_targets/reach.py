"""Reachability, ground/air assignment and value per patch (E-6). Truth-free.

A viewpoint is valid when it lies at a listed range from the patch centroid, within
MAX_INCIDENCE_DEG of its normal, in ruled-out (known empty) envelope space, at least CLEAR_M
from the map, and the sight line to the patch crosses only ruled-out cells and no map
triangle. Ground viewpoints also sit in a sensor height band on the floor or a catwalk deck;
air viewpoints anywhere above AIR_MIN_Z_M. Ground viewpoints are placed at the sensor
heights and horizontal ranges, since the scanner tilts; the prototype's 26 fixed directions
missed side patches whose centroid sat outside the narrow height band. So the drone gets what the ground robot can't
reach, not a cut by height. Spec: agents/research/envelope/scan-targets.md § Reachability.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from hangar.artifacts import Envelope
from hangar.artifacts.envelope import RULED_OUT
from hangar.kernel.raycast import MeshScene
from hangar.site import HALL

F64 = NDArray[np.float64]

AIR_RANGE_M = (1.0, 2.0, 3.0)
"""Drone standoffs: about the MotionCam-L working range (drone thread)."""
GROUND_RANGE_M = (1.0, 2.0, 4.0, 6.0, 8.0, 10.0)
"""Horizontal ranges for the ground scanner on Spot; 3 mm spacing assumed to hold to 10 m."""
MAX_INCIDENCE_DEG = 60.0
GROUND_Z_M = ((0.85, 1.15), (6.85, 7.15), (12.85, 13.15))
"""Scanner optical centre on Spot (body height +-0.15 m, assumed): floor, 6 m deck, 12 m deck."""
DECK_DEPTH_M = 1.95
"""Deck bands count only within this distance of a wall (the catwalks)."""
AIR_MIN_Z_M = 0.8
CLEAR_M = 0.5
"""Clearance from the map: about half the 0.85 m drone body (drone thread)."""
LOS_STOP_M = 0.75
"""Stop the sight-line check this far before the patch (the patch sits on candidate cells)."""
COARSE_MAX_M = 30.0
COARSE_MAX_INCIDENCE_DEG = 80.0
"""Second tier: 100 mm-class views from deck stations up to 30 m away, grazing allowed."""
DECK_STEP_M = 2.0
DECK_INSET_M = 1.2
DECK_Z_M = (7.0, 13.0)
HIGH_UNCERTAINTY_VALUE = 1.5
NEAR_WEIGHT_PER_M = 0.01
"""Best viewpoint = most head-on, less this per metre of range, so near beats far on ties."""

PARAMS = {
    "ground_range_m": list(GROUND_RANGE_M),
    "air_range_m": list(AIR_RANGE_M),
    "reach_max_incidence_deg": MAX_INCIDENCE_DEG,
    "ground_sensor_z_m": [list(b) for b in GROUND_Z_M],
    "deck_depth_m": DECK_DEPTH_M,
    "air_min_z_m": AIR_MIN_Z_M,
    "clearance_m": CLEAR_M,
    "ground_coarse": {
        "max_m": COARSE_MAX_M,
        "max_incidence_deg": COARSE_MAX_INCIDENCE_DEG,
        "stations": f"decks at {DECK_Z_M} m, every {DECK_STEP_M} m, {DECK_INSET_M} m from the wall",
    },
    "value": f"area_m2 x {HIGH_UNCERTAINTY_VALUE} if uncertainty is high, else area_m2",
}


def _directions() -> F64:
    d = np.array(
        [(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1) if x or y or z],
        float,
    )
    return d / np.linalg.norm(d, axis=1, keepdims=True)


def cell_class(env: Envelope, p: F64) -> NDArray[np.int64]:
    """Envelope class at points p, -1 outside the grid."""
    g = env.grid
    q = np.floor((p - np.array(g.origin_m)) / g.pitch_m + 0.5).astype(int)
    ok = np.all((q >= 0) & (q < np.array(g.shape)), -1)
    f = np.ravel_multi_index(tuple(np.clip(q, 0, np.array(g.shape) - 1).T), g.shape)
    return np.where(ok, env.cls[f], -1)


def _clear_path(env: Envelope, start: F64, u: F64, dist: F64, step: float) -> NDArray:
    """True where every sample from `step` to LOS_STOP_M short of the patch is ruled out."""
    ok = np.ones(len(start), bool)
    for s in np.arange(step, float(dist.max(initial=0.0)), step):
        on = s < dist - LOS_STOP_M
        ok &= ~on | (cell_class(env, start + u * s) == RULED_OUT)
    return ok


def deck_stations() -> F64:
    hx, hy = HALL.half_x_m - DECK_INSET_M, HALL.half_y_m - DECK_INSET_M
    xs = np.arange(-hx, hx + 1e-9, DECK_STEP_M)
    ys = np.arange(-hy, hy + 1e-9, DECK_STEP_M)
    ring = [(x, sy * hy) for x in xs for sy in (-1, 1)] + [
        (sx * hx, y) for y in ys for sx in (-1, 1)
    ]
    return np.array([(x, y, z) for z in DECK_Z_M for x, y in ring])


def deck_reach(env: Envelope, scene: MeshScene, c: F64, n: F64) -> list[list[float] | None]:
    """Most head-on deck station per patch within COARSE_MAX_M and the grazing limit."""
    st = deck_stations()
    out: list[list[float] | None] = [None] * len(c)
    cos_max = np.cos(np.radians(COARSE_MAX_INCIDENCE_DEG))
    for i in range(len(c)):
        v = st - c[i]
        d = np.linalg.norm(v, axis=1)
        cosang = (v @ n[i]) / d
        k = np.flatnonzero((d <= COARSE_MAX_M) & (cosang >= cos_max))
        if not len(k):
            continue
        u = -v[k] / d[k, None]
        ok = scene.cast(st[k], u).t > d[k] - 0.1
        ok &= _clear_path(env, st[k], u, d[k], 1.0)
        if ok.any():
            out[i] = st[k[ok][int(np.argmax(cosang[k][ok]))]].round(2).tolist()
    return out


def _valid(env: Envelope, scene: MeshScene, c: F64, n: F64, vps: F64) -> tuple[NDArray, F64]:
    """(valid, cosine to the normal) for viewpoints vps (P, V, 3) of patches c, n."""
    v = vps - c[:, None, :]
    dist = np.linalg.norm(v, axis=2)
    cos = np.einsum("pvk,pk->pv", v, n) / np.maximum(dist, 1e-9)
    flat = vps.reshape(-1, 3)
    valid = cos >= np.cos(np.radians(MAX_INCIDENCE_DEG))
    idx = np.flatnonzero(valid.ravel())
    if len(idx):
        p = flat[idx]
        free = (cell_class(env, p) == RULED_OUT) & (scene.distance(p) > CLEAR_M)
        idx = idx[free]
    if len(idx):
        start = flat[idx]
        d = dist.ravel()[idx]
        u = -v.reshape(-1, 3)[idx] / d[:, None]
        los = scene.cast(start, u).t > d - 0.1
        los &= _clear_path(env, start, u, d, env.grid.pitch_m / 2)
        idx = idx[los]
    out = np.zeros(valid.size, bool)
    out[idx] = True
    return out.reshape(valid.shape), cos


def _ground_viewpoints(c: F64) -> tuple[F64, NDArray]:
    """Scanner positions at each sensor height, GROUND_RANGE_M horizontally from the patch in
    16 azimuths; the scanner tilts, so only its height is fixed. Returns (vps, allowed)."""
    az = np.radians(np.arange(0, 360, 22.5))
    ring = np.array([(np.cos(a) * r, np.sin(a) * r) for a in az for r in GROUND_RANGE_M])
    heights = [(lo + hi) / 2 for lo, hi in GROUND_Z_M]
    vps = np.concatenate(
        [np.dstack([c[:, None, 0] + ring[:, 0], c[:, None, 1] + ring[:, 1],
                    np.full((len(c), len(ring)), h)]) for h in heights],
        axis=1,
    )  # fmt: skip
    wall = np.minimum(HALL.half_x_m - np.abs(vps[..., 0]), HALL.half_y_m - np.abs(vps[..., 1]))
    floor = vps[..., 2] < GROUND_Z_M[0][1]
    near = np.linalg.norm(vps - c[:, None, :], axis=2) <= max(GROUND_RANGE_M)
    return vps, near & (floor | (wall <= DECK_DEPTH_M))


def add_reach(patches: list[dict], env: Envelope, scene: MeshScene) -> dict[str, float]:
    """Add reach, assign and value to every patch in place; return value per assignment."""
    tally = {"ground": 0.0, "air": 0.0, "explore": 0.0}
    if not patches:
        return tally
    c = np.array([p["centroid_m"] for p in patches], float)
    n = np.array([p["normal"] for p in patches], float)
    dirs = _directions()
    air_vps = c[:, None, :] + (dirs[:, None, :] * np.array(AIR_RANGE_M)[None, :, None]).reshape(
        1, -1, 3
    )
    air, air_cos = _valid(env, scene, c, n, air_vps)
    air &= air_vps[..., 2] >= AIR_MIN_Z_M
    ground_vps, allowed = _ground_viewpoints(c)
    ground, ground_cos = _valid(env, scene, c, n, ground_vps)
    ground &= allowed
    deck = deck_reach(env, scene, c, n)
    for i, p in enumerate(patches):
        best: dict[str, list[float] | None] = {}
        for name, m, cos, vps in (
            ("ground", ground[i], ground_cos[i], ground_vps[i]),
            ("air", air[i], air_cos[i], air_vps[i]),
        ):
            d = np.linalg.norm(vps - c[i], axis=1)
            j = int(np.argmax(np.where(m, cos - NEAR_WEIGHT_PER_M * d, -9.0)))
            best[name] = vps[j].round(2).tolist() if m.any() else None
        best["ground_coarse"] = deck[i]
        p["reach"] = best
        p["assign"] = "ground" if best["ground"] else ("air" if best["air"] else "explore")
        high = p["uncertainty"] == "high"
        p["value"] = round(p["area_m2"] * (HIGH_UNCERTAINTY_VALUE if high else 1.0), 2)
        tally[p["assign"]] += p["value"]
    return tally
