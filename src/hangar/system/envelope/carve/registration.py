"""Register measured image landmarks to a fixed map, starting at the nominal mount."""

from typing import Any

import numpy as np
from numpy.typing import NDArray

from hangar.kernel.camera import Camera, Pose

F64 = NDArray[np.float64]


def _step(cam: Camera, delta: F64) -> Camera:
    x, y, z = delta[3:]
    skew = np.array([[0.0, -z, y], [z, 0.0, -x], [-y, x, 0.0]])
    # Cayley rotation update (exactly orthogonal, first-order angular increment).
    rotation = np.linalg.solve(np.eye(3) - skew / 2, np.eye(3) + skew / 2)
    pose = Pose(cam.pose.position + delta[:3], rotation @ cam.pose.rotation)
    return Camera(cam.name, cam.intrinsics, pose, cam.meta)


def _fit(cam: Camera, atlas: F64, rows: list[list[float]]) -> tuple[Camera, float]:
    obs = np.asarray(rows, float)
    if len(rows) < 12 or obs.shape != (len(rows), 3) or not np.isfinite(obs).all():
        raise ValueError("insufficient or invalid landmarks")
    ids = obs[:, 0].astype(int)
    if np.any((ids < 0) | (ids >= len(atlas))) or len(np.unique(ids)) != len(rows):
        raise ValueError("invalid feature IDs")
    points = atlas[ids]
    for _ in range(8):
        uv = cam.world_to_pixel(points).uv
        if not np.isfinite(uv).all():
            raise ValueError("features outside registration domain")
        eps = 1e-6
        jac = np.column_stack(
            [(_step(cam, d).world_to_pixel(points).uv - uv).ravel() / eps for d in np.eye(6) * eps]
        )
        delta, _, rank, sv = np.linalg.lstsq(jac, (obs[:, 1:] - uv).ravel(), rcond=None)
        if rank < 6 or sv[0] / sv[-1] > 5000:
            raise ValueError("ill-conditioned registration")
        cam = _step(cam, delta)
        if np.linalg.norm(delta) < 1e-8:
            break
    rms = float(np.sqrt(np.mean((cam.world_to_pixel(points).uv - obs[:, 1:]) ** 2)))
    if not rms < 1.0:
        raise ValueError("excessive pixel residual")
    return cam, rms


def register(
    cam: Camera, atlas: F64, frames: dict[str, list[list[float]]]
) -> tuple[Camera | None, dict[str, Any]]:
    report: dict[str, Any] = {"status": "quarantined"}
    poses = []
    for name in ("background", "capture"):
        rows = frames.get(name, [])
        try:
            fit, rms = _fit(cam, atlas, rows)
        except (ValueError, np.linalg.LinAlgError) as exc:
            return None, dict(report, reason=str(exc))
        poses.append(fit.pose)
        report[name] = dict(
            samples=len(rows),
            rms_px=rms,
            position_m=fit.pose.position.tolist(),
            rotation=fit.pose.rotation.tolist(),
        )
    a, b = poses
    angle = np.degrees(np.arccos(np.clip((np.trace(a.rotation.T @ b.rotation) - 1) / 2, -1.0, 1.0)))
    shift = float(np.linalg.norm(a.position - b.position))
    report.update(motion_deg=float(angle), motion_m=shift)
    if angle > 0.1 or shift > 0.05:
        return None, dict(report, reason="camera moved between frames")
    return Camera(cam.name, cam.intrinsics, a, cam.meta), dict(report, status="registered")
