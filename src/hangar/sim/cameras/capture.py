"""Change masks: background capture (map, crane at background x) vs. test capture (map + object).

Assumption (graded `assumption`): on plain matte surfaces a fixed camera detects the object
wherever the first-hit range changes by more than CHANGE_ABS_M or CHANGE_REL x range. This
stands in for image differencing against a reference frame; lighting, shadows and texture
are not modelled in pass 1.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from hangar.artifacts import CHANGE, NO_CHANGE, NO_DATA, Installation, Measurements
from hangar.artifacts.measurements import map_features
from hangar.kernel.camera import Camera, Pose
from hangar.kernel.raycast import MeshScene, load_stl
from hangar.sim.cameras.render import render_range
from hangar.site import HangarMap

CHANGE_ABS_M = 0.05
CHANGE_REL = 0.01
CRANE_POSITION_SIGMA_M = 0.05
"""Assumed 1-sigma error of the crane controller's reported bridge position."""


@dataclass(frozen=True)
class Placement:
    """Object pose: yaw about +Z through its local origin, then translate. Metres, degrees."""

    x_m: float = 0.0
    y_m: float = 0.0
    yaw_deg: float = 0.0
    z_m: float = 0.0


@dataclass(frozen=True)
class Faults:
    lost: tuple[str, ...] = ()
    """Cameras that return nothing (all NO_DATA)."""
    drift_deg: dict[str, tuple[float, float]] = field(default_factory=dict)
    """Camera id -> (yaw, pitch) rotation in degrees applied after installation."""
    flip_rate: float = 0.0
    """Probability that a valid mask pixel is flipped."""
    crane_capture_x_m: float | None = None
    """Crane x at capture when it moved after the background frame; None = not moved."""

    capture_drift_deg: dict[str, tuple[float, float]] = field(default_factory=dict)
    """Additional yaw and pitch (degrees) between reference and capture."""
    missing_crane_telemetry: bool = False
    """Controller unavailable at both frames. No positions are reported."""

    def to_dict(self) -> dict[str, Any]:
        return {
            "lost": list(self.lost),
            "drift_deg": {k: list(v) for k, v in self.drift_deg.items()},
            "capture_drift_deg": {k: list(v) for k, v in self.capture_drift_deg.items()},
            "missing_crane_telemetry": self.missing_crane_telemetry,
            "flip_rate": self.flip_rate,
            "crane_capture_x_m": self.crane_capture_x_m,
        }


def place_object(path: str | Path, p: Placement) -> tuple[NDArray[np.float64], NDArray[np.int64]]:
    v, t = load_stl(path)
    c, s = math.cos(math.radians(p.yaw_deg)), math.sin(math.radians(p.yaw_deg))
    rot = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])
    return v @ rot.T + np.array([p.x_m, p.y_m, p.z_m]), t


def _drifted(cam: Camera, yaw_pitch: tuple[float, float]) -> Camera:
    def rz(a: float) -> NDArray[np.float64]:
        c, s = math.cos(a), math.sin(a)
        return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])

    yaw, pitch = (math.radians(a) for a in yaw_pitch)
    # Pitch about the camera's own x axis (image right), then yaw about world Z.
    c, s = math.cos(pitch), math.sin(pitch)
    rx = np.array([[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]])
    rot = rz(yaw) @ cam.pose.rotation @ rx
    return Camera(cam.name, cam.intrinsics, Pose(cam.pose.position, rot), cam.meta)


def change_mask(bg: NDArray[np.float32], cap: NDArray[np.float32]) -> NDArray[np.uint8]:
    with np.errstate(invalid="ignore"):
        tol = np.maximum(CHANGE_ABS_M, CHANGE_REL * np.where(np.isfinite(bg), bg, 0.0))
        diff = np.abs(cap - bg)
        changed = (np.isfinite(bg) != np.isfinite(cap)) | (diff > tol)
    m = np.where(changed, CHANGE, NO_CHANGE).astype(np.uint8)
    m[~np.isfinite(bg) & ~np.isfinite(cap)] = NO_DATA
    return m


