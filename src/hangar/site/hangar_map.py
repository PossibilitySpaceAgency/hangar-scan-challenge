"""The hangar map: load it, label its triangles by named part, and move the crane.

Map only (firewall): this module opens the site map and nothing else. The object never
passes through here. Frame: metres, right-handed, Z up, floor z = 0, hall centred on the
origin with the ridge along x (design spec check S1).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from hangar.kernel.coverage import GableHall
from hangar.kernel.raycast import MeshScene, load_stl

ROOT = Path(__file__).resolve().parents[3]
MAP_ENV = "HSC_HANGAR_MAP"
"""Legacy map setting, accepted only when it resolves to the published map."""
DEFAULT_MAP = ROOT / ".local/site/assets/Hangar_model.stl"

HALL = GableHall(half_x_m=40.0, half_y_m=36.0, eave_z_m=24.0, rise_m=7.0)
"""Interior: 80 x 72 m, eaves 24 m, ridge 31 m (S1). Source: challenge map and digest."""

PARTS = (
    "floor",
    "walls",
    "wall_fixtures",
    "roof",
    "deck_6m",
    "guardrail_6m",
    "deck_12m",
    "guardrail_12m",
    "stairs",
    "runway_beams",
    "crane_bridge",
    "crane_hook_trolley",
    "other",
)
PART_ID = {name: i for i, name in enumerate(PARTS)}
CRANE_PARTS = ("crane_bridge", "crane_hook_trolley")

# --- crane geometry, read from the map (see detect_crane_x) -----------------------------
CRANE_Z_RANGE_M = (19.4, 23.5)
"""Height band that holds the bridge, end trucks and hook trolley in the map (19.5-23.39)."""
CRANE_HALF_SPAN_Y_M = 35.35
"""The bridge runs y = -35.3 .. +35.3, onto the runway rails."""
CRANE_INTERIOR_DW_M = 2.0
"""Triangles this far from both walls inside the crane band can only be crane."""
RAIL_TOP_Z_M = (21.48, 21.51)
"""Horizontal faces at the rail top under the end trucks stay with the rail, not the crane."""
RAIL_MIN_ABS_Y_M = 34.69
CRANE_X_LIMIT_M = 38.0
"""Largest |x| for the crane centre: half-width 1.4 m plus margin from the 40 m end walls."""
TROLLEY_Y_M = 6.0
"""Hook trolley centre along the bridge, as parked in the map (assumed fixed)."""


@dataclass(frozen=True)
class HangarMap:
    """Map mesh with one part label per triangle and the crane's current x."""

    vertices: NDArray[np.float64]
    triangles: NDArray[np.int64]
    labels: NDArray[np.int64]
    """Index into PARTS per triangle."""
    crane: NDArray[np.bool_]
    """Triangles that move with the crane bridge."""
    crane_x_m: float
    source: str

    def part_triangle_counts(self) -> dict[str, int]:
        return {p: int((self.labels == i).sum()) for i, p in enumerate(PARTS)}

    def part_names(self, primitive_ids: NDArray[np.int64]) -> list[str | None]:
        return [PARTS[self.labels[p]] if p >= 0 else None for p in primitive_ids]

    def scene(self, name: str = "hangar") -> MeshScene:
        """One mesh, so kernel primitive IDs index self.labels directly."""
        s = MeshScene()
        s.add_mesh(self.vertices, self.triangles, name)
        return s

    def with_crane_at(self, x_m: float) -> HangarMap:
        """The same map with the bridge and hook trolley translated along x to x_m."""
        if abs(x_m) > CRANE_X_LIMIT_M:
            raise ValueError(f"crane x {x_m} m is outside +-{CRANE_X_LIMIT_M} m")
        dx = x_m - self.crane_x_m
        if dx == 0:
            return self
        # Give the crane its own vertex copies: the map shares vertices with the rails.
        crane_idx = np.flatnonzero(self.crane)
        used = np.unique(self.triangles[crane_idx])
        new_v = self.vertices[used] + np.array([dx, 0.0, 0.0])
        remap = np.full(len(self.vertices), -1, np.int64)
        remap[used] = len(self.vertices) + np.arange(len(used))
        tri = self.triangles.copy()
        tri[crane_idx] = remap[self.triangles[crane_idx]]
        return HangarMap(
            np.concatenate([self.vertices, new_v]),
            tri,
            self.labels,
            self.crane,
            float(x_m),
            self.source,
        )


def map_path() -> Path:
    if Path(os.environ.get(MAP_ENV, DEFAULT_MAP)).resolve() != DEFAULT_MAP.resolve():
        raise ValueError("HSC_HANGAR_MAP must point to the published hangar map")
    return DEFAULT_MAP


def map_available() -> bool:
    return map_path().is_file()


def _wall_distance(c: NDArray[np.float64]) -> NDArray[np.float64]:
    return np.minimum(HALL.half_x_m - np.abs(c[:, 0]), HALL.half_y_m - np.abs(c[:, 1]))


