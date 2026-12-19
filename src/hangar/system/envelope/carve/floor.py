"""Second pass on ambiguous floor cells using only the registered mask and map rays."""

from dataclasses import dataclass
from itertools import product

import numpy as np
from numpy.typing import NDArray

from hangar.artifacts import NO_CHANGE
from hangar.kernel.camera import Camera, pixel_centre

CORNERS = np.array(list(product([-0.5, 0.5], repeat=3)))
MARGIN_PX = 3
MIN_VIEWS = 2


@dataclass(frozen=True)
class FloorView:
    camera: Camera
    mask: NDArray[np.uint8]
    background_m: NDArray[np.float32]
    downsample: int

    def unchanged(self) -> NDArray[np.bool_]:
        """Require the surrounding mask pixels too. Missing or off-image blocks abstain."""
        h, w = self.mask.shape
        clean = self.mask == NO_CHANGE
        for _ in range(MARGIN_PX):
            pad = np.pad(clean, 1)
            clean = np.logical_and.reduce(
                [pad[i : i + h, j : j + w] for i, j in product(range(3), repeat=2)]
            )
        return clean


def clear_cells(view: FloorView, xyz: NDArray[np.float64], pitch: float) -> NDArray[np.bool_]:
    """One vote only if every sampled ray crossing the cube reaches it and sees no change."""
    result = np.zeros(len(xyz), bool)
    if view.camera.intrinsics.has_distortion or not len(xyz):
        return result
    corners = xyz[:, None, :] + pitch * CORNERS
    projected = view.camera.world_to_pixel(corners.reshape(-1, 3))
    uv = projected.uv.reshape(-1, 8, 2) / view.downsample
    full = (projected.depth_m.reshape(-1, 8) > 0).all(1)
    full &= ((uv >= 0) & (uv < view.mask.shape[::-1])).all((1, 2))
    rows = np.flatnonzero(full)
    lo = np.floor(uv[rows].min(1)).astype(int)
    size = np.floor(uv[rows].max(1)).astype(int) - lo + 1
    # Bound temporary ray storage at near-camera cells. Oversized footprints abstain.
    use = np.flatnonzero(size.prod(1) <= 4096)
    clean = view.unchanged()
    for start in range(0, len(use), 128):
        k = use[start : start + 128]
        indices = rows[k]
        result[indices] = _check(view, clean, (xyz[indices], pitch), (lo[k], size[k]))
    return result


def _check(
    view: FloorView,
    clean: np.ndarray,
    cubes: tuple[np.ndarray, float],
    windows: tuple[np.ndarray, np.ndarray],
) -> NDArray[np.bool_]:
    xyz, pitch = cubes
    lo, size = windows
    area = size.prod(1)
    ids = np.repeat(np.arange(len(area)), area)
    step = np.arange(len(ids)) - np.repeat(area.cumsum() - area, area)
    j = lo[ids, 0] + step % size[ids, 0]
    i = lo[ids, 1] + step // size[ids, 0]
    origins, dirs = view.camera.pixel_to_ray(pixel_centre(j, i) * view.downsample)
    delta = xyz[ids] - origins
    # Slab intersection. A parallel ray outside a slab misses the cube.
    parallel = dirs == 0
    safe = np.where(parallel, 1.0, dirs)
    a, b = (delta - pitch / 2) / safe, (delta + pitch / 2) / safe
    entry = np.where(parallel, -np.inf, np.minimum(a, b)).max(1)
    leave = np.where(parallel, np.inf, np.maximum(a, b)).min(1)
    crosses = (entry > 0) & (entry < leave) & ~(parallel & (np.abs(delta) > pitch / 2)).any(1)
    background = view.background_m[i, j]
    valid = clean[i, j] & np.isfinite(background) & (background > entry)
    votes = np.zeros(len(xyz), bool)
    votes[ids[crosses]] = True
    votes[ids[crosses & ~valid]] = False
    return votes
