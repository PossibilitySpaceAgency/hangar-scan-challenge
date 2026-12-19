"""Voxel thinning of a fused cloud, out of core: keep one measured point per voxel.

No averaging, so every kept point is still one real return with its provenance. A surface
point covered within 3 mm before thinning stays within 3 mm + voxel * sqrt(3) after it, and
in practice almost always within 3 mm when the voxel is small against the spacing.
Two passes: split the cloud into x slabs on disk, then deduplicate voxel keys per slab.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np

from hangar.system.fusion.cloud import BATCH, VERTEX, header, read_cloud

SLAB_POINTS = 30_000_000
_BITS = 21
_OFF = 1 << (_BITS - 1)


def _keys(c: np.ndarray, voxel: float) -> np.ndarray:
    i = [np.floor(c[a] / voxel).astype(np.int64) + _OFF for a in ("x", "y", "z")]
    return (i[0] << (2 * _BITS)) | (i[1] << _BITS) | i[2]


def thin(src: Path, dst: Path, voxel_m: float) -> dict[str, int | float]:
    """Write ``dst`` with one point per ``voxel_m`` cube of ``src``. Returns counts."""
    cloud = read_cloud(src)
    n = len(cloud)
    if not n:
        shutil.copy(src, dst)
        return {"before": 0, "after": 0, "voxel_m": voxel_m}
    lo, hi = np.inf, -np.inf
    for s in range(0, n, BATCH):
        x = cloud["x"][s : s + BATCH]
        lo, hi = min(lo, float(x.min())), max(hi, float(x.max()))
    slabs = max(1, int(np.ceil(n / SLAB_POINTS)))
    width = (hi - lo) / slabs + 1e-6
    tmp = dst.parent / (dst.name + ".slabs")
    tmp.mkdir(exist_ok=False)
    files = [(tmp / f"{i:04d}.bin").open("wb") for i in range(slabs)]
    for s in range(0, n, BATCH):
        c = np.asarray(cloud[s : s + BATCH])
        slab = np.minimum(((c["x"] - lo) / width).astype(np.int64), slabs - 1)
        order = np.argsort(slab, kind="stable")
        bounds = np.searchsorted(slab[order], np.arange(slabs + 1))
        for i in range(slabs):
            if bounds[i + 1] > bounds[i]:
                c[order[bounds[i] : bounds[i + 1]]].tofile(files[i])
    for f in files:
        f.close()
    kept = 0
    with dst.open("wb") as out:
        out.write(header(0))
        for i in range(slabs):
            path = tmp / f"{i:04d}.bin"
            c = np.fromfile(path, dtype=VERTEX)
            path.unlink()
            _, first = np.unique(_keys(c, voxel_m), return_index=True)
            c[np.sort(first)].tofile(out)
            kept += len(first)
        out.seek(0)
        out.write(header(kept))
    tmp.rmdir()
    return {"before": n, "after": kept, "voxel_m": voxel_m}
