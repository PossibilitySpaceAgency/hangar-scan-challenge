"""Fixed-camera coverage study on the hangar map with the from-scratch kernel (D7).

Map only: the hangar STL is the sole occluder; no object is loaded. Writes one JSON and one
top-down PNG per layout plus summary.json to runs/kernel/.

    uv run --locked --offline python tools/kernel_coverage.py

Layouts are generated from the named parameters below, then searched per slot. The
resulting camera lists are data in the output JSON; nothing downstream reads this file.
"""

from __future__ import annotations

import argparse
import json
import struct
import time
import zlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from hangar.kernel.camera import Camera, Intrinsics, Pose
from hangar.kernel.coverage import (
    BLOCKED,
    NODE_STATUS,
    POINT_CLASS,
    SEEN,
    GableHall,
    VolumeGrid,
    coverage,
    observe,
    sample_volume,
)
from hangar.kernel.raycast import MeshScene, load_stl

ROOT = Path(__file__).resolve().parents[1]
MAP_STL = ROOT / ".local/site/assets/Hangar_model.stl"
OUT = ROOT / "runs/kernel"

# --- site frame (design spec S1) --------------------------------------------------------
HALL = GableHall(half_x_m=40, half_y_m=36, eave_z_m=24, rise_m=7)
PITCH_M = 1.0
STRUCTURE_MARGIN_M = 0.3
"""Cells whose centre is this close to structure are excluded as structure, not searched."""

# --- camera (assumed; product research is a separate task) ------------------------------
SENSOR = Intrinsics(width_px=5328, height_px=4608, pixel_pitch_m=2.74e-6, focal_m=6e-3)
"""24.4 MP 1.2-inch sensor (e.g. Sony IMX540 class) with a 6 mm lens; no distortion model."""
LOW_SENSOR = SENSOR
ROOF_SENSOR = SENSOR
"""Per-slot optics; --optics catalog replaces both with catalog cameras (config/optics.toml)."""
CATALOG_LOW = "axis-q1809-le-41mp"
CATALOG_ROOF = "lucid-trt245s-8mm"
BORDER_PX = 0.0
NEAR_M = 0.05

# --- mounts (design spec P1) -------------------------------------------------------------
MOUNT_MIN_CLEAR_M = 0.1
"""Camera centre must be at least this far from any structure (room for the body)."""
WALL_MOUNT_MAX_M = 0.6
"""A low camera counts as on mapped structure within this distance of a surface."""
ROOF_MOUNT_MAX_M = 1.0
"""A roof camera counts as on mapped structure within this distance of the roof underside."""

# --- search space ------------------------------------------------------------------------
LOW_INSETS_M = [
    (0.35, 0.35),
    (2.0, 0.35),
    (0.35, 1.0),
    (1.0, 0.35),
    (0.35, 2.0),
    (3.5, 0.35),
    (0.35, 3.5),
    (6.0, 0.35),
    (0.35, 6.0),
    (10.0, 0.35),
    (0.35, 10.0),
    (14.0, 0.35),
    (0.35, 14.0),
    (20.0, 0.35),
    (0.35, 20.0),
    (28.0, 0.35),
]
"""(distance from the x = +-40 end wall, distance from the y = +-36 long wall)."""
LOW_HEIGHTS_M = [1.0, 2.0, 2.5, 3.0, 4.0]
LOW_AIM_Z_M = [3.0, 6.0, 10.0, 14.0, 18.0, 22.0, 26.0]
"""Low cameras aim at (0, 0, aim_z)."""
ROOF_XY_M = [2.0, 5.0, 8.0, 12.0, 16.0, 20.0, 24.0, 28.0, 32.0]
ROOF_Y_M = [2.0, 5.0, 8.0, 12.0, 16.0, 20.0, 24.0]
ROOF_DROP_M = 0.4
"""Camera centre below the roof underside."""
ROOF_TILT_M = [-12.0, -6.0, 0.0, 6.0, 12.0, 18.0, 24.0, 32.0, 40.0]
"""Roof cameras aim at the floor point offset outward (positive) from below the camera."""
SEARCH_ROUNDS = 6
CORNER_MAX_INSET_M = 6.0
"""best8_corners keeps each low camera within this distance of its corner along both walls."""
SEARCH_RESTARTS = 12
"""Random starts for the coordinate descent, in addition to Corey's layout."""
SEED = 17
SCORE_WEIGHTS = {"v3": 1.0, "v2": 0.3, "v1": 0.1, "cav3": 0.2}


