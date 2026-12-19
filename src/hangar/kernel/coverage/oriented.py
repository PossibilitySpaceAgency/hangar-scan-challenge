"""Oriented visibility: which cameras see a surface element, not just a point.

A volume cell seen by three cameras from the same side is one view of a real surface facing
away. An element with unit normal n at point p counts camera k only when camera k sees p and
the angle between n and the direction from p to the camera is at most MAX_INCIDENCE_DEG.
Upward normals can then only be credited to cameras above the point, which is what a top
surface of an object needs.

Two uses, both truth-agnostic (the caller decides which mesh is the occluder):
- probes: every search cell tested against a fixed set of normals (no surface at the cell);
- surfaces: sampled points on a mesh, each with its own normal (map or, in Score, object).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray

from hangar.kernel.camera import Camera
from hangar.kernel.coverage.visibility import BLOCKED, SEEN, observe
from hangar.kernel.raycast import MeshScene

MAX_INCIDENCE_DEG = 75.0
"""Grazing limit. Beyond this a matte surface still images, but stretched past 4x."""
SURFACE_OFFSET_M = 0.02
"""Surface samples are lifted this far along their normal so they don't hit their own face."""
MAX_CAMERAS = 32
"""Bitmasks are uint32: one bit per camera, in installation order."""


def probe_normals() -> tuple[NDArray[np.float64], tuple[str, ...]]:
    """Fourteen probe normals: six axes and eight 45-degree diagonals, with short names."""
    axes = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]
    names = ["+x", "-x", "+y", "-y", "up", "down"]
    for sx in (1, -1):
        for sy in (1, -1):
            for sz in (1, -1):
                axes.append((sx, sy, sz))
                names.append(
                    f"{'+' if sx > 0 else '-'}x{'+' if sy > 0 else '-'}y{'up' if sz > 0 else 'dn'}"
                )
    n = np.asarray(axes, np.float64)
    return n / np.linalg.norm(n, axis=1, keepdims=True), tuple(names)


def normal_class(normals: ArrayLike) -> NDArray[np.int8]:
    """0 facing up (n_z >= 0.5), 1 side, 2 facing down (n_z <= -0.5)."""
    nz = np.asarray(normals, np.float64)[..., 2]
    return np.where(nz >= 0.5, 0, np.where(nz <= -0.5, 2, 1)).astype(np.int8)


NORMAL_CLASS = {0: "up", 1: "side", 2: "down"}


@dataclass(frozen=True)
class OrientedSeen:
    """Per (camera, point): seen, and the unit direction from the point to the camera."""

    seen: NDArray[np.bool_]
    """(C, N) the camera sees the point (any orientation)."""
    to_camera: NDArray[np.float32]
    """(C, N, 3) unit vector from point to camera; NaN where not seen."""


def seen_with_directions(
    cameras: Sequence[Camera], scene: MeshScene, points: ArrayLike, **kwargs: float
) -> OrientedSeen:
    """Raycast once per camera; directions are exact for every seen pair."""
    p = np.atleast_2d(np.asarray(points, np.float64))
    seen = np.zeros((len(cameras), len(p)), bool)
    to_cam = np.full((len(cameras), len(p), 3), np.nan, np.float32)
    for k, cam in enumerate(cameras):
        ob = observe(cam, scene, p, **kwargs)
        s = ob.status == SEEN
        seen[k] = s
        d = cam.pose.position - p[s]
        to_cam[k, s] = d / np.linalg.norm(d, axis=1, keepdims=True)
    return OrientedSeen(seen, to_cam)


def facing(
    to_camera: NDArray[np.float32], normals: ArrayLike, max_incidence_deg: float
) -> NDArray[np.bool_]:
    """(C, N) or (C, D, N): pairs whose incidence on the normal(s) is within the limit.

    normals is (N, 3) for one normal per point, or (D, 3) for the same D probe normals at
    every point (result (C, D, N)). NaN directions (not seen) compare False.
    """
    n = np.asarray(normals, np.float64)
    cos_max = np.cos(np.radians(max_incidence_deg))
    if n.shape[0] == to_camera.shape[1] and n.ndim == 2 and to_camera.ndim == 3:
        with np.errstate(invalid="ignore"):
            return np.einsum("cnk,nk->cn", to_camera, n) >= cos_max
    with np.errstate(invalid="ignore"):
        return np.einsum("cnk,dk->cdn", to_camera, n) >= cos_max


