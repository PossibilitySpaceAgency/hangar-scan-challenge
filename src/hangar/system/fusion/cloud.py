"""Fuse scans into one object-only world-frame PLY with per-point provenance.

Generic over acquisition stages: it reads any ``hsc.scan/1`` folder and the matching
``PoseEstimate`` (per sensor, or per scan for a moving platform). A point is kept when
1. it returns before the map surface along the same estimated ray (foreground),
2. it lies farther than a noise band from every map triangle, and
3. it falls inside the open envelope, dilated by ``crop_dilate`` cells.
Port of the deleted held ``recon/fixed.py`` foreground test (D29), without the legacy panorama branches.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from hangar.artifacts import Envelope
from hangar.artifacts.scans import PoseEstimate, read_scan, scan_folders
from hangar.site import HangarMap
from hangar.system.acquire.fixed_tls import dilate, open_cells

BATCH = 2_000_000
VERTEX = np.dtype(
    [("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("sensor", "u1"), ("scan", "<u2"), ("ray", "<u4")]
)


@dataclass(frozen=True)
class FuseParams:
    gate_sigmas: float = 4.0
    """Foreground: measured range shorter than the map's by this many point sigmas (+ floor)."""
    band_sigmas: float = 4.0
    floor_m: float = 0.008
    near_candidate_m: float = 2.0
    crop_dilate: int = 1
    voxel_m: float = 0.0
    """Thin the PLY to one point per voxel (0 = off). 1 mm removed 3 % of the 787 cloud."""


def header(n: int) -> bytes:
    return (
        "ply\nformat binary_little_endian 1.0\ncomment hsc world frame, metres\n"
        "comment sensor indexes report.json sensors; scan and ray index its observation\n"
        f"element vertex {n:012d}\nproperty float x\nproperty float y\nproperty float z\n"
        "property uchar sensor\nproperty ushort scan\nproperty uint ray\nend_header\n"
    ).encode("ascii")


def read_cloud(path: Path) -> NDArray[Any]:
    """Memory-map a cloud written by ``fuse``."""
    from hangar.system.fusion.tiles import FUSED

    with path.open("rb") as f:
        raw = f.read(1024)
    end = raw.index(b"end_header\n") + len(b"end_header\n")
    n = int(raw.split(b"element vertex ")[1].split(b"\n")[0])
    dtype = FUSED if b"property uchar platform\n" in raw[:end] else VERTEX
    return np.memmap(path, dtype=dtype, mode="r", offset=end, shape=(n,))


def _crop_mask(env: Envelope, p: FuseParams) -> NDArray[np.bool_]:
    _, flat = open_cells(env, p.near_candidate_m)
    mask = flat.reshape(env.grid.shape)
    return dilate(mask, p.crop_dilate) if p.crop_dilate else mask


class Fuser:
    """Foreground, map band and envelope crop for one map and envelope."""

    def __init__(self, hangar: HangarMap, env: Envelope, params: FuseParams | None = None):
        self.p = params or FuseParams()
        self.scene = hangar.scene()
        self.crop = _crop_mask(env, self.p)
        self.origin = np.asarray(env.grid.origin_m)
        self.pitch = env.grid.pitch_m
        self.shape = np.asarray(env.grid.shape)

    def points(
        self, t: NDArray[np.float64], d: NDArray[np.float32], r: NDArray[np.float64],
        sigma: tuple[float, float],
    ) -> tuple[NDArray[np.float64], NDArray[np.int64]]:  # fmt: skip
        """World points kept from finite returns r along sensor-frame directions d, and the
        indices into r of the points kept."""
        p = self.p
        w = d.astype(np.float64) @ t[:3, :3].T
        sig = sigma[0] + sigma[1] * r
        expected = self.scene.cast(np.broadcast_to(t[:3, 3], w.shape), w).t
        fg = np.flatnonzero(r + p.floor_m + p.gate_sigmas * sig < expected)
        pts = t[:3, 3] + w[fg] * r[fg, None]
        idx = np.rint((pts - self.origin) / self.pitch).astype(np.int64)
        inb = np.all((idx >= 0) & (idx < self.shape), axis=1)
        keep = np.zeros(len(pts), bool)
        keep[inb] = self.crop[idx[inb, 0], idx[inb, 1], idx[inb, 2]]
        cand = np.flatnonzero(keep)
        if len(cand):
            band = p.floor_m + p.band_sigmas * sig[fg][cand]
            keep[cand] = self.scene.distance(pts[cand]) > band
        k = np.flatnonzero(keep)
        return pts[k], fg[k]

    def fuse(self, obs: Path, poses: list[PoseEstimate], out: Path) -> dict[str, Any]:
        by_sensor = {q.sensor_id: q for q in poses if q.scan is None}
        by_scan = {(q.sensor_id, q.scan): q for q in poses if q.scan is not None}
        sensors = sorted({q.sensor_id for q in poses})
        out.mkdir(parents=True, exist_ok=True)
        per = {s: {"rays": 0, "returns": 0, "points": 0} for s in sensors}
        skipped: list[str] = []
        count = 0
        with (out / "cloud.ply").open("wb") as f:
            f.write(header(0))
            for folder in scan_folders(obs):
                rec, ranges, dirs = read_scan(folder)
                pose = by_scan.get((rec.sensor_id, rec.scan)) or by_sensor.get(rec.sensor_id)
                if pose is None:
                    skipped.append(f"{folder.relative_to(obs)}: no pose estimate")
                    continue
                stat = per[rec.sensor_id]
                stat["rays"] += rec.count
                for s in range(0, rec.count, BATCH):
                    e = min(rec.count, s + BATCH)
                    r = np.asarray(ranges[s:e], dtype=np.float64)
                    valid = np.flatnonzero(np.isfinite(r))
                    stat["returns"] += len(valid)
                    if not len(valid):
                        continue
                    d = dirs[s:e] if dirs is not None else rec.window.directions(s, e)  # type: ignore[union-attr]
                    pts, kept = self.points(pose.matrix, d[valid], r[valid], rec.point_sigma_m)
                    v = np.empty(len(pts), VERTEX)
                    v["x"], v["y"], v["z"] = pts.T.astype(np.float32)
                    v["sensor"] = sensors.index(rec.sensor_id)
                    v["scan"] = rec.scan
                    v["ray"] = (s + valid[kept]).astype(np.uint32)
                    v.tofile(f)
                    count += len(pts)
                    stat["points"] += len(pts)
            f.seek(0)
            f.write(header(count))
        report = {
            "points": count,
            "sensors": sensors,
            "per_sensor": per,
            "skipped": skipped,
            "params": asdict(self.p),
            "frame": "world_m",
            "status": "ok" if count else "no_foreground",
        }
        (out / "fuse.json").write_text(json.dumps(report, indent=1) + "\n")
        return report