# --- Corey's starting layout and the old 12 ----------------------------------------------
@dataclass(frozen=True)
class LowSpec:
    inset: tuple[float, float]
    z: float
    aim_z: float


COREY_LOW = LowSpec(inset=(2.0, 0.35), z=2.5, aim_z=6.0)
COREY_ROOF_XY_M = (20.0, 20.0)
"""Corey's roof cameras: near (+-20, +-20, ~26.7) looking straight down."""
OLD12_PERIMETER = [LowSpec((0.5, 0.5), 17.5, 4.0), LowSpec((0.5, 0.5), 2.5, 8.0)]

SLICES_Z_M = [2.5, 9.5, 15.5, 21.5, 27.5]
QUADRANTS = [(-1, -1), (1, -1), (-1, 1), (1, 1)]


# --- hangar part labels (study-side, from triangle centroids) ----------------------------
PARTS = [
    "floor",
    "walls",
    "wall_fixtures",
    "roof",
    "deck_6m",
    "guardrail_6m",
    "deck_12m",
    "guardrail_12m",
    "stairs",
    "runway_beams",
    "crane_bridge",
    "crane_hook_trolley",
    "other",
]


def label_triangles(v: NDArray[np.float64], t: NDArray[np.int64]) -> NDArray[np.int64]:
    c = v[t].mean(1)
    x, y, z = c[:, 0], c[:, 1], c[:, 2]
    dw = np.minimum(HALL.half_x_m - np.abs(x), HALL.half_y_m - np.abs(y))
    lab = np.full(len(c), PARTS.index("other"))

    def put(mask: NDArray[np.bool_], name: str) -> None:
        free = lab == PARTS.index("other")
        lab[mask & free] = PARTS.index(name)

    outside = dw < -0.01  # the outer skin of the solid
    put(outside, "walls")
    crane_x = np.abs(x + 12) < 2.5
    put(crane_x & (np.abs(y - 6) < 2.5) & (z > 19.3) & (z < 24) & (dw > 1.2), "crane_hook_trolley")
    put(crane_x & (z > 19.9) & (z < 24), "crane_bridge")
    put((z > 16.5) & (z < 21.2) & (dw < 1.3), "runway_beams")
    put(z <= 0.02, "floor")
    put(z >= HALL.roof_z(y) - 0.05, "roof")
    stair_zone = (x > 25) & (y > 24) & (z < 13.3)
    deck_band = ((z > 5.7) & (z < 7.25)) | ((z > 11.7) & (z < 13.25))
    put(stair_zone & ((dw > 1.6) | ~deck_band), "stairs")
    near = dw < 1.95
    put(near & (z > 5.7) & (z <= 6.03), "deck_6m")
    put(near & (z > 6.03) & (z < 7.25), "guardrail_6m")
    put(near & (z > 11.7) & (z <= 12.03), "deck_12m")
    put(near & (z > 12.03) & (z < 13.25), "guardrail_12m")
    put(dw < 0.02, "walls")
    put(dw < 0.7, "wall_fixtures")
    return lab


# --- layout generation -------------------------------------------------------------------
@dataclass
class Candidate:
    cam: Camera
    slot: int
    params: dict[str, float]


