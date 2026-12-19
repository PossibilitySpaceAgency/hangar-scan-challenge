"""Fixed ground anchors for the drone joint adjustment (fusion spec §1, FU-1)."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

import numpy as np
import open3d as o3d
from numpy.typing import ArrayLike, NDArray

F = NDArray[np.float64]
Poses = tuple[list[F], list[F]]


class Capture(Protocol):
    """A thinned drone footprint in sensor coordinates."""

    pts: F
    nrm: F


class Normal(Protocol):
    def add(self, idx: tuple[int, ...], jac: F, r: F, w: F) -> None: ...


@dataclass(frozen=True)
class AnchorParams:
    samples: int = 300
    sigma_m: float = 0.0008
    min_pairs: int = 30
    normal_dot: float = 0.85
    voxel_m: float = 0.004
    final_gate_m: float = 0.004


def _sigma(values: ArrayLike, count: int) -> F:
    sigma = np.broadcast_to(np.asarray(values, dtype=float), (count,))
    if not np.isfinite(sigma).all() or np.any(sigma <= 0):
        raise ValueError("expected positive finite uncertainties in metres")
    return sigma


class GroundAnchor:
    """Build once per ground region. Only drone poses receive Jacobian blocks."""

    def __init__(
        self, xyz: ArrayLike, sigma_m: ArrayLike, params: AnchorParams = AnchorParams()
    ) -> None:
        self.params = params
        points = np.asarray(xyz, dtype=float)
        if points.ndim != 2 or points.shape[1] != 3 or not np.isfinite(points).all():
            raise ValueError("expected finite ground coordinates (N, 3)")
        sigma = _sigma(sigma_m, len(points))
        self.index = None
        if len(points) < 16:
            return
        pc = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(points))
        pc, _, trace = pc.voxel_down_sample_and_trace(
            params.voxel_m, points.min(0) - 1, points.max(0) + 1
        )
        if len(trace) < 16:
            return
        # Use one measured sigma per cell as in the prototype. Do not assume
        # independent errors for all the returns from the same station.
        self.sigma = sigma[np.fromiter((t[0] for t in trace), dtype=np.int64)]
        del trace
        pc.estimate_normals(o3d.geometry.KDTreeSearchParamKNN(16))
        self.points = np.asarray(pc.points)
        self.normals = np.asarray(pc.normals)
        self.index = o3d.core.nns.NearestNeighborSearch(o3d.core.Tensor.from_numpy(self.points))
        self.index.knn_index()

    def _match(
        self, cap: Capture, pose: tuple[F, F], gate: float, rng: np.random.Generator
    ) -> tuple[F, F, F]:
        if self.index is None or not len(cap.pts):
            return np.empty((0, 6)), np.empty(0), np.empty(0)
        rot, cen = pose
        p = self.params
        ids = rng.choice(len(cap.pts), min(p.samples, len(cap.pts)), replace=False)
        arm = cap.pts[ids] @ rot.T
        x = arm + cen
        nb, d2 = self.index.knn_search(o3d.core.Tensor.from_numpy(np.ascontiguousarray(x)), 1)
        nn = nb.numpy().ravel()
        dot = np.einsum("ij,ij->i", cap.nrm[ids] @ rot.T, self.normals[nn])
        ok = (d2.numpy().ravel() < gate**2) & (np.abs(dot) > p.normal_dot)
        nn = nn[ok]
        normal = self.normals[nn]
        r = np.einsum("ij,ij->i", normal, x[ok] - self.points[nn])
        jac = np.hstack([np.cross(arm[ok], normal), normal])
        return jac, r, np.hypot(p.sigma_m, self.sigma[nn])

    def add_terms(
        self, caps: Sequence[Capture], poses: Poses, max_d: float, it: int, ne: Normal
    ) -> int:
        """Add robust point-to-plane terms inside one pass of the drone solver."""
        rng = np.random.default_rng(1000 + it)
        used = 0
        for i, (cap, rot, cen) in enumerate(zip(caps, *poses, strict=True)):
            jac, r, sigma = self._match(cap, (rot, cen), max_d, rng)
            if len(r) >= self.params.min_pairs:
                # Huber threshold at twice the pair uncertainty.
                w = 1 / (np.maximum(1.0, np.abs(r) / (2 * sigma)) * sigma**2)
                ne.add((i,), jac, r, w)
                used += 1
        return used

    def finalize(
        self, caps: Sequence[Capture], poses: Poses, prior: Poses, prior_sigma_m: ArrayLike
    ) -> list[dict[str, Any]]:
        """Recheck solved footprints. Restore rejected poses from the unanchored solve in place."""
        rng = np.random.default_rng(1000)
        sigmas = _sigma(prior_sigma_m, len(caps))
        reports = []
        for i, (cap, rot, cen, r0, c0) in enumerate(zip(caps, *poses, *prior, strict=True)):
            _, r, sigma = self._match(cap, (rot, cen), self.params.final_gate_m, rng)
            # RMS displacement across the footprint includes lever-arm error from rotation.
            delta = cap.pts @ (rot - r0).T + (cen - c0)
            correction = (
                float(np.sqrt(np.mean(np.sum(delta**2, axis=1))))
                if len(delta)
                else float(np.linalg.norm(cen - c0))
            )
            enough = len(r) >= self.params.min_pairs
            residual = float(np.sqrt(np.median(r**2))) if enough else None
            reason = None
            if not np.isfinite(correction) or correction > 3 * sigmas[i]:
                reason = "correction"
            elif enough and np.median((r / sigma) ** 2) > 9:
                reason = "residual"
            if reason:
                poses[0][i], poses[1][i] = r0.copy(), c0.copy()
            anchored = enough and reason is None
            reports.append(
                {
                    "anchored": anchored,
                    "pairs": len(r),
                    "residual_mm": residual * 1000 if residual is not None else None,
                    "correction_mm": correction * 1000 if np.isfinite(correction) else None,
                    "prior_sigma_mm": float(sigmas[i] * 1000),
                    "rejection": reason,
                    "registration_sigma_mm": max(0.5, (residual or 0.0) * 1000)
                    if anchored
                    else 3.0,
                }
            )
        return reports
