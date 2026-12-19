"""Pinhole camera with optional Brown-Conrady distortion.

Frames and conventions (see README.md in this folder):

- World: metres, right-handed, Z up (design spec check S1).
- Camera: OpenCV style. +x right in the image, +y down in the image, +z forward along the
  optical axis.
- Pixels: continuous image coordinates (u, v). u runs along columns, v along rows. The
  image covers u in [0, width) and v in [0, height). Pixel (i, j) has its centre at
  (i + 0.5, j + 0.5).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import ArrayLike, NDArray

F64 = NDArray[np.float64]

UNDISTORT_ITERATIONS = 12
"""Newton iterations for inverse distortion; converges quadratically from the distorted point."""

DEGENERATE_UP_COS = 0.99
"""If forward and the up hint are this close to parallel, look_at uses the fallback up."""

FALLBACK_UP = (1.0, 0.0, 0.0)


@dataclass(frozen=True)
class Intrinsics:
    """Sensor plus lens. Lengths in metres, pixel counts as integers."""

    width_px: int
    height_px: int
    pixel_pitch_m: float
    focal_m: float
    cx_px: float | None = None
    """Principal point u. None means the image centre, width_px / 2."""
    cy_px: float | None = None
    k1: float = 0.0
    k2: float = 0.0
    k3: float = 0.0
    p1: float = 0.0
    p2: float = 0.0

    def __post_init__(self) -> None:
        if not self.has_distortion:
            return
        # Fail loudly if the distortion model folds over inside the image: then no ray maps to
        # the corner pixels and the inverse would return garbage.
        w, h = self.width_px, self.height_px
        u = np.array([0.0, w, 0.0, w, w / 2, 0.0])
        v = np.array([0.0, 0.0, h, h, 0.0, h / 2])
        xd, yd = (u - self.cx) / self.f_px, (v - self.cy) / self.f_px
        x, y = self.undistort(xd, yd)
        xr, yr = self.distort(x, y)
        if not (np.allclose(xr, xd, atol=1e-9) and np.allclose(yr, yd, atol=1e-9)):
            raise ValueError("distortion is not invertible over the image; check k1..k3, p1, p2")

    @property
    def f_px(self) -> float:
        return self.focal_m / self.pixel_pitch_m

    @property
    def cx(self) -> float:
        return self.width_px / 2 if self.cx_px is None else self.cx_px

    @property
    def cy(self) -> float:
        return self.height_px / 2 if self.cy_px is None else self.cy_px

    @property
    def ifov_rad(self) -> float:
        """On-axis angle subtended by one pixel."""
        return self.pixel_pitch_m / self.focal_m

    @property
    def fov_deg(self) -> tuple[float, float]:
        """Undistorted horizontal and vertical full field of view."""
        w = self.width_px * self.pixel_pitch_m
        h = self.height_px * self.pixel_pitch_m
        return (
            2 * math.degrees(math.atan(w / 2 / self.focal_m)),
            2 * math.degrees(math.atan(h / 2 / self.focal_m)),
        )

    @property
    def has_distortion(self) -> bool:
        return any((self.k1, self.k2, self.k3, self.p1, self.p2))

    def distort(self, x: F64, y: F64) -> tuple[F64, F64]:
        """Normalised ideal coordinates to normalised distorted coordinates."""
        if not self.has_distortion:
            return x, y
        r2 = x * x + y * y
        radial = 1 + self.k1 * r2 + self.k2 * r2**2 + self.k3 * r2**3
        xd = x * radial + 2 * self.p1 * x * y + self.p2 * (r2 + 2 * x * x)
        yd = y * radial + self.p1 * (r2 + 2 * y * y) + 2 * self.p2 * x * y
        return xd, yd

    def undistort(self, xd: F64, yd: F64) -> tuple[F64, F64]:
        """Inverse of distort by Newton iteration on the 2-D residual.

        Plain fixed-point iteration diverges near the corners of wide lenses (r > 1), which
        would silently misplace edge rays. Newton converges wherever distort is monotonic.
        """
        if not self.has_distortion:
            return xd, yd
        x, y = xd.copy(), yd.copy()
        k1, k2, k3, p1, p2 = self.k1, self.k2, self.k3, self.p1, self.p2
        for _ in range(UNDISTORT_ITERATIONS):
            r2 = x * x + y * y
            radial = 1 + k1 * r2 + k2 * r2**2 + k3 * r2**3
            d_radial = k1 + 2 * k2 * r2 + 3 * k3 * r2**2  # d radial / d r2
            fx = x * radial + 2 * p1 * x * y + p2 * (r2 + 2 * x * x) - xd
            fy = y * radial + p1 * (r2 + 2 * y * y) + 2 * p2 * x * y - yd
            a = radial + 2 * x * x * d_radial + 2 * p1 * y + 6 * p2 * x
            b = 2 * x * y * d_radial + 2 * p1 * x + 2 * p2 * y
            c = 2 * x * y * d_radial + 2 * p1 * x + 2 * p2 * y
            d = radial + 2 * y * y * d_radial + 6 * p1 * y + 2 * p2 * x
            det = a * d - b * c
            x = x - (d * fx - b * fy) / det
            y = y - (a * fy - c * fx) / det
        return x, y


@dataclass(frozen=True)
class Pose:
    """Camera centre and orientation in the world frame.

    rotation columns are the camera axes (x right, y down, z forward) expressed in world
    coordinates, so world = rotation @ camera and camera = rotation.T @ (world - position).
    """

    position: F64
    rotation: F64

    @staticmethod
    def look_at(position: ArrayLike, target: ArrayLike, up: ArrayLike = (0, 0, 1)) -> Pose:
        """Forward points at target; image-up follows the up hint.

        When forward is nearly parallel to up, the hint falls back to +X, so a camera that
        looks straight down has image-up along +X.
        """
        c = np.asarray(position, dtype=np.float64)
        fwd = np.asarray(target, dtype=np.float64) - c
        norm = np.linalg.norm(fwd)
        if norm == 0:
            raise ValueError("look_at target equals position")
        fwd = fwd / norm
        up_v = np.asarray(up, dtype=np.float64)
        up_v = up_v / np.linalg.norm(up_v)
        if abs(float(fwd @ up_v)) > DEGENERATE_UP_COS:
            up_v = np.asarray(FALLBACK_UP, dtype=np.float64)
        right = np.cross(fwd, up_v)
        right /= np.linalg.norm(right)
        down = np.cross(fwd, right)
        return Pose(c, np.stack([right, down, fwd], axis=1))

    @staticmethod
    def from_yaw_pitch_roll(
        position: ArrayLike, yaw_deg: float, pitch_deg: float, roll_deg: float = 0.0
    ) -> Pose:
        """Yaw about world +Z from +X, pitch up from horizontal, roll about the optical axis.

        Defined without a singularity: at pitch = -90 the camera looks straight down and yaw
        still sets which world direction is image-right.
        """
        y, p, r = (math.radians(a) for a in (yaw_deg, pitch_deg, roll_deg))
        fwd = np.array([math.cos(p) * math.cos(y), math.cos(p) * math.sin(y), math.sin(p)])
        right = np.array([math.sin(y), -math.cos(y), 0.0])
        down = np.cross(fwd, right)
        # Positive roll turns image-right towards image-down (clockwise as seen in the image).
        right_r = math.cos(r) * right + math.sin(r) * down
        down_r = np.cross(fwd, right_r)
        return Pose(np.asarray(position, dtype=np.float64), np.stack([right_r, down_r, fwd], 1))

    @property
    def forward(self) -> F64:
        return self.rotation[:, 2]


@dataclass(frozen=True)
class Projection:
    """world_to_pixel output for N points."""

    uv: F64
    """(N, 2) continuous pixel coordinates; NaN when the point is not in front."""
    depth_m: F64
    """(N,) distance along the optical axis."""
    range_m: F64
    """(N,) Euclidean distance from the camera centre."""


@dataclass(frozen=True)
class Camera:
    name: str
    intrinsics: Intrinsics
    pose: Pose
    meta: dict[str, object] = field(default_factory=dict, compare=False)

    def world_to_pixel(self, points: ArrayLike) -> Projection:
        p = np.atleast_2d(np.asarray(points, dtype=np.float64))
        d = p - self.pose.position
        cam = d @ self.pose.rotation  # (N, 3) in camera axes
        z = cam[:, 2]
        front = z > 0
        safe_z = np.where(front, z, 1.0)
        xd, yd = self.intrinsics.distort(cam[:, 0] / safe_z, cam[:, 1] / safe_z)
        k = self.intrinsics
        uv = np.stack([k.f_px * xd + k.cx, k.f_px * yd + k.cy], axis=1)
        uv[~front] = np.nan
        return Projection(uv, z, np.linalg.norm(d, axis=1))

    def pixel_to_ray(self, uv: ArrayLike) -> tuple[F64, F64]:
        """Continuous pixel coordinates to world rays. Returns (origins, unit directions)."""
        q = np.atleast_2d(np.asarray(uv, dtype=np.float64))
        k = self.intrinsics
        xn, yn = k.undistort((q[:, 0] - k.cx) / k.f_px, (q[:, 1] - k.cy) / k.f_px)
        dirs_cam = np.stack([xn, yn, np.ones_like(xn)], axis=1)
        dirs_cam /= np.linalg.norm(dirs_cam, axis=1, keepdims=True)
        dirs = dirs_cam @ self.pose.rotation.T
        origins = np.broadcast_to(self.pose.position, dirs.shape).copy()
        return origins, dirs

    def in_image(self, uv: F64, border_px: float = 0.0) -> NDArray[np.bool_]:
        """True where uv lies in [border, size - border) on both axes. NaN is False."""
        w, h = self.intrinsics.width_px, self.intrinsics.height_px
        u, v = uv[:, 0], uv[:, 1]
        with np.errstate(invalid="ignore"):
            return (u >= border_px) & (u < w - border_px) & (v >= border_px) & (v < h - border_px)


def pixel_centre(i: ArrayLike, j: ArrayLike) -> F64:
    """Continuous coordinates of the centre of pixel column i, row j."""
    ii = np.asarray(i, dtype=np.float64)
    jj = np.asarray(j, dtype=np.float64)
    return np.stack(np.broadcast_arrays(ii + 0.5, jj + 0.5), axis=-1)