def low_camera(q: tuple[int, int], inset: tuple[float, float], z: float, aim_z: float) -> Camera:
    sx, sy = q
    pos = (sx * (HALL.half_x_m - inset[0]), sy * (HALL.half_y_m - inset[1]), z)
    return Camera(
        f"low{'+' if sx > 0 else '-'}{'+' if sy > 0 else '-'}",
        LOW_SENSOR,
        Pose.look_at(pos, (0, 0, aim_z)),
        {"kind": "low", "inset_m": list(inset), "z_m": z, "aim": [0, 0, aim_z]},
    )


def roof_camera(q: tuple[int, int], x: float, y: float, tilt: float) -> Camera:
    sx, sy = q
    z = float(HALL.roof_z(np.array([y]))[0]) - ROOF_DROP_M
    target = (sx * (x + tilt), sy * (y + tilt), 0.0)
    return Camera(
        f"roof{'+' if sx > 0 else '-'}{'+' if sy > 0 else '-'}",
        ROOF_SENSOR,
        Pose.look_at((sx * x, sy * y, z), target),
        {"kind": "roof", "xy_m": [sx * x, sy * y], "tilt_m": tilt, "aim": list(target)},
    )


def candidates() -> list[Candidate]:
    out: list[Candidate] = []
    for k, q in enumerate(QUADRANTS):
        for inset in LOW_INSETS_M:
            for z in LOW_HEIGHTS_M:
                for aim in LOW_AIM_Z_M:
                    out.append(
                        Candidate(low_camera(q, inset, z, aim), k, {"max_inset_m": max(inset)})
                    )
        for x in ROOF_XY_M:
            for y in ROOF_Y_M:
                for tilt in ROOF_TILT_M:
                    out.append(Candidate(roof_camera(q, x, y, tilt), 4 + k, {"max_inset_m": 0.0}))
    return out


def corey_start() -> list[Camera]:
    lo = COREY_LOW
    low = [low_camera(q, lo.inset, lo.z, lo.aim_z) for q in QUADRANTS]
    roof = [roof_camera(q, *COREY_ROOF_XY_M, 0.0) for q in QUADRANTS]
    return low + roof


# --- mounts ------------------------------------------------------------------------------
def mount_report(cams: list[Camera], scene: MeshScene, labels: NDArray[np.int64]) -> list[dict]:
    pos = np.array([c.pose.position for c in cams])
    dist = scene.distance(pos)
    inside = scene.inside(pos)
    _, pid = scene.closest(pos)
    rows = []
    for c, d, ins, p in zip(cams, dist, inside, pid, strict=True):
        limit = ROOF_MOUNT_MAX_M if c.meta.get("kind") == "roof" else WALL_MOUNT_MAX_M
        flags = []
        if ins or d < MOUNT_MIN_CLEAR_M:
            flags.append("inside_or_clipping_structure")
        if d > limit:
            flags.append(f"no_structure_within_{limit}m")
        rows.append(
            {
                "name": c.name,
                "distance_to_structure_m": round(float(d), 3),
                "nearest_part": PARTS[labels[p]] if p >= 0 else None,
                "flags": flags,
            }
        )
    return rows


def mount_ok(rows: list[dict]) -> NDArray[np.bool_]:
    return np.array([not r["flags"] for r in rows])


# --- scoring -----------------------------------------------------------------------------
def score(views: NDArray[np.int64], cav: NDArray[np.bool_]) -> NDArray[np.float64]:
    """views may be (N,) or (K, N); returns a scalar per row."""
    w = SCORE_WEIGHTS
    return (
        w["v3"] * (views >= 3).mean(-1)
        + w["v2"] * (views >= 2).mean(-1)
        + w["v1"] * (views >= 1).mean(-1)
        + w["cav3"] * (views[..., cav] >= 3).mean(-1)
    )


