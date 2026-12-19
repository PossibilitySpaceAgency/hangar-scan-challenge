"""Operator run report: what a scan measured, where, how sure, and the one thing to do next.

System side only. Reads the run's public outputs (`public/result/cloud.ply`, `fuse.json`,
`scan_targets.json`, `registration.json`, `platforms.json`, poses) and four non-truth keys of
`summary.json` (object, stage, scan time, logged contacts). Never opens `private/`, `score.json`
or the summary's truth keys (`pose_error`, `score`, `drone_footprint_rms_mm`), so the report is
what a customer's operator would see without a reference model (D25 keeps truth in the Judge).

Writes `<run>/run-report.json` (hsc.run_report.operator/2). The UI's report modal and the hosted
page render it next to the evaluator's truth view, which they read from the Judge separately.

Regions are the planner's own: the candidate-envelope patches (2 m bins by facing) and the
unresolved gaps beside them (scan_targets.json). Per region: measured points, measured surface
(occupied 5 mm voxels), mean per-point sigma (calibrated surface RMS),
and the drone share. Thresholds are this tool's proposed acceptance rules, not challenge law.

    uv run --locked python tools/run_report.py runs/r/<id>/scan
    python -m hangar.artifacts.run_report <scan dir> --cloud out/scan.ply --out out/run-report.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np

SCHEMA = "hsc.run_report.operator/2"
VOXEL_M = 0.005  # measured-surface proxy: occupied 5 mm voxels
TILE_M, TILE_SMALL_M = 2.0, 0.5  # report tiles: 2 m, or 0.5 m when the object is under 8 m
CELL_M = 0.05  # points are pooled in 5 cm cells before tiling and zone tests
TARGET_MM = 3.0  # challenge accuracy threshold
MIN_PTS_PER_M2 = 20000.0  # points per measured m²; below it a tile was barely seen (~7 mm spacing)
GRADE3_SHARE = (
    0.5  # share of points whose reported sigma is at most 3 mm for a region to be "verified"
)
UNVERIFIED_FAIL = 0.5  # Corey, card 12/18 15:22 PT: "Yes, fail above 50 %"
GRADE3_PASS = 0.7  # whole-cloud share for the uncertainty check to pass
SUMMARY_KEYS = (
    "envelope_m3",
    "stage",
    "scan_time_s",
    "collisions",
    "collision_rounds_checked",
    "points",
)
PLY_TYPES = {
    b"float": "<f4", b"float32": "<f4", b"double": "<f8", b"uchar": "u1", b"uint8": "u1",
    b"ushort": "<u2", b"uint16": "<u2", b"uint": "<u4", b"uint32": "<u4", b"int": "<i4",
}  # fmt: skip
Rows = list[dict[str, Any]]
PLY_EMPTY = np.dtype([("x", "<f4"), ("y", "<f4"), ("z", "<f4")])
# Proposed operator acceptance (ours, not GMR's): each check is pass, warn or fail.
CRITERIA = {
    "contacts": "No contacts of any kind (Rule 17): object, hangar, other robots",
    "time": "Scan finished inside the mission box (drone sortie less reserve)",
    "unverified": "Envelope faces with no measured surface within one envelope cell: at most 10 % of face area (fail above 50 %)",
    "uncertainty": "At least 70 % of points expected within 3 mm by the sensor and pose model (warn below)",
    "gaps": "Every unresolved gap beside the object has measured returns",
    "found": "The cameras located the object and the scan measured surface",
}


def read(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def load_cloud(path: Path) -> np.ndarray:
    with path.open("rb") as f:
        head = f.read(4096).split(b"end_header\n", 1)[0]
    match = re.search(rb"element vertex (\d+)\n", head)
    if match is None:
        raise ValueError(f"{path}: no vertex count in the PLY header")
    n = int(match[1])
    fields = re.findall(rb"property (\w+) (\w+)\n", head)
    dtype = np.dtype([(k.decode(), PLY_TYPES[t]) for t, k in fields])
    return np.memmap(path, dtype=dtype, mode="r", offset=len(head) + 11, shape=(n,))


# Offline point-to-surface RMS fits, agents/research/run-report/calibrate.py.
# The PLY stores the best contributor. Drone scan IDs index the public capture log.
SCALES = {"ground": 0.63, "drone-1": 0.75, "drone-2": 0.55}


def report_sigma(
    cloud: np.ndarray, pub: Path, fuse: dict[str, Any]
) -> tuple[np.ndarray | None, dict[str, int]]:
    """Apply supported fits only to the report, leaving the PLY and fusion weights intact."""
    names = cloud.dtype.names or ()
    if "sigma_mm" not in names:
        return None, {}
    sigma = cloud["sigma_mm"].astype(np.float32)
    counts: dict[str, int] = {}
    if "platform" not in names:
        return sigma, counts
    sensors = fuse.get("sensors", [])
    if "ground:riegl-vz-600i" in sensors:
        ground = cloud["platform"] == 0
        counts["ground"] = int(ground.sum())
        sigma[ground] *= SCALES["ground"]
    if (
        "scan" not in names
        or "drone:photoneo-motioncam3d-l" not in sensors
        or fuse.get("registration", {}).get("drone") != "navcam+icp"
    ):
        return sigma, counts
    try:
        captures = json.loads((pub / "obs/drone-1/meta.json").read_text())
    except (OSError, ValueError):
        return sigma, counts
    # Missing, duplicate and unanchored captures retain the fuser prior.
    owners: dict[int, str] = {}
    for row in captures if isinstance(captures, list) else []:
        if not isinstance(row, dict) or row.get("kind") != "scan":
            continue
        scan, drone = row.get("scan"), row.get("drone")
        if type(scan) is not int:
            continue
        anchored = isinstance(row.get("fixes"), dict) and "navcam" in row["fixes"]
        valid = scan not in owners and anchored and type(drone) is int and drone in (0, 1)
        owners[scan] = ("drone-1" if drone == 0 else "drone-2") if valid else ""
    idx = np.flatnonzero(cloud["platform"] == 1)
    for robot in ("drone-1", "drone-2"):
        scans = [k for k, v in owners.items() if v == robot]
        points = idx[np.isin(cloud["scan"][idx], scans)]
        counts[robot] = len(points)
        sigma[points] *= SCALES[robot]
    return sigma, counts


RAY_POINTS = 4_000_000  # rays traced at most (a uniform subset of points)
RAY_SAMPLES = 20_000_000
RAY_BATCH = 2_000_000  # samples along rays held in memory at once  # cap on points sampled along rays (memory and time on the 787)
MIN_CLEAR_RAYS = 3  # rays through a cell, stopping short of it, to call it seen empty
GAP_NEAR_M = 1.0  # a gap is beside the object when measured surface lies within this of its box
GAP_CLEARED = 0.9  # share of a gap's cells seen empty to clear the gap


def ray_origins(cloud: np.ndarray, pub: Path) -> np.ndarray | None:
    """Sensor origin per point from the System's own pose estimates (ground stations and drone
    captures), or None when the cloud lacks scan provenance."""
    names = cloud.dtype.names or ()
    if not {"scan", "platform"} <= set(names):
        return None
    out = np.full((len(cloud), 3), np.nan)
    for k, rel in ((0, "ground/poses.json"), (1, "poses.json")):
        # Fixed-TLS poses carry scan None (one sensor per station): no per-point origin there.
        poses = [q for q in read(pub / rel).get("poses", []) if type(q.get("scan")) is int]
        if not poses:
            continue
        table = np.full((max(int(q["scan"]) for q in poses) + 1, 3), np.nan)
        for q in poses:
            table[int(q["scan"])] = np.asarray(q["world_from_sensor"])[:3, 3]
        m = np.asarray(cloud["platform"]) == k
        scans = np.asarray(cloud["scan"][m]).astype(np.int64)
        ok = scans < len(table)
        idx = np.flatnonzero(m)
        out[idx[ok]] = table[scans[ok]]
    return out


def seen_empty(xyz: np.ndarray, org: np.ndarray, grid: dict[str, Any]) -> dict[int, int]:
    """Rays per envelope cell that passed through it and ended at least one cell further on:
    the scanner saw that cell empty. Sampled along each ray at half a cell."""
    pitch, origin = float(grid["pitch_m"]), np.asarray(grid["origin_m"], float)
    shape = np.asarray(grid["shape"], np.int64)
    ok = np.isfinite(org).all(1)
    o, d = org[ok], xyz[ok] - org[ok]
    length = np.linalg.norm(d, axis=1)
    steps = np.maximum(0, np.floor((length - pitch) / (pitch / 2)).astype(np.int64))
    if steps.sum() > RAY_SAMPLES:  # keep a random subset of rays
        keep = np.random.default_rng(0).random(len(steps)) < RAY_SAMPLES / steps.sum()
        o, d, length, steps = o[keep], d[keep], length[keep], steps[keep]
    total: dict[int, int] = {}
    ends = np.cumsum(steps)
    a = 0
    while a < len(steps):  # whole rays per batch of about RAY_BATCH samples, so counts add up
        b = max(a + 1, int(np.searchsorted(ends, ends[a] - steps[a] + RAY_BATCH, "right")))
        st = steps[a:b]
        ray = np.repeat(np.arange(a, b), st)
        t = (np.arange(len(ray)) - np.repeat(np.cumsum(st) - st, st) + 0.5) * (pitch / 2)
        pts = o[ray] + d[ray] * (t / length[ray])[:, None]
        q = np.floor((pts - origin) / pitch + 0.5).astype(np.int64)  # origin_m: cell 0's centre
        inside = np.all((q >= 0) & (q < shape), axis=1)
        flat = np.ravel_multi_index(tuple(q[inside].T), tuple(shape))
        pair = np.unique(flat * len(steps) + ray[inside])  # one count per ray per cell
        cells, counts = np.unique(pair // len(steps), return_counts=True)
        for k, v in zip(cells.tolist(), counts.tolist(), strict=True):
            total[k] = total.get(k, 0) + v
        a = b
    return total


def cell_of(p: np.ndarray, grid: dict[str, Any]) -> int | None:
    q = np.floor((p - np.asarray(grid["origin_m"], float)) / float(grid["pitch_m"]) + 0.5).astype(
        np.int64
    )
    shape = np.asarray(grid["shape"], np.int64)
    return (
        int(np.ravel_multi_index(tuple(q), tuple(shape)))
        if np.all((q >= 0) & (q < shape))
        else None
    )


def gap_cleared(g: dict[str, Any], grid: dict[str, Any], empty: dict[int, int]) -> float:
    pitch = float(grid["pitch_m"])
    axes = [
        np.arange(a + pitch / 2, b, pitch)
        for a, b in zip(g["bbox_min_m"], g["bbox_max_m"], strict=True)
    ]
    centres = np.stack(np.meshgrid(*axes, indexing="ij"), -1).reshape(-1, 3)
    ids = [cell_of(x, grid) for x in centres]
    ids = [i for i in ids if i is not None]
    return sum(empty.get(i, 0) >= MIN_CLEAR_RAYS for i in ids) / max(len(ids), 1)


def erf(x: np.ndarray) -> np.ndarray:
    """Abramowitz & Stegun 7.1.26 (|error| < 1.5e-7) for x >= 0; numpy has no erf."""
    t = 1.0 / (1.0 + 0.3275911 * x)
    poly = t * (
        0.254829592 + t * (-0.284496736 + t * (1.421413741 + t * (-1.453152027 + t * 1.061405429)))
    )
    return 1.0 - poly * np.exp(-x * x)


CHUNK = 4_000_000  # points per pass: memory stays flat however large the cloud (the 787)


def _xyz(cloud: np.ndarray, a: int = 0, b: int | None = None) -> np.ndarray:
    part = cloud[a:b]
    return np.stack([part["x"], part["y"], part["z"]], 1).astype(np.float64)


def _sum_by(keys: np.ndarray, *cols: np.ndarray) -> tuple[np.ndarray, list[np.ndarray]]:
    u, inv = np.unique(keys, return_inverse=True)
    return u, [np.bincount(inv, weights=w, minlength=len(u)) for w in cols]


def cells(cloud: np.ndarray, sigma: np.ndarray | None) -> dict[str, Any]:
    """Aggregate the cloud into CELL_M cells: points, 3 mm-grade points, drone points and
    measured surface (occupied VOXEL_M voxels) per cell. Runs in CHUNK-point passes."""
    n_pts, names = len(cloud), cloud.dtype.names or ()
    bounds = [
        (x.min(0), x.max(0)) for a in range(0, n_pts, CHUNK) for x in [_xyz(cloud, a, a + CHUNK)]
    ]
    lo = np.min([b[0] for b in bounds], 0) if bounds else np.zeros(3)
    hi = np.max([b[1] for b in bounds], 0) if bounds else np.zeros(3)

    def keys(xyz: np.ndarray, step: float) -> np.ndarray:
        span = np.floor((hi - lo) / step).astype(np.int64) + 1
        q = np.floor((xyz - lo) / step).astype(np.int64)
        return (q[:, 0] * span[1] + q[:, 1]) * span[2] + q[:, 2]

    parts, vox = [], []
    for a in range(0, n_pts, CHUNK):
        xyz = _xyz(cloud, a, a + CHUNK)
        ck = keys(xyz, CELL_M)
        one = np.ones(len(xyz))
        # Expected share within 3 mm, P(|e| <= 3 mm | sigma) for a normal error, rather than a
        # sigma <= 3 mm cut: a point at sigma = 3 mm lands within 3 mm only 68 % of the time.
        sig = sigma[a : a + CHUNK] if sigma is not None else one
        good = erf(TARGET_MM / (np.maximum(sig, 1e-6) * np.sqrt(2.0)))
        drone = (
            (np.asarray(cloud["platform"][a : a + CHUNK]) == 1) if "platform" in names else one * 0
        )
        parts.append(_sum_by(ck, one, *xyz.T, good, drone, sig))
        vk, first = np.unique(keys(xyz, VOXEL_M), return_index=True)  # one point per voxel
        vox.append((vk, ck[first]))
    if parts:
        cell, sums = _sum_by(np.concatenate([p[0] for p in parts]),
                             *[np.concatenate([p[1][i] for p in parts]) for i in range(7)])  # fmt: skip
        vk = np.concatenate([v[0] for v in vox])
        _, first = np.unique(vk, return_index=True)
        voxels = np.bincount(
            np.searchsorted(cell, np.concatenate([v[1] for v in vox])[first]), minlength=len(cell)
        )
    else:
        cell, sums, voxels = np.zeros(0, np.int64), [np.zeros(0)] * 7, np.zeros(0, np.int64)
    count = sums[0].astype(np.int64)
    return {
        "centre": np.stack(sums[1:4], 1) / np.maximum(count, 1)[:, None] if len(cell) else np.zeros((0, 3)),
        "points": count,
        "voxels": voxels,
        "good": sums[4] if sigma is not None else None,
        "drone": sums[5] if "platform" in names else None,
        "sigma_sum": sums[6] if sigma is not None else None,
    }  # fmt: skip


def stats(sel: np.ndarray, c: dict[str, Any], area_m2: float) -> dict[str, Any]:
    n = int(c["points"][sel].sum())
    out: dict[str, Any] = {"points": n, "measured_m2": round(float(c["voxels"][sel].sum() * VOXEL_M**2), 3),
                           "pts_per_m2": round(n / max(area_m2, 1e-6), 1), "sigma_mm": None,
                           "grade3_share": None, "drone_share": None}  # fmt: skip
    if n and c["sigma_sum"] is not None:
        out["sigma_mm"] = round(float(c["sigma_sum"][sel].sum() / n), 2)
        out["grade3_share"] = round(float(c["good"][sel].sum() / n), 3)
    if n and c["drone"] is not None:
        out["drone_share"] = round(float(c["drone"][sel].sum() / n), 3)
    return out


def tile_status(r: dict[str, Any]) -> str:
    """verified: dense and mostly 3 mm-grade; coarse: dense, sensor-limited; sparse: barely seen."""
    if r["pts_per_m2"] < MIN_PTS_PER_M2:
        return "sparse"
    if r["grade3_share"] is not None and r["grade3_share"] < GRADE3_SHARE:
        return "coarse"
    return "verified"


def check(key: str, state: str, value: str) -> dict[str, str]:
    return {"id": key, "rule": CRITERIA[key], "state": state, "value": value}


def mission_box_s(platforms: dict[str, Any]) -> float | None:
    """Mission box: the longer of the ground budget and the drone sortie less reserve."""
    drone = platforms.get("drone", {})
    box = max(
        60.0 * float(platforms.get("ground", {}).get("budget_min", 0.0)),
        float(drone.get("endurance_s", 0.0)) * (1 - float(drone.get("reserve", 0.0))),
    )
    return box or None


def contact(c: dict[str, Any]) -> dict[str, Any]:
    """One contact shape for both logs: joint runs ({vehicle, with, p}) and station-based ground
    runs ({station, part, against, at})."""
    vehicle = c.get("vehicle") or (
        f"ground robot (station {c['station']})" if "station" in c else "robot"
    )
    return {**c, "vehicle": vehicle, "with": c.get("with") or c.get("against") or "something",
            "p": c.get("p") or c.get("at")}  # fmt: skip


def criteria(
    summary: dict[str, Any], platforms: dict[str, Any], whole: dict[str, Any],
    faces: tuple[float, float], gaps: Rows,
) -> Rows:  # fmt: skip
    """The proposed acceptance checks, in report order."""
    unv, face = faces
    unv_share = unv / face
    contacts = [contact(c) for c in summary.get("collisions") or []]
    obj = [c for c in contacts if c["with"] == "object"]
    total = float(summary.get("scan_time_s", {}).get("total") or 0.0)
    box_s = mission_box_s(platforms)
    g3 = whole["grade3_share"]
    blind = [g for g in gaps if g["status"] == "unverified"]
    env = summary.get("envelope_m3") or {}
    cand, unresolved = float(env.get("candidate", 1.0) or 0.0), float(env.get("unresolved") or 0.0)
    # No points: fail. Points but an empty camera candidate: the scan found surface the cameras
    # missed, so review rather than fail (a flat plate under the cameras' resolution).
    found = "fail" if whole["points"] == 0 else "warn" if cand == 0 and unresolved > 0 else "pass"
    return [
        check("found", found,
              f"{whole['points']:,} points; envelope candidate {cand:.1f} m³, unresolved {unresolved:.0f} m³"),
        check("contacts", "fail" if contacts else "pass",
              f"{len(contacts)} in all, {len(obj)} with the object"),
        check("time", "unknown" if not box_s else "pass" if total <= box_s else "fail",
              f"{total / 60:.1f} min of {box_s / 60:.1f} min" if box_s else f"{total / 60:.1f} min"),
        check("unverified", "pass" if unv_share <= 0.10 else "fail" if unv_share > UNVERIFIED_FAIL else "warn",
              f"{100 * unv_share:.1f} % ({unv:.1f} of {face:.1f} m²)"),
        check("uncertainty", "unknown" if g3 is None else "pass" if g3 >= GRADE3_PASS else "warn",
              "no per-point sigma in this cloud" if g3 is None else f"{100 * g3:.0f} % of points, mean sigma {whole['sigma_mm']:.1f} mm"),
        check("gaps", "pass" if not blind else "warn", f"{len(blind)} of {len(gaps)} gaps with no returns"),
    ]  # fmt: skip


def envelope_grid(targets: dict[str, Any]) -> dict[str, Any] | None:
    grid = targets.get("envelope", {}).get("grid") or {}
    return grid if {"origin_m", "pitch_m", "shape"} <= grid.keys() else None


def face_zones(
    c: dict[str, Any],
    patches: Rows,
    grid: dict[str, Any] | None,
    empty: dict[int, int],
    pitch: float,
) -> tuple[Rows, Rows]:
    """Flagged envelope faces with no measured surface within one cell: unverified, or cleared
    when scanner rays passed through the candidate cell behind the face."""
    zones, cleared = [], []
    for p in patches:
        d = (
            float(np.linalg.norm(c["centre"] - p["centroid_m"], axis=1).min())
            if len(c["points"])
            else np.inf
        )
        if d <= pitch:
            continue
        inner = np.asarray(p["centroid_m"], float) - np.asarray(p["normal"], float) * pitch / 2
        cell = cell_of(inner, grid) if grid else None
        rays = empty.get(cell, 0) if cell is not None else 0
        if rays >= MIN_CLEAR_RAYS:
            cleared.append(
                {"kind": "face", "id": f"F{p['id']}", "area_m2": p["area_m2"], "rays": rays}
            )
        else:
            zones.append({"kind": "face", "id": f"F{p['id']}", "centroid_m": p["centroid_m"],
                          "normal": p["normal"], "area_m2": p["area_m2"], "access": p.get("access"),
                          "nearest_surface_m": None if not np.isfinite(d) else round(d, 2)})  # fmt: skip
    return zones, cleared


def gap_status(
    c: dict[str, Any], g: dict[str, Any], grid: dict[str, Any] | None, empty: dict[int, int]
) -> dict[str, Any]:
    """observed (returns inside), away (no measured surface within GAP_NEAR_M, so not beside the
    object), seen empty (rays crossed GAP_CLEARED of its cells) or unverified."""
    lo, hi = np.array(g["bbox_min_m"]), np.array(g["bbox_max_m"])
    n = int(c["points"][np.all((c["centre"] >= lo) & (c["centre"] <= hi), axis=1)].sum())
    row = {"kind": "gap", "id": f"G{g['rank']}", "centroid_m": g["centroid_m"],
           "volume_m3": g["volume_m3"], "contact_m2": g["contact_m2"], "access": g.get("access"),
           "points": n, "bbox_m": [lo.tolist(), hi.tolist()], "status": "observed" if n else "unverified"}  # fmt: skip
    near = np.all((c["centre"] >= lo - GAP_NEAR_M) & (c["centre"] <= hi + GAP_NEAR_M), axis=1)
    if n == 0 and len(c["points"]) and not near.any():
        row["status"] = "away"
    elif n == 0 and grid and empty:
        row["seen_empty_share"] = round(gap_cleared(g, grid, empty), 3)
        if row["seen_empty_share"] >= GAP_CLEARED:
            row["status"] = "seen empty"
    return row


def unverified(
    c: dict[str, Any], targets: dict[str, Any], cloud: np.ndarray, pub: Path
) -> tuple[Rows, Rows, Rows, tuple[float, float]]:
    """Unverified zones (faces, then gaps), faces cleared by rays, every gap, face areas."""
    grid = envelope_grid(targets)
    pitch = float(grid["pitch_m"]) if grid else 0.5
    # Rays from a uniform subset of points: memory stays flat on the 787 (RAY_SAMPLES caps
    # the samples along them further).
    pick = np.arange(len(cloud))
    if len(cloud) > RAY_POINTS:
        pick = np.sort(np.random.default_rng(0).choice(len(cloud), RAY_POINTS, replace=False))
    sub = cloud[pick]
    org = ray_origins(sub, pub) if grid and len(sub) else None
    empty = seen_empty(_xyz(sub), org, grid) if org is not None and grid else {}
    patches = targets.get("patches", [])
    zones, cleared = face_zones(c, patches, grid, empty, pitch)
    gaps = [gap_status(c, g, grid, empty) for g in targets.get("gaps", [])]
    areas = (sum(z["area_m2"] for z in zones), sum(p["area_m2"] for p in patches) or 1.0)
    return zones + [g for g in gaps if g["status"] == "unverified"], cleared, gaps, areas


def build(run: Path, cloud_path: Path | None = None) -> dict[str, Any]:
    pub = run / "public"
    summary = {k: v for k, v in read(run / "summary.json").items() if k in SUMMARY_KEYS}
    targets = read(pub / "scan_targets.json")
    platforms = read(pub / "platforms.json")
    fuse = read(pub / "result/fuse.json")
    cloud_file = cloud_path or pub / "result/cloud.ply"
    cloud = load_cloud(cloud_file) if cloud_file.is_file() else np.zeros(0, PLY_EMPTY)
    sigma, counts = report_sigma(cloud, pub, fuse)
    c = cells(cloud, sigma)
    # Surface regions: tiles over the measured cloud (finer for small objects).
    ext = float((c["centre"].max(0) - c["centre"].min(0)).max()) if len(c["points"]) else 0.0
    tile = TILE_M if ext > 8 else TILE_SMALL_M
    tk = np.floor(c["centre"] / tile).astype(np.int64)
    uniq, tinv = np.unique(tk, axis=0, return_inverse=True) if len(tk) else (np.zeros((0, 3)), tk)
    tinv = np.asarray(tinv).ravel()
    regions = []
    for i, key in enumerate(uniq):
        sel = tinv == i
        r = stats(sel, c, 1.0)
        r.pop("pts_per_m2")
        r["pts_per_m2"] = round(r["points"] / max(r["measured_m2"], 1e-6), 1)
        lo = key * tile
        r.update(kind="tile", bbox_m=[lo.round(2).tolist(), (lo + tile).round(2).tolist()],
                 centroid_m=c["centre"][sel].mean(0).round(2).tolist())  # fmt: skip
        r["status"] = tile_status(r)
        regions.append(r)
    regions.sort(key=lambda r: -r["measured_m2"])
    for i, r in enumerate(regions):
        r["id"] = f"R{i + 1}"
    zones, cleared, gaps, (unv, face) = unverified(c, targets, cloud, pub)
    whole = stats(np.ones(len(c["points"]), bool), c, 1.0)

    unv_share = unv / face
    contacts = [contact(c) for c in summary.get("collisions") or []]
    obj = [c for c in contacts if c["with"] == "object"]
    t = summary.get("scan_time_s", {})
    g3 = whole["grade3_share"]
    unresolved = float((summary.get("envelope_m3") or {}).get("unresolved") or 0.0)
    checks = criteria(summary, platforms, whole, (unv, face), gaps)
    ctx = {"obj": obj, "contacts": contacts, "unresolved_m3": unresolved,
           "drone_flew": bool(whole["drone_share"])}  # fmt: skip
    verdict = (
        "fail"
        if any(c["state"] == "fail" for c in checks)
        else "review"
        if any(c["state"] in ("warn", "unknown") for c in checks)
        else "pass"
    )
    return {
        "schema": SCHEMA,
        "run": run.name if run.name != "scan" else run.parent.name,
        "stage": summary.get("stage"),
        "sensors": fuse.get("sensors", []),
        "points": int(fuse.get("points") or len(cloud)),
        "measured_m2": whole["measured_m2"],
        "grade3_share": g3,
        "sigma_mm_mean": whole["sigma_mm"],
        "points_by_platform": fuse.get("merged", {}),
        "voxel_mm": round(1000 * float(fuse.get("voxel_m") or 0), 2),
        "scan_time_s": t,
        "time_box_s": mission_box_s(platforms),
        "envelope_m3": summary.get("envelope_m3", {}),
        "contacts": contacts,
        "contact_rounds_checked": summary.get("collision_rounds_checked"),
        "registration": registration(pub),
        "tile_m": tile,
        "regions": regions,
        "zones": zones,
        "seen_empty": cleared,
        "gaps": gaps,
        "unverified_face_share": round(unv_share, 4),
        "criteria": checks,
        "verdict": verdict,
        "action": action(checks, regions, zones, ctx),
        "method": {
            "voxel_m": VOXEL_M,
            "cell_m": CELL_M,
            "target_mm": TARGET_MM,
            "calibration": {
                "scale": SCALES,
                "points": counts,
                "raw_points": len(cloud) - sum(counts.values()),
            },
            "seen_empty": {
                "min_rays": MIN_CLEAR_RAYS,
                "gap_near_m": GAP_NEAR_M,
                "gap_cleared": GAP_CLEARED,
            },
            "min_pts_per_m2": MIN_PTS_PER_M2,
            "grade3_share": GRADE3_SHARE,
            "tile_m": tile,
            "note": "Points are pooled in 5 cm cells and tiled; an envelope face is unverified when no "
            "measured cell lies within one envelope cell of it and no scanner ray (from the System's own "
            "pose estimates) crossed it, a gap when no cell lies in its box, it is beside measured surface and "
            "rays did not cross it. Supported robots use offline point-to-surface RMS fits. "
            "Other points retain fused sigma. Grade is the expected share within 3 mm given each sigma. "
            "Proposed acceptance rules, not challenge law. Truth is not read: the Judge's "
            "coverage is shown separately (evaluator view).",
        },  # fmt: skip
    }


def registration(pub: Path) -> dict[str, Any]:
    """Pose quality the System itself measured: wall-target resection fit, drone ICP convergence."""
    g = [p.get("quality", {}) for p in read(pub / "ground/poses.json").get("poses", [])]
    out: dict[str, Any] = {}
    if g:
        out["ground"] = {
            "method": "wall-target resection",
            "stations": len(g),
            "fit_rms_sigma_max": round(max(x.get("fit_rms_sigma", 0) for x in g), 2),
            "check_max_sigma_max": round(max(x.get("check_max_sigma", 0) for x in g), 2),
            "targets_min": min(x.get("targets", 0) for x in g),
        }
    for name, rep in read(pub / "registration.json").items():
        its = sorted(k for k in rep if k.startswith("iter"))
        out[name] = {
            "method": "nav camera + ICP",
            "captures": rep.get("captures"),
            "fixed": rep.get("fixed"),
            "pairs": rep.get("pairs"),
            "last_step_mm": rep[its[-1]].get("step_mm_max") if its else None,
        }
    return out


def where(c: list[float]) -> str:
    return "(" + ", ".join(f"{v:.1f}" for v in c) + ") m"


FACING: dict[tuple[int, ...], str] = {
    (1, 0, 0): "+x",
    (-1, 0, 0): "−x",
    (0, 1, 0): "+y",
    (0, -1, 0): "−y",
    (0, 0, 1): "top",
    (0, 0, -1): "underside",
}


def facing(n: list[float]) -> str:
    return FACING.get(tuple(int(round(v)) for v in n), "oblique")


def action(  # noqa: PLR0911 - one return per rung of the action ladder
    checks: Rows,
    regions: Rows,
    zones: Rows,
    ctx: dict[str, Any],
) -> dict[str, Any]:
    """One recommended action, most severe first. ctx: obj, contacts, unresolved_m3, drone_flew."""
    obj, contacts = ctx["obj"], ctx["contacts"]
    unresolved_m3, drone_flew = ctx["unresolved_m3"], ctx["drone_flew"]
    state = {c["id"]: c["state"] for c in checks}
    if contacts:
        c = (obj or contacts)[0]
        what = "the object for damage" if obj else f"the {c.get('with', 'contact')} and the robot"
        return {"kind": "inspect", "at_m": c.get("p"),
                "text": f"Inspect {what} at {where(c.get('p', [0, 0, 0]))} ({c.get('vehicle', 'robot')} "
                f"hit {c.get('with', 'something')}; {len(contacts)} contact(s) in all) before "
                "releasing the scan."}  # fmt: skip
    if state.get("found") == "fail":
        return {"kind": "explore", "text": f"Do not release: no object surface was measured. Explore the "
                f"{unresolved_m3:.0f} m³ the cameras could not clear (blind corners, small parts) with "
                "the ground robot and drone, then rescan."}  # fmt: skip
    if state["time"] == "fail":
        return {"kind": "review", "text": "The scan overran the mission box: check battery state and "
                "plan length before the next run."}  # fmt: skip
    faces = sorted((z for z in zones if z["kind"] == "face"), key=lambda z: -z["area_m2"])
    if faces and state["unverified"] != "pass":
        z = faces[0]
        up = z.get("access") == "overhead" or z["normal"][2] > 0.5
        robot = (
            ("drone" if drone_flew else "drone (it stayed home this run)") if up else "ground robot"
        )
        return {"kind": "rescan", "region": z["id"], "at_m": z["centroid_m"],
                "text": f"Send the {robot} to face {z['id']} ({facing(z['normal'])} at "
                f"{where(z['centroid_m'])}): the cameras flagged it, the scan measured no surface "
                f"there." + (f" {sum(f['area_m2'] for f in faces):.0f} m² of flagged faces are "
                "unverified in all; start with the largest." if len(faces) > 1 else "")}  # fmt: skip
    blind = sorted((z for z in zones if z["kind"] == "gap"), key=lambda z: -z["contact_m2"])
    if blind:
        g = blind[0]
        return {"kind": "rescan", "region": g["id"], "at_m": g["centroid_m"],
                "text": f"Look into gap {g['id']} ({g['volume_m3']:.0f} m³ at {where(g['centroid_m'])}): "
                "no returns, so a part could hide there."}  # fmt: skip
    coarse = sorted(
        (r for r in regions if r["status"] == "coarse"), key=lambda r: -r["measured_m2"]
    )
    if coarse and state["uncertainty"] != "pass":
        r = coarse[0]
        return {"kind": "rescan", "region": r["id"], "at_m": r["centroid_m"],
                "text": f"Fly a close drone pass over region {r['id']} at {where(r['centroid_m'])}: "
                f"only {100 * r['grade3_share']:.0f} % of its points are 3 mm-grade."}  # fmt: skip
    open_ = [k for k, v in state.items() if v != "pass"]
    if open_:
        return {
            "kind": "review",
            "text": f"Review {', '.join(open_)} above before releasing the scan.",
        }
    return {"kind": "release", "text": "Release the scan: every check passed."}


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("run", type=Path, help="Scan run folder (holds public/ and summary.json)")
    ap.add_argument("--out", type=Path, help="Default: <run>/run-report.json")
    ap.add_argument("--cloud", type=Path, help="Default: <run>/public/result/cloud.ply")
    a = ap.parse_args()
    rep = build(a.run, a.cloud)
    out = a.out or a.run / "run-report.json"
    out.write_text(json.dumps(rep, indent=1) + "\n")
    sys.stdout.write(f"{out}: {rep['verdict']} · {rep['action']['text']}\n")


if __name__ == "__main__":
    main()
