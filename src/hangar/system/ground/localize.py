"""Scanner pose from surveyed fiducials (Rule 8): no nominal-pose fallback, no truth.

The installation surveys coded target panels on the walls once, with a total station.
At each station the scanner fits the centres of the targets it can see, in its own frame.
A weighted rigid fit (the held `recon.calibration` Kabsch resection, with weights for
range-dependent target noise) gives world_from_scanner. Every fifth target is held out as a
check; the fit is rejected when residuals exceed what the noise model allows.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

WALL_X = 40.0
WALL_Y = 36.0


@dataclass(frozen=True)
class Resection:
    rotation: NDArray[np.float64]
    origin: NDArray[np.float64]
    fit_rms_sigma: float
    """Weighted fit residual in units of the expected target noise (about 1 when consistent)."""
    check_max_sigma: float
    targets: int


def fiducial_layout() -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Nominal panel centres and inward normals: every 8 m along each wall at four heights."""
    pts = []
    nrm = []
    heights = (1.5, 4.0, 9.0, 16.0)
    for x in np.arange(-36.0, 36.1, 8.0):
        for z in heights:
            for s in (-1, 1):
                pts.append((x, s * (WALL_Y - 0.01), z))
                nrm.append((0.0, -s, 0.0))
    for y in np.arange(-32.0, 32.1, 8.0):
        for z in heights:
            for s in (-1, 1):
                pts.append((s * (WALL_X - 0.01), y, z))
                nrm.append((-s, 0.0, 0.0))
    return np.array(pts), np.array(nrm)


def target_sigma_m(r: NDArray[np.float64]) -> NDArray[np.float64]:
    """System's own noise assumption for a fitted target centre (per axis)."""
    return np.maximum(0.0006, 0.0025 * r / 50) + 0.0005  # plus the wall survey


def resect(
    ids: NDArray[np.int64], local: NDArray[np.float64], surveyed: NDArray[np.float64],
    max_sigma: float = 3.0,
) -> tuple[Resection | None, str]:  # fmt: skip
    if len(ids) < 6:
        return None, f"only {len(ids)} targets"
    world = surveyed[ids]
    w = 1 / target_sigma_m(np.linalg.norm(local, axis=1)) ** 2
    check = np.zeros(len(ids), bool)
    check[::5] = True
    fit = ~check
    wf = w[fit] / w[fit].sum()
    ms = (wf[:, None] * local[fit]).sum(0)
    mt = (wf[:, None] * world[fit]).sum(0)
    h = ((local[fit] - ms) * wf[:, None]).T @ (world[fit] - mt)
    u, sv, vt = np.linalg.svd(h)
    if sv[1] < 1e-3 * sv[0]:
        return None, "targets nearly collinear"
    rot = vt.T @ np.diag([1.0, 1.0, np.sign(np.linalg.det(vt.T @ u.T))]) @ u.T
    origin = mt - rot @ ms
    res = np.linalg.norm(local @ rot.T + origin - world, axis=1) / (
        np.sqrt(3) * target_sigma_m(np.linalg.norm(local, axis=1))
    )
    fit_rms = float(np.sqrt(np.mean(res[fit] ** 2)))
    chk = float(res[check].max()) if check.any() else 0.0
    if fit_rms > max_sigma or chk > 2 * max_sigma:
        return None, f"residuals too high (fit {fit_rms:.1f} sigma, check {chk:.1f} sigma)"
    return Resection(rot, origin, fit_rms, chk, len(ids)), "ok"
