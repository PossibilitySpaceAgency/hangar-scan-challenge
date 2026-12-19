"""Fixed-station pose from surveyed fiducial targets (Rule 8). No nominal-pose fallback.

Port of the deleted held ``recon/calibration.py`` (D29): rigid Kabsch fit of the instrument-frame target
centres onto their surveyed coordinates, with every fifth visible target held out as a check.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from hangar.artifacts.scans import PoseEstimate, StationLayout

MIN_FIT = 4
MIN_CHECK = 2
MAX_FIT_RMS_MM = 10.0
MAX_CHECK_MM = 20.0
"""Provisional limits for targets up to 75 m with derated angle error (a few mm at range)."""
TARGET_SIGMA_M = (0.0005, 0.00007)
"""Assumed target-centre error a + b*r for weighting: 0.5 mm plus 1.5 x 10 arcsec."""


class ResectionError(ValueError):
    pass


def resect(sid: str, surveyed: NDArray[np.float64], local: NDArray[np.float64]) -> PoseEstimate:
    n = len(local)
    # Hold out an evenly spread fifth (at least MIN_CHECK) of the targets as checks.
    check = np.zeros(n, bool)
    check[
        np.linspace(0, n - 1, max(MIN_CHECK, n // 5)).round().astype(int)[: max(0, n - MIN_FIT)]
    ] = True
    fit = ~check
    if fit.sum() < MIN_FIT or check.sum() < MIN_CHECK:
        raise ResectionError(f"{n} targets visible: need {MIN_FIT} fit + {MIN_CHECK} check")
    # Weight by the expected centre error, which grows with range (angle accuracy).
    r = np.linalg.norm(local, axis=1)
    w = 1.0 / (TARGET_SIGMA_M[0] ** 2 + (TARGET_SIGMA_M[1] * r) ** 2)
    wf = w[fit] / w[fit].sum()
    mx = wf @ local[fit]
    my = wf @ surveyed[fit]
    x = local[fit] - mx
    y = surveyed[fit] - my
    if np.linalg.svd(x, compute_uv=False)[1] / np.sqrt(len(x)) < 1.0:
        raise ResectionError("target spread below 1 m on the second axis")
    u, _, vt = np.linalg.svd((x * wf[:, None]).T @ y)
    rot = vt.T @ np.diag([1.0, 1.0, np.sign(np.linalg.det(vt.T @ u.T))]) @ u.T
    origin = my - rot @ mx
    err = 1000 * np.linalg.norm(local @ rot.T + origin - surveyed, axis=1)
    rms = float(np.sqrt(np.mean(err[fit] ** 2)))
    chk = float(err[check].max())
    if rms > MAX_FIT_RMS_MM or chk > MAX_CHECK_MM:
        raise ResectionError(f"residuals too high (fit RMS {rms:.2f} mm, check max {chk:.2f} mm)")
    t = np.eye(4)
    t[:3, :3] = rot
    t[:3, 3] = origin
    q = {"fit_rms_mm": round(rms, 3), "check_max_mm": round(chk, 3), "targets": n}
    return PoseEstimate(sid, tuple(tuple(r) for r in t.tolist()), "target-resection", q)


def localize(layout: StationLayout, obs: Path) -> tuple[list[PoseEstimate], dict[str, str]]:
    """One pose per station that measured targets; reasons for every station without one."""
    surveyed = np.asarray(layout.targets_m, dtype=np.float64)
    poses: list[PoseEstimate] = []
    rejected: dict[str, str] = {}
    for s in layout.stations:
        f = obs / s.id / "targets.npz"
        if not f.is_file():
            rejected[s.id] = "no target measurements"
            continue
        with np.load(f, allow_pickle=False) as z:
            ids, local = z["ids"], z["local"]
        try:
            poses.append(resect(s.id, surveyed[ids], local))
        except ResectionError as e:
            rejected[s.id] = str(e)
    return poses, rejected
