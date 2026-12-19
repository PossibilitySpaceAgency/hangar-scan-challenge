"""Merge registered captures into the object PLY: crop to the envelope region, drop points on the
mapped hangar (floor, walls), thin on a voxel grid. Every point is a measured return."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from hangar.kernel.raycast import MeshScene
from hangar.system.experiments.aerial.plan import Box

F = NDArray[np.float64]


def fuse(
    captures: Iterable[F], hangar: MeshScene, box: Box, voxel_m: float = 0.0015
) -> tuple[F, NDArray[np.uint8]]:
    """Stream world-frame captures: crop to the box (+0.3 m), drop points within 8 mm of the map
    (floor, walls), keep the first point per voxel. Returns points and a per-point sensor tag."""
    keys, pts = [], []
    for w in captures:
        p = w[box.contains(w, 0.3)]
        if len(p):
            p = p[hangar.distance(p) > 0.008]
        if len(p) == 0:
            continue
        k = _pack(np.floor(p / voxel_m).astype(np.int64))
        k, first = np.unique(k, return_index=True)
        keys.append(k)
        pts.append(p[first].astype(np.float32))
        if len(keys) >= 64:  # consolidate so memory tracks the output, not the input
            keys, pts = _dedupe(keys, pts)
    if not keys:
        return np.zeros((0, 3)), np.zeros(0, np.uint8)
    keys, pts = _dedupe(keys, pts)
    out = pts[0].astype(np.float64)
    return out, np.ones(len(out), np.uint8)


def _dedupe(
    keys: list[NDArray[np.int64]], pts: list[NDArray[np.float32]]
) -> tuple[list[NDArray[np.int64]], list[NDArray[np.float32]]]:
    k, first = np.unique(np.concatenate(keys), return_index=True)
    return [k], [np.concatenate(pts)[first]]


def _pack(k: NDArray[np.int64]) -> NDArray[np.int64]:
    """Three voxel indices (|i| < 2**20) packed into one int64 key."""
    off = k + (1 << 20)
    return (off[:, 0] << 42) | (off[:, 1] << 21) | off[:, 2]


def write_ply(path: Path, points: F, sensor: NDArray[np.uint8]) -> None:
    """Binary little-endian PLY: float x, y, z and uchar sensor, like the sample scan.ply."""
    dt = np.dtype([("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("sensor", "u1")])
    rec = np.empty(len(points), dt)
    rec["x"], rec["y"], rec["z"] = points[:, 0], points[:, 1], points[:, 2]
    rec["sensor"] = sensor
    head = (
        "ply\nformat binary_little_endian 1.0\n"
        f"element vertex {len(points)}\nproperty float x\nproperty float y\nproperty float z\n"
        "property uchar sensor\nend_header\n"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as f:
        f.write(head.encode())
        f.write(rec.tobytes())
