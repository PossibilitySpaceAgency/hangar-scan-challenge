"""Search-volume sampler: a regular grid over a gable-roofed hall, roof cavity included.

Every grid node gets exactly one status. The in-volume nodes are the search volume; the
rest are kept with the reason they were excluded (design spec check S2).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from hangar.kernel.raycast import MeshScene

IN_VOLUME = 0
ABOVE_ROOF = 1
"""At or above the roof plane minus roof_clearance_m."""
STRUCTURE = 2
"""Inside a closed mesh, or within structure_margin_m of any triangle."""
NODE_STATUS = {IN_VOLUME: "in_volume", ABOVE_ROOF: "above_roof", STRUCTURE: "structure"}


@dataclass(frozen=True)
class GableHall:
    """Interior of a hall centred on the origin. Ridge along x; roof falls to y = +-half_y."""

    half_x_m: float
    half_y_m: float
    eave_z_m: float
    rise_m: float
    floor_z_m: float = 0.0

    def roof_z(self, y: NDArray[np.float64]) -> NDArray[np.float64]:
        return self.eave_z_m + self.rise_m * (1 - np.abs(y) / self.half_y_m)

    @property
    def ridge_z_m(self) -> float:
        return self.eave_z_m + self.rise_m


@dataclass(frozen=True)
class VolumeGrid:
    pitch_m: float
    axes: tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]
    """Node centre coordinates along x, y, z."""
    points: NDArray[np.float64]
    """(nx*ny*nz, 3) node centres, x-major then y then z (numpy 'ij' order)."""
    status: NDArray[np.int8]
    distance_m: NDArray[np.float64]
    """Distance to the nearest structure triangle; inf without a scene."""

    @property
    def shape(self) -> tuple[int, int, int]:
        return (len(self.axes[0]), len(self.axes[1]), len(self.axes[2]))

    @property
    def in_volume(self) -> NDArray[np.bool_]:
        return self.status == IN_VOLUME

    def counts(self) -> dict[str, int]:
        return {name: int((self.status == k).sum()) for k, name in NODE_STATUS.items()}


def sample_volume(
    hall: GableHall,
    pitch_m: float,
    *,
    roof_clearance_m: float = 0.0,
    structure: MeshScene | None = None,
    structure_margin_m: float = 0.0,
) -> VolumeGrid:
    """Cell centres at pitch/2 from the walls and floor, up to the ridge."""
    xs = np.arange(-hall.half_x_m + pitch_m / 2, hall.half_x_m, pitch_m)
    ys = np.arange(-hall.half_y_m + pitch_m / 2, hall.half_y_m, pitch_m)
    zs = np.arange(hall.floor_z_m + pitch_m / 2, hall.ridge_z_m, pitch_m)
    pts = np.stack(np.meshgrid(xs, ys, zs, indexing="ij"), -1).reshape(-1, 3)
    status = np.full(len(pts), IN_VOLUME, np.int8)
    status[pts[:, 2] >= hall.roof_z(pts[:, 1]) - roof_clearance_m] = ABOVE_ROOF
    dist = np.full(len(pts), np.inf)
    if structure is not None and not structure.empty:
        check = np.flatnonzero(status == IN_VOLUME)
        dist[check] = structure.distance(pts[check])
        hit = (dist[check] < structure_margin_m) | structure.inside(pts[check])
        status[check[hit]] = STRUCTURE
    return VolumeGrid(pitch_m, (xs, ys, zs), pts, status, dist)


def hall_mesh(hall: GableHall) -> tuple[NDArray[np.float64], NDArray[np.int64]]:
    """Closed, empty roofed box with the hall's inner surfaces: an analytic test fixture."""
    x, y, e, f = hall.half_x_m, hall.half_y_m, hall.eave_z_m, hall.floor_z_m
    r = hall.ridge_z_m
    v = np.array(
        [
            [-x, -y, f], [x, -y, f], [x, y, f], [-x, y, f],  # 0-3 floor
            [-x, -y, e], [x, -y, e], [x, y, e], [-x, y, e],  # 4-7 eaves
            [-x, 0, r], [x, 0, r],  # 8-9 ridge
        ]
    )  # fmt: skip
    t = np.array(
        [
            [0, 2, 1], [0, 3, 2],  # floor
            [0, 1, 5], [0, 5, 4], [3, 7, 6], [3, 6, 2],  # long walls y = -+half_y
            [0, 4, 8], [0, 8, 3], [3, 8, 7],  # gable end x = -half_x
            [1, 2, 9], [1, 9, 5], [2, 6, 9],  # gable end x = +half_x
            [4, 5, 9], [4, 9, 8], [7, 8, 9], [7, 9, 6],  # roof planes
        ]
    )  # fmt: skip
    return v, t