def _observe(
    cam: Camera, scene: MeshScene, atlas: NDArray[np.float64], rng: np.random.Generator
) -> list[list[float]]:
    """Assume known feature correspondences, with occlusion and centroid noise."""
    ids = np.flatnonzero(np.isfinite(atlas).all(1))
    xyz = atlas[ids] + rng.normal(0, 0.0005, (len(ids), 3))
    proj = cam.world_to_pixel(xyz)
    eye = np.broadcast_to(cam.pose.position, xyz.shape)
    hit = scene.cast(eye, (xyz - eye) / proj.range_m[:, None])
    k = cam.intrinsics
    visible = (np.abs(hit.t - proj.range_m) < 0.01) & np.all(
        (proj.uv >= 0) & (proj.uv < [k.width_px, k.height_px]), axis=1
    )
    pixels = proj.uv + rng.normal(0, 0.3, proj.uv.shape)
    return np.column_stack((ids[visible], pixels[visible])).tolist()


def capture(
    installation: Installation,
    hangar: HangarMap,
    obj: tuple[NDArray[np.float64], NDArray[np.int64]] | None,
    *,
    downsample: int = 8,
    faults: Faults | None = None,
    seed: int = 0,
) -> Measurements:
    """Render background and capture for every camera and return the change masks."""
    faults = faults or Faults()
    rng = np.random.default_rng(seed)
    bg_scene = hangar.scene()
    cap_map = (
        hangar
        if faults.crane_capture_x_m is None
        else hangar.with_crane_at(faults.crane_capture_x_m)
    )
    cap_scene = MeshScene()
    cap_scene.add_mesh(cap_map.vertices, cap_map.triangles, "hangar")
    if obj is not None:
        cap_scene.add_mesh(obj[0], obj[1], "object")
    masks: dict[str, NDArray[np.uint8]] = {}
    landmarks = {}
    for index, cam in enumerate(installation.kernel_cameras()):
        survey = np.random.default_rng([seed, index, 405])
        atlas = map_features(cam, bg_scene, hangar.crane)
        cam = Camera(
            cam.name,
            cam.intrinsics,
            Pose(cam.pose.position + survey.normal(0, 0.005, 3), cam.pose.rotation),
            cam.meta,
        )
        cam = _drifted(cam, (survey.normal(0, 0.02), survey.normal(0, 0.02)))
        if cam.name in faults.drift_deg:
            cam = _drifted(cam, faults.drift_deg[cam.name])
        bg = render_range(cam, bg_scene, downsample)
        if cam.name in faults.lost:
            masks[cam.name] = np.full(bg.shape, NO_DATA, np.uint8)
            continue
        reference = _observe(cam, bg_scene, atlas, survey)
        if cam.name in faults.capture_drift_deg:
            cam = _drifted(cam, faults.capture_drift_deg[cam.name])
        landmarks[cam.name] = dict(
            background=reference, capture=_observe(cam, cap_scene, atlas, survey)
        )
        m = change_mask(bg, render_range(cam, cap_scene, downsample))
        if faults.flip_rate > 0:
            flip = (rng.random(m.shape) < faults.flip_rate) & (m != NO_DATA)
            m[flip] = np.where(m[flip] == CHANGE, NO_CHANGE, CHANGE)
        masks[cam.name] = m
    if faults.missing_crane_telemetry:
        return Measurements(installation.name, masks, downsample, landmarks=landmarks)
    # The crane controller reports the bridge position at each frame: a real measurement.
    cap_x = hangar.crane_x_m if faults.crane_capture_x_m is None else faults.crane_capture_x_m
    meta = {
        "crane_x_m": {
            "background": round(hangar.crane_x_m + rng.normal(0, CRANE_POSITION_SIGMA_M), 3),
            "capture": round(cap_x + rng.normal(0, CRANE_POSITION_SIGMA_M), 3),
            "sigma_m": CRANE_POSITION_SIGMA_M,
            "source": "crane controller position (assumed available, assumed sigma)",
        }
    }
    return Measurements(installation.name, masks, downsample, meta, landmarks)