def search(
    cands: list[Candidate],
    seen: NDArray[np.bool_],
    start: list[int],
    cav: NDArray[np.bool_],
    allowed: NDArray[np.bool_],
) -> list[int]:
    """Coordinate descent: each slot in turn takes its best allowed candidate, others fixed."""
    chosen = list(start)
    slots = np.where(allowed, np.array([c.slot for c in cands]), -1)
    for _ in range(SEARCH_ROUNDS):
        changed = False
        for s in range(8):
            others = seen[[chosen[o] for o in range(8) if o != s]].sum(0, dtype=np.int64)
            idx = np.flatnonzero(slots == s)
            vals = score(others[None, :] + seen[idx].astype(np.int64), cav)
            best = int(idx[int(np.argmax(vals))])
            if best != chosen[s] and vals.max() > score(others + seen[chosen[s]], cav) + 1e-12:
                chosen[s], changed = best, True
        if not changed:
            break
    return chosen


# --- outputs -----------------------------------------------------------------------------
def summarize(
    name: str,
    cams: list[Camera],
    grid: VolumeGrid,
    scene: MeshScene,
    labels: NDArray[np.int64],
    mounts: list[dict],
) -> tuple[dict, dict]:
    pts = grid.points[grid.in_volume]
    cov = coverage(cams, scene, pts, border_px=BORDER_PX, near_m=NEAR_M)
    cav = pts[:, 2] > HALL.eave_z_m
    seen = cov.views > 0
    pct = lambda m: round(100 * float(m.mean()), 3)  # noqa: E731
    blocked = cov.status == BLOCKED
    part_of = np.where(blocked, labels[np.maximum(cov.blocker_primitive, 0)], -1)
    pairs = {PARTS[i]: int((part_of == i).sum()) for i in range(len(PARTS)) if (part_of == i).any()}
    lost = (cov.in_frame >= 3) & (cov.views < 3)  # occlusion pushed these below three views
    lost_by = {}
    for i in range(len(PARTS)):
        n = int(((part_of == i).any(0) & lost).sum())
        if n:
            lost_by[PARTS[i]] = n
    main_blocker = np.full(len(pts), -1)
    if blocked.any():
        counts = np.stack([(part_of == i).sum(0) for i in range(len(PARTS))])
        main_blocker = np.where(blocked.any(0), counts.argmax(0), -1)
    sep_ok = (cov.views >= 2) & (cov.max_separation_deg >= 60)
    dips = isolated_dips(grid, cov.views)
    s = {
        "layout": name,
        "cameras": len(cams),
        "cells": int(len(pts)),
        "cells_roof_cavity": int(cav.sum()),
        "grid_pitch_m": PITCH_M,
        "denominator": "in-volume cells of the empty hangar map (no object), crane parked",
        "node_status_counts": grid.counts(),
        "views_ge1_pct": pct(cov.views >= 1),
        "views_ge2_pct": pct(cov.views >= 2),
        "views_ge3_pct": pct(cov.views >= 3),
        "cavity_views_ge3_pct": pct(cov.views[cav] >= 3),
        "ge2_with_60deg_separation_pct": pct(sep_ok),
        "unseen_blocked_cells": int((cov.point_class == 1).sum()),
        "unseen_out_of_view_cells": int((cov.point_class == 2).sum()),
        "gsd_p95_mm": round(1e3 * float(np.percentile(cov.min_gsd_m[seen], 95)), 2),
        "gsd_max_mm": round(1e3 * float(cov.min_gsd_m[seen].max()), 2),
        "views_ge3_without_occlusion_pct": pct(cov.in_frame >= 3),
        "isolated_dip_cells": int(dips.sum()),
        "isolated_dip_cells_explained_by_blocking": int((dips & blocked.any(0)).sum()),
        "blocked_pairs_by_part": dict(sorted(pairs.items(), key=lambda kv: -kv[1])),
        "cells_below_3_views_by_blocking_part": dict(
            sorted(lost_by.items(), key=lambda kv: -kv[1])
        ),
        "mounts": mounts,
    }
    idx = np.flatnonzero(grid.in_volume)
    blob = {
        "schema": "hangar.kernel.coverage/1",
        "summary": s,
        "parts": PARTS,
        "point_classes": POINT_CLASS,
        "node_status_names": NODE_STATUS,
        "grid": {
            "pitch_m": PITCH_M,
            "origin_m": [float(a[0]) for a in grid.axes],
            "shape": list(grid.shape),
            "order": "x-major, then y, then z; flat index = (ix * ny + iy) * nz + iz",
        },
        "node_status": grid.status.tolist(),
        "cameras": [
            {
                "name": c.name,
                "position_m": c.pose.position.round(4).tolist(),
                "forward": c.pose.forward.round(6).tolist(),
                "rotation": c.pose.rotation.round(6).tolist(),
                "width_px": c.intrinsics.width_px,
                "height_px": c.intrinsics.height_px,
                "pixel_pitch_m": c.intrinsics.pixel_pitch_m,
                "focal_m": c.intrinsics.focal_m,
                **c.meta,
            }
            for c in cams
        ],
        "cells": {
            "node_index": idx.tolist(),
            "views": cov.views.tolist(),
            "in_frame": cov.in_frame.tolist(),
            "class": cov.point_class.tolist(),
            "gsd_mm": np.where(seen, np.round(1e3 * cov.min_gsd_m, 2), -1).tolist(),
            "max_separation_deg": np.round(cov.max_separation_deg, 1).tolist(),
            "blocked_views": blocked.sum(0).tolist(),
            "main_blocker_part": main_blocker.tolist(),
        },
    }
    return s, {"blob": blob, "cov": cov, "idx": idx}


