"""Merge measured foreground batches from ground and drone in the survey frame."""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import numpy as np
from numpy.typing import NDArray

from hangar.artifacts.scans import TlsSpec

F = NDArray[np.float64]
LADDER = (0.001, 0.0015, 0.002, 0.0025, 0.003, 0.004)
MAX_POINTS = 70_000_000
_SOURCES = [("sensor", "u1"), ("platform", "u1"), ("scan", "<u4"), ("ray", "<u4")]
_RAW = np.dtype([("xyz", "<f4", 3), ("sigma", "<f4"), ("normal", "<f4", 3), *_SOURCES])
FUSED = np.dtype(
    [(a, "<f4") for a in "xyz"] + _SOURCES + [("sigma_mm", "<f4"), ("n", "u1"), ("mask", "u1")]
)


def ground_sigma(spec: TlsSpec, range_m: F, fit_rms_sigma: float | F) -> F:
    """TLS error plus resection RMS in units of the assumed 0.5 mm survey sigma."""
    return np.hypot(spec.point_sigma_m(range_m), 0.0005 * fit_rms_sigma)


def drone_sigma(
    t: F, noise_m: float, t_opt_m: float, scale_sigma: float, anchor_rms_m: float | F | None = None
) -> F:
    """Depth, scale and registration errors. Unanchored captures use a 3 mm prior."""
    rms = np.asarray(np.nan if anchor_rms_m is None else anchor_rms_m)
    reg = np.where(np.isfinite(rms), np.maximum(0.0005, rms), 0.003)
    return np.hypot(np.hypot(noise_m * (t / t_opt_m) ** 2, scale_sigma * t), reg)


@dataclass(frozen=True)
class Returns:
    """One platform's world XYZ, sigma (metres), normals facing the scanner and source IDs."""

    xyz: np.ndarray
    sigma: np.ndarray
    normals: np.ndarray
    platform: int
    sensor: int | np.ndarray
    scan: int | np.ndarray
    ray: np.ndarray

    def pack(self, sensors: int) -> np.ndarray:
        n = len(self.xyz)
        if (
            self.platform not in (0, 1)
            or np.shape(self.xyz) != (n, 3)
            or np.shape(self.normals) != (n, 3)
        ):
            raise ValueError("expected platform 0 or 1 and matching N x 3 positions and normals")
        raw = np.empty(n, _RAW)
        raw["xyz"], raw["sigma"], raw["normal"] = self.xyz, self.sigma, self.normals
        if not all(np.isfinite(raw[k]).all() for k in ("xyz", "normal", "sigma")):
            raise ValueError("non-finite position, sigma or normal")
        if np.any(raw["sigma"] <= 0) or np.any(~raw["normal"].any(axis=1)):
            raise ValueError("expected positive sigma and nonzero normals")
        for name, _ in _SOURCES:
            ids = np.asarray(getattr(self, name))
            limit = sensors if name == "sensor" else 2**32
            if ids.dtype.kind not in "iu" or np.any(ids < 0) or np.any(ids >= limit):
                raise ValueError(f"invalid {name} index")
            raw[name] = ids
        return raw


def _keys(xyz: np.ndarray, width_um: int) -> np.ndarray:
    # Integer micrometres put negative coordinates on the same boundaries at every level.
    cells = np.floor(xyz.astype(np.float64) * 1e6).astype(np.int64) // width_um
    return np.asarray(np.ravel_multi_index((cells + 2**19).T, (2**20,) * 3))


def _starts(keys: np.ndarray) -> np.ndarray:
    return np.flatnonzero(np.r_[True, keys[1:] != keys[:-1]])


def _faces(normals: np.ndarray, starts: np.ndarray) -> np.ndarray:
    """Split only ambiguous voxels by normal octant. No two normals in one octant oppose."""
    # Component intervals bound every pairwise dot product from below.
    lo = np.minimum.reduceat(normals, starts)
    hi = np.maximum.reduceat(normals, starts)
    bound = np.minimum(np.minimum(lo * lo, hi * hi), lo * hi).sum(axis=1)
    sizes = np.diff(np.r_[starts, len(normals)])
    split = bound < 0
    # Resolve loose bounds exactly for ordinary multiplicities. For dense voxels keep
    # the conservative split rather than spend quadratic memory on coincident returns.
    for n in np.unique(sizes[split & (sizes <= 16)]):
        group = np.flatnonzero(split & (sizes == n))
        block = normals[starts[group, None] + np.arange(n)]
        split[group] = (block @ block.transpose(0, 2, 1) < 0).any(axis=(1, 2))
    return np.repeat(split, sizes) * (
        (normals < 0).astype(np.uint8) @ np.array([1, 2, 4], np.uint8)
    )