def crane_mask(v: NDArray[np.float64], t: NDArray[np.int64], crane_x_m: float) -> NDArray[np.bool_]:
    """Triangles of the bridge, end trucks and trolley around crane_x_m (box test on vertices)."""
    tv = v[t]
    half_w = _crane_half_width(v, t)
    lo = np.array([crane_x_m - half_w - 0.01, -CRANE_HALF_SPAN_Y_M, CRANE_Z_RANGE_M[0]])
    hi = np.array([crane_x_m + half_w + 0.01, CRANE_HALF_SPAN_Y_M, CRANE_Z_RANGE_M[1]])
    inside = ((tv >= lo) & (tv <= hi)).all(2).all(1)
    z = tv[:, :, 2]
    rail_top = (
        (z.min(1) >= RAIL_TOP_Z_M[0])
        & (z.max(1) <= RAIL_TOP_Z_M[1])
        & (np.abs(tv[:, :, 1]).min(1) >= RAIL_MIN_ABS_Y_M)
        & (np.ptp(tv[:, :, 1], axis=1) < 1.0)  # a girder face spans the hall; a rail patch does not
    )
    return inside & ~rail_top


def _interior_crane(v: NDArray[np.float64], t: NDArray[np.int64]) -> NDArray[np.bool_]:
    c = v[t].mean(1)
    return (
        (c[:, 2] > CRANE_Z_RANGE_M[0])
        & (c[:, 2] < CRANE_Z_RANGE_M[1])
        & (_wall_distance(c) > CRANE_INTERIOR_DW_M)
    )


def _crane_half_width(v: NDArray[np.float64], t: NDArray[np.int64]) -> float:
    xs = v[t[_interior_crane(v, t)]][:, :, 0]
    if xs.size == 0:
        raise ValueError("no crane triangles found in the crane height band")
    return float(xs.max() - xs.min()) / 2


def detect_crane_x(v: NDArray[np.float64], t: NDArray[np.int64]) -> float:
    """Crane centre x as parked in the map.

    Every triangle in the crane height band (19.4-23.5 m) more than 2 m from both walls
    belongs to the bridge or trolley (the runway beams and rails hug the long walls). The
    centre is the midpoint of their x extent. In the supplied map this is -12.0 m
    (extent -13.4 .. -10.6 m).
    """
    xs = v[t[_interior_crane(v, t)]][:, :, 0]
    if xs.size == 0:
        raise ValueError("no crane triangles found in the crane height band")
    return round(float(xs.max() + xs.min()) / 2, 3)


def label_triangles(
    v: NDArray[np.float64], t: NDArray[np.int64], crane: NDArray[np.bool_]
) -> NDArray[np.int64]:
    """Part label per triangle from centroid position rules; crane triangles are given.

    Ported from tools/kernel_coverage.py. The rules are hand-fitted to the supplied map,
    so a new map needs them re-checked (each part's triangle count is reported).
    """
    c = v[t].mean(1)
    x, y, z = c[:, 0], c[:, 1], c[:, 2]
    dw = _wall_distance(c)
    lab = np.full(len(c), PART_ID["other"])

    def put(mask: NDArray[np.bool_], name: str) -> None:
        free = lab == PART_ID["other"]
        lab[mask & free] = PART_ID[name]

    put(dw < -0.01, "walls")  # the outer skin of the solid
    trolley = crane & (np.abs(y - TROLLEY_Y_M) < 2.5) & (z > 19.3) & (dw > 1.2)
    put(trolley, "crane_hook_trolley")
    put(crane, "crane_bridge")
    put((z > 16.5) & (z < 21.2) & (dw < 1.3), "runway_beams")
    put((z >= 21.2) & (z < 21.6) & (dw > 0.02) & (dw < 1.3), "runway_beams")  # rail tops, 21.5
    put(z <= 0.02, "floor")
    put(z >= HALL.roof_z(y) - 0.05, "roof")
    stair_zone = (x > 25) & (y > 24) & (z < 13.3)
    deck_band = ((z > 5.7) & (z < 7.25)) | ((z > 11.7) & (z < 13.25))
    put(stair_zone & ((dw > 1.6) | ~deck_band), "stairs")
    near = dw < 1.95
    put(near & (z > 5.7) & (z <= 6.03), "deck_6m")
    put(near & (z > 6.03) & (z < 7.25), "guardrail_6m")
    put(near & (z > 11.7) & (z <= 12.03), "deck_12m")
    put(near & (z > 12.03) & (z < 13.25), "guardrail_12m")
    put(dw < 0.02, "walls")
    put(dw < 0.7, "wall_fixtures")
    return lab


def from_mesh(v: NDArray[np.float64], t: NDArray[np.int64], source: str) -> HangarMap:
    x0 = detect_crane_x(v, t)
    crane = crane_mask(v, t, x0)
    return HangarMap(v, t, label_triangles(v, t, crane), crane, x0, source)


@lru_cache(maxsize=2)
def _load(path: str) -> HangarMap:
    v, t = load_stl(path)
    return from_mesh(v, t, path)


def load_map(path: str | Path | None = None, crane_x_m: float | None = None) -> HangarMap:
    """Load and label the map; optionally move the crane to crane_x_m (None = as parked)."""
    m = _load(str(Path(path) if path is not None else map_path()))
    return m if crane_x_m is None else m.with_crane_at(crane_x_m)
