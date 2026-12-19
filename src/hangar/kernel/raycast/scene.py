"""Truth-agnostic mesh raycaster on Open3D's Embree-backed RaycastingScene.

The caller passes every mesh. This module never opens a scene or object file by itself
except through load_stl, whose path the caller chooses.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import open3d as o3d
from numpy.typing import ArrayLike, NDArray

MISS = -1
"""Geometry and primitive ID reported for a ray that hits nothing."""

_INVALID = o3d.t.geometry.RaycastingScene.INVALID_ID


def _t(a: np.ndarray) -> o3d.core.Tensor:
    return o3d.core.Tensor.from_numpy(np.ascontiguousarray(a))


@dataclass(frozen=True)
class Hits:
    """First hit per ray. t is in units of the ray direction's length; inf on a miss."""

    t: NDArray[np.float64]
    geometry_id: NDArray[np.int64]
    primitive_id: NDArray[np.int64]
    normal: NDArray[np.float64]


class MeshScene:
    """A set of triangle meshes, each with an integer ID and a name."""

    def __init__(self) -> None:
        self._scene = o3d.t.geometry.RaycastingScene()
        self.names: dict[int, str] = {}
        self.triangle_counts: dict[int, int] = {}

    def add_mesh(self, vertices: ArrayLike, triangles: ArrayLike, name: str) -> int:
        v = np.ascontiguousarray(vertices, dtype=np.float32)
        f = np.ascontiguousarray(triangles, dtype=np.uint32)
        if v.ndim != 2 or v.shape[1] != 3 or f.ndim != 2 or f.shape[1] != 3 or len(f) == 0:
            raise ValueError(f"mesh {name!r}: need (V,3) vertices and non-empty (F,3) triangles")
        gid = int(self._scene.add_triangles(_t(v), _t(f)))
        self.names[gid] = name
        self.triangle_counts[gid] = len(f)
        return gid

    @property
    def empty(self) -> bool:
        return not self.names

    def cast(self, origins: ArrayLike, directions: ArrayLike) -> Hits:
        o = np.asarray(origins, dtype=np.float64).reshape(-1, 3)
        d = np.asarray(directions, dtype=np.float64).reshape(-1, 3)
        n = len(o)
        if self.empty or n == 0:
            return Hits(
                np.full(n, np.inf),
                np.full(n, MISS, np.int64),
                np.full(n, MISS, np.int64),
                np.zeros((n, 3)),
            )
        rays = _t(np.concatenate([o, d], axis=1).astype(np.float32))
        out = self._scene.cast_rays(rays)
        t = np.asarray(out["t_hit"].numpy(), dtype=np.float64)
        gid = np.asarray(out["geometry_ids"].numpy()).astype(np.int64)
        pid = np.asarray(out["primitive_ids"].numpy()).astype(np.int64)
        miss = ~np.isfinite(t) | (gid == _INVALID)
        gid[miss] = MISS
        pid[miss] = MISS
        t[miss] = np.inf
        normal = np.asarray(out["primitive_normals"].numpy(), dtype=np.float64)
        return Hits(t, gid, pid, normal)

    def distance(self, points: ArrayLike) -> NDArray[np.float64]:
        """Unsigned distance to the nearest triangle; inf for an empty scene."""
        p = np.asarray(points, dtype=np.float32).reshape(-1, 3)
        if self.empty:
            return np.full(len(p), np.inf)
        d = self._scene.compute_distance(_t(p))
        return np.asarray(d.numpy(), dtype=np.float64)

    def closest(self, points: ArrayLike) -> tuple[NDArray[np.float64], NDArray[np.int64]]:
        """Closest surface points and their (geometry-local) primitive IDs."""
        p = np.asarray(points, dtype=np.float32).reshape(-1, 3)
        if self.empty:
            return np.full((len(p), 3), np.nan), np.full(len(p), MISS, np.int64)
        out = self._scene.compute_closest_points(_t(p))
        pts = np.asarray(out["points"].numpy(), dtype=np.float64)
        pid = np.asarray(out["primitive_ids"].numpy()).astype(np.int64)
        return pts, pid

    def inside(self, points: ArrayLike) -> NDArray[np.bool_]:
        """Inside any closed mesh, by ray parity. Only meaningful for watertight meshes."""
        p = np.asarray(points, dtype=np.float32).reshape(-1, 3)
        if self.empty:
            return np.zeros(len(p), bool)
        occ = self._scene.compute_occupancy(_t(p))
        return np.asarray(occ.numpy()) > 0.5


def load_stl(path: str | Path) -> tuple[NDArray[np.float64], NDArray[np.int64]]:
    """Read a triangle mesh and merge duplicate vertices. Returns (vertices, triangles)."""
    mesh = o3d.io.read_triangle_mesh(Path(path))
    if len(mesh.triangles) == 0:
        raise ValueError(f"no triangles read from {path}")
    mesh.remove_duplicated_vertices()
    return np.asarray(mesh.vertices, dtype=np.float64), np.asarray(mesh.triangles, np.int64)


def box_mesh(lo: ArrayLike, hi: ArrayLike) -> tuple[NDArray[np.float64], NDArray[np.int64]]:
    """Closed axis-aligned box, outward-wound. A small fixture for tests and studies."""
    a = np.asarray(lo, dtype=np.float64)
    b = np.asarray(hi, dtype=np.float64)
    v = np.array(
        [[(a, b)[i][0], (a, b)[j][1], (a, b)[k][2]] for k in (0, 1) for j in (0, 1) for i in (0, 1)]
    )
    f = np.array(
        [
            [0, 2, 1], [1, 2, 3],  # z lo
            [4, 5, 6], [5, 7, 6],  # z hi
            [0, 1, 4], [1, 5, 4],  # y lo
            [2, 6, 3], [3, 6, 7],  # y hi
            [0, 4, 2], [2, 4, 6],  # x lo
            [1, 3, 5], [3, 7, 5],  # x hi
        ],
        dtype=np.int64,
    )  # fmt: skip
    return v, f
