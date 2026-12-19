"""Platform measurement faults applied before observations leave Sim."""

from collections.abc import Mapping

import numpy as np
from numpy.typing import ArrayLike


def datum_fixes(fixes: Mapping[str, ArrayLike], ts_offset_mm: ArrayLike) -> dict[str, list[float]]:
    """Translate all visible total-station fixes by the same survey bias in map axes.

    A caller supplies one offset for the whole mission. Sim keeps that offset
    private. Missing fixes stay missing and independent cameras keep their own datum.
    """
    offset = np.asarray(ts_offset_mm, dtype=float) / 1000
    if offset.shape != (3,) or not np.isfinite(offset).all():
        raise ValueError("ts_offset_mm must contain three finite values")
    out = {}
    for key, position in fixes.items():
        xyz = np.asarray(position, dtype=float)
        if xyz.shape != (3,) or not np.isfinite(xyz).all():
            raise ValueError("expected finite tracker coordinates in metres")
        out[key] = (xyz + offset if key.startswith("ts") else xyz).tolist()
    return out
