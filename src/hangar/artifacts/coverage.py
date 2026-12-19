"""CoverageMap: Design's raycast coverage of the empty search volume for one installation (P3)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from hangar.artifacts.envelope import GridSpec

SCHEMA = "hsc.coverage/1"


@dataclass(frozen=True)
class CoverageMap:
    installation: str
    grid: GridSpec
    status: NDArray[np.int8]
    """Flat, grid 'ij' order. Kernel node status: 0 in volume, 1 above roof, 2 structure."""
    views: NDArray[np.uint8]
    gsd_mm: NDArray[np.float32]
    """Best ground sample distance over the seeing cameras; NaN where unseen."""
    sep60: NDArray[np.bool_]
    """At least two views at least 60 degrees apart."""
    crane_x_m: float | None
    min_views_required: int = 3
    stats: dict[str, Any] = field(default_factory=dict)
    per_camera: tuple[dict[str, Any], ...] = ()
    blockers: tuple[dict[str, Any], ...] = ()

    @property
    def denominator_cells(self) -> int:
        return int((self.status == 0).sum())

    def save(self, directory: str | Path) -> None:
        d = Path(directory)
        d.mkdir(parents=True, exist_ok=True)
        meta = {
            "schema": SCHEMA,
            "installation": self.installation,
            "grid": self.grid.to_dict(),
            "crane_x_m": self.crane_x_m,
            "denominator_cells": self.denominator_cells,
            "min_views_required": self.min_views_required,
            "stats": self.stats,
            "per_camera": list(self.per_camera),
            "blockers": list(self.blockers),
        }
        (d / "coverage.json").write_text(json.dumps(meta, indent=1) + "\n")
        np.savez_compressed(
            d / "coverage.npz", status=self.status, views=self.views, gsd_mm=self.gsd_mm,
            sep60=self.sep60,
        )  # fmt: skip

    @staticmethod
    def load(directory: str | Path) -> CoverageMap:
        d = Path(directory)
        meta = json.loads((d / "coverage.json").read_text())
        if meta.get("schema") != SCHEMA:
            raise ValueError(f"expected schema {SCHEMA}, got {meta.get('schema')!r}")
        with np.load(d / "coverage.npz") as z:
            a = {k: z[k] for k in ("status", "views", "gsd_mm", "sep60")}
        return CoverageMap(
            meta["installation"], GridSpec.from_dict(meta["grid"]), a["status"], a["views"],
            a["gsd_mm"], a["sep60"], meta["crane_x_m"], meta["min_views_required"],
            meta["stats"], tuple(meta["per_camera"]), tuple(meta["blockers"]),
        )  # fmt: skip
