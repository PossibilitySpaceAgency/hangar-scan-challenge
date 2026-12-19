"""Range images at a downsampled pixel grid. Shared convention with System's expected background."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from hangar.kernel.camera import Camera, pixel_centre
from hangar.kernel.raycast import MeshScene


def pixel_grid_rays(
    camera: Camera, downsample: int
) -> tuple[NDArray[np.float64], NDArray[np.float64], tuple[int, int]]:
    """Rays through the centre of each downsample x downsample block, row-major.

    Mask pixel (i, j) (row i, column j) covers full-resolution columns [j*d, (j+1)*d) and rows
    [i*d, (i+1)*d); its ray passes through the block centre ((j + 0.5) * d, (i + 0.5) * d).
    """
    k = camera.intrinsics
    d = downsample
    rows, cols = k.height_px // d, k.width_px // d
    jj, ii = np.meshgrid(np.arange(cols), np.arange(rows))
    uv = pixel_centre(jj.ravel(), ii.ravel()) * d  # (j + 0.5) * d
    origins, dirs = camera.pixel_to_ray(uv)
    return origins, dirs, (rows, cols)


def render_range(camera: Camera, scene: MeshScene, downsample: int) -> NDArray[np.float32]:
    """Euclidean range to the first hit per mask pixel; inf where the ray escapes."""
    origins, dirs, shape = pixel_grid_rays(camera, downsample)
    hits = scene.cast(origins, dirs)
    return hits.t.astype(np.float32).reshape(shape)