def isolated_dips(grid: VolumeGrid, views: NDArray[np.int64]) -> NDArray[np.bool_]:
    """Cells with fewer views than every in-volume face neighbour: the 'island' signature."""
    nx, ny, nz = grid.shape
    vol = np.full(nx * ny * nz, -1)
    vol[np.flatnonzero(grid.in_volume)] = views
    vol = vol.reshape(nx, ny, nz)
    lower = np.ones_like(vol, bool)
    has = np.zeros_like(vol, bool)
    for axis in range(3):
        for step in (1, -1):
            nb = np.roll(vol, step, axis)
            edge: list[slice | int] = [slice(None)] * 3
            edge[axis] = 0 if step == 1 else -1
            nb[tuple(edge)] = -1
            valid = nb >= 0
            has |= valid
            lower &= ~valid | (vol < nb)
    return (lower & has & (vol >= 0)).reshape(-1)[np.flatnonzero(grid.in_volume)]


PALETTE = {
    "excluded": (40, 40, 46),
    "out_of_view": (150, 40, 170),
    "blocked": (200, 30, 30),
    1: (235, 130, 30),
    2: (235, 210, 50),
    3: (150, 210, 90),
    4: (40, 150, 70),
    "camera": (255, 255, 255),
}
SCALE_PX = 4
GAP_PX = 8