def bitmask(mask: NDArray[np.bool_]) -> NDArray[np.uint32]:
    """Collapse a leading camera axis into a uint32 bitmask (bit k = camera k)."""
    if mask.shape[0] > MAX_CAMERAS:
        raise ValueError(f"at most {MAX_CAMERAS} cameras per bitmask")
    w = (np.uint32(1) << np.arange(mask.shape[0], dtype=np.uint32)).reshape(
        (-1,) + (1,) * (mask.ndim - 1)
    )
    return (mask.astype(np.uint32) * w).sum(0, dtype=np.uint32)


def popcount(mask: NDArray[np.uint32]) -> NDArray[np.uint8]:
    """Number of set bits per element."""
    m = mask.astype(np.uint32)
    out = np.zeros(m.shape, np.uint8)
    for k in range(MAX_CAMERAS):
        out += ((m >> np.uint32(k)) & np.uint32(1)).astype(np.uint8)
    return out


@dataclass(frozen=True)
class SurfaceViews:
    """Oriented visibility of sampled surface points."""

    mask: NDArray[np.uint32]
    """(N,) bit k set when camera k sees the point within the incidence limit."""
    views: NDArray[np.uint8]
    """(N,) popcount of mask."""
    incidence_deg: NDArray[np.float32]
    """(C, N) angle between normal and direction to camera; NaN unless seen at all."""
    blocked_any: NDArray[np.bool_]
    """(N,) some camera faces the point and has it in frame, but something is in the way."""


def surface_views(
    cameras: Sequence[Camera],
    scene: MeshScene,
    points: ArrayLike,
    normals: ArrayLike,
    *,
    two_sided: bool = False,
) -> SurfaceViews:
    """Which cameras see each surface sample from its front side, within MAX_INCIDENCE_DEG.

    two_sided treats each sample as a thin sheet: a camera on either side counts, and the
    sample is lifted toward that camera. Use it for meshes whose winding is unreliable (the
    hangar map); both faces of a thin deck then share one mask.
    """
    p = np.atleast_2d(np.asarray(points, np.float64))
    n = np.atleast_2d(np.asarray(normals, np.float64))
    n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    seen = np.zeros((len(cameras), len(p)), bool)
    inc = np.full((len(cameras), len(p)), np.nan, np.float32)
    blocked = np.zeros(len(p), bool)
    cos_max = np.cos(np.radians(MAX_INCIDENCE_DEG))
    for k, cam in enumerate(cameras):
        d = cam.pose.position - p
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        c = np.einsum("ij,ij->i", d, n)
        side = np.where(c < 0, -1.0, 1.0) if two_sided else np.ones(len(p))
        c = c * side
        ob = observe(cam, scene, p + SURFACE_OFFSET_M * side[:, None] * n)
        front = c >= cos_max
        s = ob.status == SEEN
        inc[k, s] = np.degrees(np.arccos(np.clip(c[s], -1, 1)))
        seen[k] = s & front
        blocked |= (ob.status == BLOCKED) & front
    mask = bitmask(seen)
    return SurfaceViews(mask, popcount(mask), inc, blocked & (mask == 0))


def sample_surface(
    vertices: ArrayLike, triangles: ArrayLike, spacing_m: float, seed: int = 0
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.int64], NDArray[np.float64]]:
    """Area-uniform points (about one per spacing_m squared): points, face normals, triangle
    index and the area each sample stands for (m2; sums to the mesh area).

    Every triangle gets at least one sample at its centroid, so small parts are never dropped.
    """
    v = np.asarray(vertices, np.float64)
    t = np.asarray(triangles, np.int64)
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    cr = np.cross(b - a, c - a)
    area = 0.5 * np.linalg.norm(cr, axis=1)
    nrm = cr / np.maximum(2 * area, 1e-12)[:, None]
    rng = np.random.default_rng(seed)
    extra = rng.poisson(np.maximum(area / spacing_m**2 - 1, 0))
    tri = np.concatenate([np.arange(len(t)), np.repeat(np.arange(len(t)), extra)])
    u, w = rng.random(len(tri)), rng.random(len(tri))
    flip = u + w > 1
    u[flip], w[flip] = 1 - u[flip], 1 - w[flip]
    u[: len(t)], w[: len(t)] = 1 / 3, 1 / 3
    pts = a[tri] + u[:, None] * (b[tri] - a[tri]) + w[:, None] * (c[tri] - a[tri])
    per_tri = np.bincount(tri, minlength=len(t))
    return pts, nrm[tri], tri, area[tri] / per_tri[tri]
