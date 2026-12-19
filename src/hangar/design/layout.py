"""Eight-slot layout search on the multi-view objective: 4 low corner slots, 4 roof slots.

Each slot is one quadrant, so layouts stay mirror-like and mountable. Candidates are every
mountable pose in the grids below; a coordinate descent gives each slot in turn its best
candidate with the others fixed, from several starts. Map and catalog only (firewall).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray

from hangar.design.multiview import WEIGHTS, cavity_mask, objective, probe_bits, unpack
from hangar.kernel.camera import Camera, Intrinsics, Pose
from hangar.kernel.raycast import MeshScene
from hangar.site import HALL

QUADRANTS = ((-1, -1), (1, -1), (-1, 1), (1, 1))
LOW_INSETS_M = (
    (0.35, 0.35), (2.0, 0.35), (0.35, 2.0), (3.5, 0.35), (0.35, 3.5), (6.0, 0.35), (0.35, 6.0),
)  # fmt: skip
"""(from the x = +-40 end wall, from the y = +-36 long wall); corners only (best8_corners)."""
LOW_HEIGHTS_M = (1.0, 2.5, 4.0)
LOW_AIM_Z_M = (3.0, 6.0, 10.0, 14.0, 18.0, 22.0)
"""Low cameras aim at (0, 0, aim_z)."""
ROOF_X_M = (2.0, 6.0, 10.0, 14.0, 18.0, 22.0, 26.0, 30.0)
ROOF_Y_M = (2.0, 6.0, 10.0, 14.0, 18.0, 22.0)
ROOF_DROP_M = 0.4
"""Camera centre below the roof underside."""
ROOF_TILT_M = (-30.0, -20.0, -12.0, -6.0, 0.0, 6.0, 12.0, 20.0, 30.0, 40.0)
"""Roof aim: floor point offset outward (+) or inward (-) along both axes from the nadir."""
MOUNT_MIN_CLEAR_M = 0.1
MOUNT_MAX_GAP_M = {"low": 0.6, "roof": 1.0}
ROUNDS = 6
RESTARTS = 8
SEED = 17


@dataclass(frozen=True)
class Candidate:
    cam: Camera
    slot: int
    kind: str


def low_camera(
    q: tuple[int, int], inset: tuple[float, float], z: float, aim_z: float, k: Intrinsics
) -> Camera:
    sx, sy = q
    pos = (sx * (HALL.half_x_m - inset[0]), sy * (HALL.half_y_m - inset[1]), z)
    meta = {"kind": "low", "inset_m": list(inset), "z_m": z, "aim": [0, 0, aim_z]}
    return Camera(
        f"low{'+' if sx > 0 else '-'}{'+' if sy > 0 else '-'}",
        k,
        Pose.look_at(pos, (0, 0, aim_z)),
        meta,
    )


def roof_camera(q: tuple[int, int], x: float, y: float, tilt: float, k: Intrinsics) -> Camera:
    sx, sy = q
    z = float(HALL.roof_z(np.array([y]))[0]) - ROOF_DROP_M
    target = (sx * (x + tilt), sy * (y + tilt), 0.0)
    meta = {"kind": "roof", "xy_m": [sx * x, sy * y], "tilt_m": tilt, "aim": list(target)}
    return Camera(
        f"roof{'+' if sx > 0 else '-'}{'+' if sy > 0 else '-'}",
        k,
        Pose.look_at((sx * x, sy * y, z), target),
        meta,
    )


def candidates(low_k: Intrinsics, roof_k: Intrinsics) -> list[Candidate]:
    out: list[Candidate] = []
    for s, q in enumerate(QUADRANTS):
        for inset in LOW_INSETS_M:
            for z in LOW_HEIGHTS_M:
                out += [Candidate(low_camera(q, inset, z, a, low_k), s, "low") for a in LOW_AIM_Z_M]
        for x in ROOF_X_M:
            for y in ROOF_Y_M:
                for t in ROOF_TILT_M:
                    if (x + t) >= 0 and (y + t) >= 0:  # inward tilt stops at the centre lines
                        out.append(Candidate(roof_camera(q, x, y, t, roof_k), 4 + s, "roof"))
    return out


def mountable(cands: list[Candidate], scene: MeshScene) -> NDArray[np.bool_]:
    """P1 on positions: near enough to structure to attach, not inside or clipping it."""
    pos = np.array([c.cam.pose.position for c in cands])
    d = scene.distance(pos)
    gap = np.array([MOUNT_MAX_GAP_M[c.kind] for c in cands])
    return (d >= MOUNT_MIN_CLEAR_M) & (d <= gap) & ~scene.inside(pos)


def _descend(
    bits: NDArray[np.uint16], slots: NDArray[np.int64], start: list[int], score: Callable[..., Any]
) -> tuple[float, list[int]]:
    chosen = list(start)
    probes, vol = unpack(bits[chosen])
    for _ in range(ROUNDS):
        changed = False
        for s in range(8):
            others = probes.sum(0, dtype=np.uint8) - probes[s]
            ov = vol.sum(0, dtype=np.uint8) - vol[s]
            pool = np.flatnonzero(slots == s)
            vals = np.concatenate([
                score(others + unpack(bits[c])[0], ov + unpack(bits[c])[1])
                for c in np.array_split(pool, max(1, len(pool) // 64))
            ])  # fmt: skip
            best = int(pool[int(np.argmax(vals))])
            cur = float(score(others + probes[s], ov + vol[s]))
            if best != chosen[s] and vals.max() > cur + 1e-9:
                chosen[s], changed = best, True
                probes[s], vol[s] = unpack(bits[best])
        if not changed:
            break
    return float(score(probes.sum(0), vol.sum(0))), chosen


def search(
    cands: list[Candidate],
    scene: MeshScene,
    pts: NDArray[np.float64],
    start: list[int],
    cavity3: float = 0.0,
) -> tuple[list[int], list[float]]:
    """Best 8 candidates (one per slot) from `start` plus RESTARTS random starts."""
    w = {**WEIGHTS, "cavity3": cavity3}
    cav = cavity_mask(pts)

    def score(counts: Any, vv: Any) -> Any:
        return objective(counts, vv, cav, w)

    ok = mountable(cands, scene)
    slots = np.array([c.slot if ok[i] else -1 for i, c in enumerate(cands)])
    bits = np.zeros((len(cands), len(pts)), np.uint16)
    for i in np.flatnonzero(ok):
        bits[i] = probe_bits(cands[i].cam, scene, pts)
    rng = np.random.default_rng(SEED)
    pools = [np.flatnonzero(slots == s) for s in range(8)]
    start = [i if slots[i] == s else int(rng.choice(pools[s])) for s, i in enumerate(start)]
    starts = [start] + [[int(rng.choice(p)) for p in pools] for _ in range(RESTARTS)]
    results = sorted((_descend(bits, slots, st, score) for st in starts), key=lambda r: -r[0])
    return results[0][1], [round(r[0], 5) for r in results]


def nearest(cands: list[Candidate], cam: Camera, slot: int) -> int:
    """Index of the candidate in `slot` closest to `cam` in position, then direction."""
    pool = [i for i, c in enumerate(cands) if c.slot == slot]
    return min(
        pool,
        key=lambda i: (
            float(np.linalg.norm(cands[i].cam.pose.position - cam.pose.position)),
            -float(cands[i].cam.pose.forward @ cam.pose.forward),
        ),
    )