def write_png(path: Path, rgb: NDArray[np.uint8]) -> None:
    h, w, _ = rgb.shape
    raw = b"".join(b"\x00" + rgb[r].tobytes() for r in range(h))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    path.write_bytes(png + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def slice_png(
    path: Path,
    grid: VolumeGrid,
    cams: list[Camera],
    idx: NDArray[np.int64],
    cov_views: NDArray[np.int64],
    cls: NDArray[np.int8],
) -> None:
    """Top-down panels, one per z in SLICES_Z_M, left to right. +y is up, +x is right."""
    nx, ny, nz = grid.shape
    node = np.full(nx * ny * nz, -1)
    node[idx] = np.arange(len(idx))
    panels = []
    for zc in SLICES_Z_M:
        iz = int(np.argmin(np.abs(grid.axes[2] - zc)))
        img = np.zeros((ny, nx, 3), np.uint8)
        for ix in range(nx):
            flat = (ix * ny + np.arange(ny)) * nz + iz
            k = node[flat]
            col = np.empty((ny, 3), np.uint8)
            for r, kk in enumerate(k):
                if kk < 0:
                    c = PALETTE["excluded"]
                elif cov_views[kk] == 0:
                    c = PALETTE["blocked"] if cls[kk] == 1 else PALETTE["out_of_view"]
                else:
                    c = PALETTE[min(int(cov_views[kk]), 4)]
                col[r] = c
            img[:, ix] = col
        for c in cams:
            ix = int(np.clip((c.pose.position[0] - grid.axes[0][0]) / PITCH_M + 0.5, 0, nx - 1))
            iy = int(np.clip((c.pose.position[1] - grid.axes[1][0]) / PITCH_M + 0.5, 0, ny - 1))
            img[iy, ix] = PALETTE["camera"]
        img = img[::-1].repeat(SCALE_PX, 0).repeat(SCALE_PX, 1)
        panels.append(img)
        panels.append(np.full((img.shape[0], GAP_PX, 3), 255, np.uint8))
    write_png(path, np.concatenate(panels[:-1], axis=1))


def write_installation(
    path: Path, name: str, cams: list[Camera], mounts: list[dict], product: dict[str, str]
) -> None:
    """Freeze a layout as a hsc.installation/1 artifact (Design output)."""
    from hangar.artifacts import Installation, InstalledCamera

    rows = []
    for k, (c, m) in enumerate(zip(cams, mounts, strict=True)):
        kind = "roof" if str(c.meta.get("kind")) == "roof" else "low"
        cid = c.name if c.name not in {r.id for r in rows} else f"{c.name}-{k}"
        rows.append(
            InstalledCamera(cid, product[kind], c.intrinsics, c.pose, {**c.meta, "check": m})
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    Installation(
        name, tuple(rows), crane_x_m=-12.0, provenance={"tool": "tools/kernel_coverage.py"}
    ).save(path)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument(
        "--optics",
        choices=["assumed", "catalog"],
        default="assumed",
        help="assumed: the original 6 mm study; catalog: Axis low corners, LUCID 8 mm roof",
    )
    args = ap.parse_args()
    global LOW_SENSOR, ROOF_SENSOR
    product = {"low": "assumed:24mp-6mm", "roof": "assumed:24mp-6mm"}
    if args.optics == "catalog":
        from hangar.catalog import camera_optics, load_optics

        choices = load_optics(ROOT / "config/optics.toml")
        LOW_SENSOR = camera_optics(choices[CATALOG_LOW]).intrinsics
        ROOF_SENSOR = camera_optics(choices[CATALOG_ROOF]).intrinsics
        product = {"low": CATALOG_LOW, "roof": CATALOG_ROOF}
    args.out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    v, t = load_stl(MAP_STL)
    scene = MeshScene()
    scene.add_mesh(v, t, "hangar")
    labels = label_triangles(v, t)
    part_tris = {p: int((labels == i).sum()) for i, p in enumerate(PARTS)}
    grid = sample_volume(HALL, PITCH_M, structure=scene, structure_margin_m=STRUCTURE_MARGIN_M)
    pts = grid.points[grid.in_volume]
    cav = pts[:, 2] > HALL.eave_z_m
    print(f"map {len(t)} triangles; parts {part_tris}")
    print(f"grid {grid.shape} nodes {len(grid.points)}: {grid.counts()}; cavity {int(cav.sum())}")

    cands = candidates()
    mrows = mount_report([c.cam for c in cands], scene, labels)
    ok = mount_ok(mrows)
    seen = np.zeros((len(cands), len(pts)), bool)
    for k, c in enumerate(cands):
        if ok[k]:
            seen[k] = observe(c.cam, scene, pts, border_px=BORDER_PX, near_m=NEAR_M).status == SEEN
    print(f"{len(cands)} candidates, {int(ok.sum())} mountable, cast in {time.time() - t0:.1f}s")

    start_cams = corey_start()
    slot_of = np.array([c.slot for c in cands])
    corner = np.array([c.slot >= 4 or c.params["max_inset_m"] <= CORNER_MAX_INSET_M for c in cands])

    def best_layout(allowed: NDArray[np.bool_], label: str) -> list[Camera]:
        def nearest(cam: Camera, slot: int) -> int:
            pool = np.flatnonzero((slot_of == slot) & allowed)
            return int(
                min(
                    pool,
                    key=lambda k: (
                        np.linalg.norm(cands[k].cam.pose.position - cam.pose.position),
                        -float(cands[k].cam.pose.forward @ cam.pose.forward),
                    ),
                )
            )

        rng = np.random.default_rng(SEED)
        pools = [np.flatnonzero((slot_of == s) & allowed) for s in range(8)]
        starts = [[nearest(c, s) for s, c in enumerate(start_cams)]]
        starts += [[int(rng.choice(pools[s])) for s in range(8)] for _ in range(SEARCH_RESTARTS)]
        results = []
        for st in starts:
            sel = search(cands, seen, st, cav, allowed)
            results.append((float(score(seen[sel].sum(0, dtype=np.int64), cav)), sel))
        results.sort(key=lambda r: -r[0])
        print(label, "restart scores", [round(r[0], 5) for r in results])
        return [cands[k].cam for k in results[0][1]]

    best_cams = best_layout(ok, "free")
    corner_cams = best_layout(ok & corner, "corner")
    old12 = [low_camera(q, p.inset, p.z, p.aim_z) for p in OLD12_PERIMETER for q in QUADRANTS]
    for i, c in enumerate(old12):
        old12[i] = Camera(f"perim{i}", c.intrinsics, c.pose, {**c.meta, "kind": "perimeter"})
    layouts = {
        "corey8_start": start_cams,
        "best8_corners": corner_cams,
        "best8": best_cams,
        "old12_perimeter8_plus_best_roof4": old12 + best_cams[4:],
    }
    summary = {"map_parts_triangles": part_tris, "layouts": {}}
    for name, cams in layouts.items():
        mounts = mount_report(cams, scene, labels)
        s, extra = summarize(name, cams, grid, scene, labels, mounts)
        summary["layouts"][name] = s
        (args.out / f"{name}.json").write_text(json.dumps(extra["blob"], separators=(",", ":")))
        write_installation(args.out / name / "installation.json", name, cams, mounts, product)
        slice_png(
            args.out / f"{name}.png",
            grid,
            cams,
            extra["idx"],
            extra["cov"].views,
            extra["cov"].point_class,
        )
        keys = [
            "views_ge1_pct",
            "views_ge2_pct",
            "views_ge3_pct",
            "cavity_views_ge3_pct",
            "ge2_with_60deg_separation_pct",
            "gsd_p95_mm",
            "gsd_max_mm",
            "views_ge3_without_occlusion_pct",
            "isolated_dip_cells",
            "isolated_dip_cells_explained_by_blocking",
        ]
        print(name, {k: s[k] for k in keys})
        print("  blocked pairs", s["blocked_pairs_by_part"])
        print("  <3 views by part", s["cells_below_3_views_by_blocking_part"])
        for c, m in zip(cams, mounts, strict=True):
            print(
                f"  {c.name:8s} {np.round(c.pose.position, 2).tolist()} aim {c.meta.get('aim')}"
                f" mount {m['distance_to_structure_m']} m {m['nearest_part']} {m['flags']}"
            )
    summary["png_panels_z_m"] = SLICES_Z_M
    summary["png_legend"] = {str(k): v for k, v in PALETTE.items()}
    summary["elapsed_s"] = round(time.time() - t0, 1)
    (args.out / "summary.json").write_text(json.dumps(summary, indent=1))
    print(f"done in {summary['elapsed_s']}s -> {args.out}")


if __name__ == "__main__":
    main()
