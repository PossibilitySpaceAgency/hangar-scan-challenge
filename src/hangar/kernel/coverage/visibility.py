"""Point visibility and per-point coverage statistics for a set of cameras.

A camera sees a world point when all of these hold:

1. the point is in front of the camera, at depth > near_m;
2. it projects inside the image, at least border_px from every edge;
3. the segment from the camera centre to the point hits no triangle before
   range - eps, where eps = max(EPS_ABS_M, EPS_REL * range).

The ray starts TNEAR_M along the segment, so a camera mounted flush to a surface does not
hit its own mount. Every (camera, point) pair gets exactly one status, and every point gets
exactly one class with a reason. Nothing is dropped.
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray

from hangar.kernel.camera import Camera
from hangar.kernel.raycast import MISS, MeshScene

EPS_ABS_M = 2e-3
"""Absolute occlusion tolerance. Open3D casts in float32, so 1e-6 would be noise."""
EPS_REL = 1e-4
"""Relative occlusion tolerance: 10 mm at 100 m."""
TNEAR_M = 1e-2
"""Ray start offset from the camera centre."""
NEAR_M = 0.05
"""Default minimum depth along the optical axis."""

# Per (camera, point) status.
SEEN = 0
BEHIND = 1
"""Depth <= near_m: behind the camera or too close."""
OUTSIDE_IMAGE = 2
BLOCKED = 3
PAIR_STATUS = {SEEN: "seen", BEHIND: "behind", OUTSIDE_IMAGE: "outside_image", BLOCKED: "blocked"}

# Per point class.
POINT_SEEN = 0
POINT_BLOCKED = 1
"""No camera sees it, and at least one camera has it in frame but blocked."""
POINT_OUT_OF_VIEW = 2
"""No camera has it in frame."""
POINT_CLASS = {POINT_SEEN: "seen", POINT_BLOCKED: "blocked", POINT_OUT_OF_VIEW: "out_of_view"}


@dataclass(frozen=True)
class CameraObservation:
    """One camera against N points."""

    status: NDArray[np.int8]
    range_m: NDArray[np.float64]
    gsd_m: NDArray[np.float64]
    """range * pixel_pitch / focal; NaN unless seen."""
    blocker_geometry: NDArray[np.int64]
    """Mesh ID of the first hit when blocked, else MISS."""
    blocker_primitive: NDArray[np.int64]
    """Triangle index within that mesh when blocked, else MISS."""
    blocker_t_m: NDArray[np.float64]
    """Distance from the camera to the blocking hit; inf unless blocked."""


@dataclass(frozen=True)
class Coverage:
    camera_names: list[str]
    status: NDArray[np.int8]
    """(C, N) pair status."""
    blocker_geometry: NDArray[np.int64]
    blocker_primitive: NDArray[np.int64]
    gsd_m: NDArray[np.float64]
    """(C, N) per-camera GSD, NaN unless seen."""
    views: NDArray[np.int64]
    """(N,) cameras that see the point."""
    in_frame: NDArray[np.int64]
    """(N,) cameras that have the point in frame, seen or blocked."""
    min_gsd_m: NDArray[np.float64]
    """(N,) best GSD over the seeing cameras; NaN when unseen."""
    max_separation_deg: NDArray[np.float64]
    """(N,) largest angle between two seeing cameras' viewing directions; 0 below 2 views."""
    point_class: NDArray[np.int8]


def observe(
    camera: Camera,
    scene: MeshScene,
    points: ArrayLike,
    *,
    border_px: float = 0.0,
    near_m: float = NEAR_M,
    eps_abs_m: float = EPS_ABS_M,
    eps_rel: float = EPS_REL,
    tnear_m: float = TNEAR_M,
) -> CameraObservation:
    p = np.atleast_2d(np.asarray(points, dtype=np.float64))
    n = len(p)
    proj = camera.world_to_pixel(p)
    status = np.full(n, OUTSIDE_IMAGE, np.int8)
    front = proj.depth_m > near_m
    status[~front] = BEHIND
    framed = front & camera.in_image(proj.uv, border_px)

    gid = np.full(n, MISS, np.int64)
    pid = np.full(n, MISS, np.int64)
    t_block = np.full(n, np.inf)
    idx = np.flatnonzero(framed)
    if len(idx):
        rng = proj.range_m[idx]
        unit = (p[idx] - camera.pose.position) / rng[:, None]
        start = np.minimum(tnear_m, 0.5 * rng)
        origins = camera.pose.position + unit * start[:, None]
        hits = scene.cast(origins, unit)  # unit directions: t is metres from origin
        hit_dist = hits.t + start
        eps = np.maximum(eps_abs_m, eps_rel * rng)
        blocked = hit_dist < rng - eps
        status[idx] = np.where(blocked, BLOCKED, SEEN)
        b = idx[blocked]
        gid[b] = hits.geometry_id[blocked]
        pid[b] = hits.primitive_id[blocked]
        t_block[b] = hit_dist[blocked]

    gsd = np.where(status == SEEN, proj.range_m * camera.intrinsics.ifov_rad, np.nan)
    return CameraObservation(status, proj.range_m, gsd, gid, pid, t_block)


def coverage(
    cameras: Sequence[Camera],
    scene: MeshScene,
    points: ArrayLike,
    **kwargs: float,
) -> Coverage:
    """Observe every point from every camera and aggregate per point."""
    p = np.atleast_2d(np.asarray(points, dtype=np.float64))
    n, c = len(p), len(cameras)
    status = np.empty((c, n), np.int8)
    gid = np.empty((c, n), np.int64)
    pid = np.empty((c, n), np.int64)
    gsd = np.empty((c, n))
    dirs = np.full((c, n, 3), np.nan)
    for k, cam in enumerate(cameras):
        ob = observe(cam, scene, p, **kwargs)
        status[k], gid[k], pid[k], gsd[k] = (
            ob.status,
            ob.blocker_geometry,
            ob.blocker_primitive,
            ob.gsd_m,
        )
        seen = ob.status == SEEN
        dirs[k, seen] = (p[seen] - cam.pose.position) / ob.range_m[seen, None]

    seen_all = status == SEEN
    views = seen_all.sum(0).astype(np.int64)
    in_frame = (seen_all | (status == BLOCKED)).sum(0).astype(np.int64)
    min_gsd = np.full(n, np.nan)
    if c:
        with np.errstate(all="ignore"):
            min_gsd = np.where(views > 0, np.nanmin(np.where(seen_all, gsd, np.inf), 0), np.nan)

    sep = np.zeros(n)
    for a, b in itertools.combinations(range(c), 2):
        both = seen_all[a] & seen_all[b]
        if both.any():
            cos = np.clip(np.einsum("ij,ij->i", dirs[a, both], dirs[b, both]), -1.0, 1.0)
            sep[both] = np.maximum(sep[both], np.degrees(np.arccos(cos)))

    cls = np.full(n, POINT_OUT_OF_VIEW, np.int8)
    cls[(in_frame > 0)] = POINT_BLOCKED
    cls[views > 0] = POINT_SEEN
    return Coverage(
        [cam.name for cam in cameras], status, gid, pid, gsd, views, in_frame, min_gsd, sep, cls
    )
