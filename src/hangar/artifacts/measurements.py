"""Measurements: what Sim hands to System. Per-camera change masks and visual landmarks (E1: no truth)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from hangar.kernel.camera import Camera
from hangar.kernel.raycast import MeshScene

SCHEMA = "hsc.measurements/2"
NO_CHANGE = 0
CHANGE = 1
NO_DATA = 255
"""Lost camera, saturated or otherwise invalid pixel: never evidence (E2)."""


@dataclass(frozen=True)
class Measurements:
    installation: str
    """Name of the Installation these were captured with."""
    masks: dict[str, NDArray[np.uint8]]
    """Camera id -> (rows, cols) uint8 mask, row-major, row 0 at image top."""
    downsample: int = 1
    """Mask pixel (i, j) covers full-resolution pixels [i*d, (i+1)*d) on each axis."""
    meta: dict[str, Any] = field(default_factory=dict)
    """Capture metadata a real system would have (timestamps, exposure). Never truth."""

    landmarks: dict[str, dict[str, list[list[float]]]] = field(default_factory=dict)
    """Camera -> background/capture -> rows of public map feature ID and measured u,v."""

    def __post_init__(self) -> None:
        for cam, m in self.masks.items():
            if m.dtype != np.uint8 or m.ndim != 2:
                raise ValueError(f"mask {cam}: expected 2-D uint8, got {m.dtype} {m.shape}")
            bad = ~np.isin(m, (NO_CHANGE, CHANGE, NO_DATA))
            if bad.any():
                raise ValueError(f"mask {cam}: {int(bad.sum())} pixels with unknown codes")

    def save(self, directory: str | Path) -> None:
        d = Path(directory)
        d.mkdir(parents=True, exist_ok=True)
        meta = {
            "schema": SCHEMA,
            "installation": self.installation,
            "downsample": self.downsample,
            "cameras": sorted(self.masks),
            "meta": self.meta,
            "landmarks": self.landmarks,
        }
        (d / "measurements.json").write_text(json.dumps(meta, indent=1) + "\n")
        np.savez_compressed(d / "measurements.npz", **self.masks)  # pyright: ignore[reportArgumentType]

    @staticmethod
    def load(directory: str | Path) -> Measurements:
        d = Path(directory)
        meta = json.loads((d / "measurements.json").read_text())
        if meta.get("schema") not in ("hsc.measurements/1", SCHEMA):
            raise ValueError(f"expected schema {SCHEMA}, got {meta.get('schema')!r}")
        with np.load(d / "measurements.npz") as z:
            masks = {k: z[k] for k in meta["cameras"]}
        return Measurements(
            meta["installation"], masks, meta["downsample"], meta["meta"], meta.get("landmarks", {})
        )


def map_features(camera: Camera, scene: MeshScene, crane: NDArray[np.bool_]) -> NDArray[np.float64]:
    """Synthetic landmark atlas on the approved empty map. IDs are nominal ray indices."""
    k = camera.intrinsics
    x, y = np.meshgrid(np.linspace(0.05, 0.95, 14), np.linspace(0.05, 0.95, 10))
    uv = np.column_stack((x.ravel() * k.width_px, y.ravel() * k.height_px))
    o, direction = camera.pixel_to_ray(uv)
    hit = scene.cast(o, direction)
    valid = (hit.primitive_id >= 0) & (hit.t > 1.0)
    valid[valid] &= ~crane[hit.primitive_id[valid]]
    points = np.full_like(o, np.nan)
    points[valid] = o[valid] + direction[valid] * hit.t[valid, None]
    return points
