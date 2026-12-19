"""Envelope: System's pass-1 output and the handoff to later passes (E4)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

SCHEMA = "hsc.envelope/2"
EXCLUDED = 0
"""Not part of the search volume (structure, above the roof). Carries its reason in `excluded_reason`."""
RULED_OUT = 1
"""At least one valid view contradicts occupancy."""
CANDIDATE = 2
"""No contradiction and enough supporting views."""
UNRESOLVED = 3
"""No contradiction and too little evidence either way."""
CELL_CLASS = {
    EXCLUDED: "excluded",
    RULED_OUT: "ruled_out",
    CANDIDATE: "candidate",
    UNRESOLVED: "unresolved",
}


@dataclass(frozen=True)
class GridSpec:
    """Regular grid of cell centres: centre(i, j, k) = origin + pitch * (i, j, k)."""

    origin_m: tuple[float, float, float]
    pitch_m: float
    shape: tuple[int, int, int]

    def centres(self) -> NDArray[np.float64]:
        """(nx*ny*nz, 3) cell centres in 'ij' (x-major) order."""
        axes = [self.origin_m[a] + self.pitch_m * np.arange(self.shape[a]) for a in range(3)]
        return np.stack(np.meshgrid(*axes, indexing="ij"), -1).reshape(-1, 3).astype(np.float64)

    def to_dict(self) -> dict[str, Any]:
        return {"origin_m": list(self.origin_m), "pitch_m": self.pitch_m, "shape": list(self.shape)}

    @staticmethod
    def from_dict(d: dict[str, Any]) -> GridSpec:
        o, s = d["origin_m"], d["shape"]
        return GridSpec((o[0], o[1], o[2]), float(d["pitch_m"]), (s[0], s[1], s[2]))


@dataclass(frozen=True)
class Region:
    """One connected group of candidate cells."""

    id: int
    cells: int
    volume_m3: float
    bbox_min_m: tuple[float, float, float]
    bbox_max_m: tuple[float, float, float]
    centroid_m: tuple[float, float, float]
    mean_support: float
    """Mean supporting views per cell: a quality signal, not a probability."""


@dataclass(frozen=True)
class Envelope:
    grid: GridSpec
    cls: NDArray[np.int8]
    """Flat per-cell class, grid 'ij' order."""
    support: NDArray[np.uint8]
    contradiction: NDArray[np.uint8]
    views: NDArray[np.uint8]
    """Cameras with a valid, unblocked view of the cell centre."""
    regions: tuple[Region, ...]
    installation: str
    method: dict[str, Any] = field(default_factory=dict)
    recovery_reason: str | None = None
    """Set when the envelope is empty or covers everything (E4)."""

    survey_cls: NDArray[np.int8] | None = None
    survey_regions: tuple[Region, ...] | None = None
    clearance_cls: NDArray[np.int8] | None = None

    @property
    def survey(self) -> NDArray[np.int8]:
        """Survey seeds and uncertainty before floor refinement. Legacy runs used cls."""
        return self.cls if self.survey_cls is None else self.survey_cls

    @property
    def survey_bounds(self) -> tuple[Region, ...]:
        return self.regions if self.survey_regions is None else self.survey_regions

    @property
    def clearance(self) -> NDArray[np.int8]:
        """Independent input to platform collision policies. Never infer from survey extent."""
        return self.cls if self.clearance_cls is None else self.clearance_cls

    def volumes_m3(self) -> dict[str, float]:
        cell = self.grid.pitch_m**3
        return {name: float((self.cls == k).sum()) * cell for k, name in CELL_CLASS.items()}

    def save(self, directory: str | Path) -> None:
        d = Path(directory)
        d.mkdir(parents=True, exist_ok=True)
        meta = {
            "schema": SCHEMA,
            "installation": self.installation,
            "grid": self.grid.to_dict(),
            "classes": CELL_CLASS,
            "volumes_m3": self.volumes_m3(),
            "regions": [r.__dict__ for r in self.regions],
            "survey_regions": [r.__dict__ for r in self.survey_bounds],
            "method": self.method,
            "recovery_reason": self.recovery_reason,
        }
        (d / "envelope.json").write_text(json.dumps(meta, indent=1) + "\n")
        np.savez_compressed(
            d / "envelope.npz",
            cls=self.cls,
            survey_cls=self.survey,
            clearance_cls=self.clearance,
            support=self.support,
            contradiction=self.contradiction,
            views=self.views,
        )

    @staticmethod
    def load(directory: str | Path) -> Envelope:
        d = Path(directory)
        meta = json.loads((d / "envelope.json").read_text())
        if meta.get("schema") not in (SCHEMA, "hsc.envelope/1"):
            raise ValueError(f"expected schema {SCHEMA}, got {meta.get('schema')!r}")
        with np.load(d / "envelope.npz") as z:
            arrays = {k: z[k] for k in ("cls", "support", "contradiction", "views")}
            if meta["schema"] == SCHEMA:
                arrays.update(survey_cls=z["survey_cls"], clearance_cls=z["clearance_cls"])

        def regions(key: str) -> tuple[Region, ...]:
            return tuple(
                Region(
                    r["id"],
                    r["cells"],
                    r["volume_m3"],
                    tuple(r["bbox_min_m"]),
                    tuple(r["bbox_max_m"]),
                    tuple(r["centroid_m"]),
                    r["mean_support"],
                )  # fmt: skip
                for r in meta[key]
            )

        return Envelope(
            GridSpec.from_dict(meta["grid"]),
            arrays["cls"],
            arrays["support"],
            arrays["contradiction"],
            arrays["views"],
            regions("regions"),
            meta["installation"],
            meta["method"],
            meta["recovery_reason"],
            arrays.get("survey_cls"),
            regions("survey_regions") if meta["schema"] == SCHEMA else None,
            arrays.get("clearance_cls"),
        )