def _merge(raw: np.ndarray, voxel_m: float) -> np.ndarray:
    keys = _keys(raw["xyz"], round(voxel_m * 1e6))
    order = np.lexsort((raw["sigma"], keys))
    keys = keys[order]
    starts = _starts(keys)
    faces = _faces(raw["normal"][order].astype(np.float64), starts)
    if faces.any():
        idx = np.lexsort((faces, keys))
        order = order[idx]
        starts = np.flatnonzero(np.r_[True, (np.diff(keys[idx]) != 0) | (np.diff(faces[idx]) != 0)])
    out = np.empty(len(starts), FUSED)
    best = order[starts]
    w = raw["sigma"][order].astype(np.float64) ** -2
    total = np.add.reduceat(w, starts)
    for i, a in enumerate("xyz"):
        out[a] = np.add.reduceat(w * raw["xyz"][order, i], starts) / total
    for name, _ in _SOURCES:
        out[name] = raw[name][best]
    out["sigma_mm"] = 1000 / np.sqrt(total)
    out["n"] = np.minimum(255, np.diff(np.r_[starts, len(order)]))
    out["mask"] = np.bitwise_or.reduceat(1 << raw["platform"][order], starts)
    return out


def _spill(tmp: Path, batches: Iterable[Returns], sensors: int) -> dict[str, int]:
    counts = {"ground": 0, "drone": 0}
    for batch in batches:
        if not len(batch.xyz):
            continue
        raw = batch.pack(sensors)
        counts[("ground", "drone")[batch.platform]] += len(raw)
        # Every voxel width divides 240 mm. Group spatial tiles into 256 disk
        # partitions to avoid thousands of tiny files or unbounded open descriptors.
        tiles = _keys(raw["xyz"], 240_000)
        bucket = (tiles.astype(np.uint64) * np.uint64(11400714819323198485)) >> 56
        order = np.argsort(bucket, kind="stable")
        starts = _starts(bucket[order])
        for s, e in zip(starts, np.r_[starts[1:], len(raw)], strict=True):
            path = tmp / f"{bucket[order[s]]:03}.bin"
            with path.open("ab") as f:
                raw[order[s:e]].tofile(f)
    return counts


def _header(n: int) -> bytes:
    types = {"<f4": "float", "|u1": "uchar", "<u4": "uint"}
    props = "".join(f"property {types[FUSED[k].str]} {k}\n" for k in FUSED.names or ())
    return (
        "ply\nformat binary_little_endian 1.0\ncomment world metres, sensors in fuse.json\n"
        f"element vertex {n:012d}\n{props}end_header\n"
    ).encode("ascii")


def _occupied_over(tmp: Path, voxel: float, limit: int) -> bool:
    """True when the occupied voxels alone exceed the limit. Face splits only add points, so
    the full merge would fail too; counting keys costs a fraction of a merge."""
    width = round(voxel * 1e6)
    count = 0
    for path in sorted(tmp.glob("*.bin")):
        keys = np.sort(_keys(np.fromfile(path, _RAW)["xyz"], width))
        count += len(_starts(keys)) if len(keys) else 0
        if count > limit:
            return True
    return False


def _attempt(tmp: Path, voxel: float, limit: int) -> dict[str, int] | None:
    points = ground = both = 0
    with (tmp / "cloud.ply").open("wb") as f:
        f.write(_header(0))
        for path in sorted(tmp.glob("*.bin")):
            chunk = _merge(np.fromfile(path, _RAW), voxel)
            points += len(chunk)
            if points > limit:
                return None
            ground += int(np.count_nonzero(chunk["platform"] == 0))
            both += int(np.count_nonzero(chunk["mask"] == 3))
            chunk.tofile(f)
        f.seek(0)
        f.write(_header(points))
    return {"ground": ground, "drone": points - ground, "both_contributed": both}


def merge_stages(  # noqa: PLR0913
    batches: Iterable[Returns],
    sensors: list[str],
    out: Path,
    *,
    registration: dict[str, Any] | None = None,
    voxel_m: float = 0.0015,
    max_points: int = MAX_POINTS,
) -> dict[str, Any]:
    """Consume once, then try progressively larger voxels. Never publish an oversized PLY."""
    if voxel_m not in LADDER or not 0 < max_points <= MAX_POINTS or len(sensors) > 256:
        raise ValueError("invalid voxel ladder, point budget or sensor table")
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as work:
        tmp = Path(work)
        counts = _spill(tmp, batches, len(sensors))
        raw = counts["ground"] + counts["drone"]
        for voxel in LADDER[LADDER.index(voxel_m) :]:
            if raw > max_points and _occupied_over(tmp, voxel, max_points):
                continue
            merged = _attempt(tmp, voxel, max_points)
            if merged is not None:
                break
        else:
            raise ValueError("fusion point budget exceeded at 4 mm")
        points = merged["ground"] + merged["drone"]
        report = dict(
            points=points,
            sensors=sensors,
            registration=registration or {},
            voxel_m=voxel,
            per_platform=counts,
            merged=merged,
            frame="world_m",
            status="ok" if points else "no_foreground",
        )
        (tmp / "fuse.json").write_text(json.dumps(report, allow_nan=False, indent=1) + "\n")
        for name in ("cloud.ply", "fuse.json"):
            (tmp / name).replace(out / name)
        return report
