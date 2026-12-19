"""Register structured-light captures into one world frame without truth poses (Rule 8).

Unknowns: one pose (R_i, c_i) per capture, sensor frame -> world. Evidence, each optional:
- onboard odometry: relative motion between consecutive captures, and roll/pitch from gravity;
- position fixes of the drone from fixed trackers (total station prism, or the fixed cameras);
- attitude fixes from the nav camera's resection (``fixes.navcam_R``, AC-3);
- overlap: point-to-plane residuals between captures whose footprints overlap.
A Gauss-Newton loop linearises each pose with a small rotation about its own centre,
x' = exp(w)(x - c) + c + t, and solves block-sparse normal equations by conjugate gradients.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import open3d as o3d
from numpy.typing import NDArray

F = NDArray[np.float64]


@dataclass(frozen=True)
class RegParams:
    """Which evidence to use and its assumed 1-sigma errors (nominal, not realised, values)."""

    fixes: str | None = "ts"
    """'ts' (total stations), 'cameras', 'navcam' (onboard resection on wall targets, with its
    own reported sigma), or None: which fixes become position priors."""
    icp: bool = True
    fix_sigma_m: float = 0.003
    odo_m_per_sqrt_m: float = 0.005
    yaw_rad_per_sqrt_m: float = math.radians(0.05)
    tilt_sigma_rad: float = math.radians(0.07)
    icp_sigma_m: float = 0.002
    """Overlap residual sigma: each capture carries a ~2 mm depth error from its scale, so
    0.5 mm overweighted overlap (agents/research/accuracy)."""
    huber: float = 2.0
    voxel_m: float = 0.004
    samples: int = 300
    overlap_m: float = 0.45
    """Nominal footprint half-width; callers set 0.5 x the footprint width."""
    pair_reach: float = 1.0
    """ICP pairs: footprint centres within overlap_m x pair_reach. Wider reach hurt the
    densified plan (agents/research/accuracy)."""
    attitude: bool = True
    """Use the nav camera's attitude fix when the observation reports one (AC-3)."""
    standoff_m: float = 0.65
    """Nominal sensor-to-surface distance used to place each footprint centre (sensor profile)."""
    schedule: tuple[float, ...] = (0.05, 0.02, 0.01, 0.006, 0.004, 0.004)


def _skew(v: F) -> F:
    return np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])


def _exp(w: F) -> F:
    a = float(np.linalg.norm(w))
    if a < 1e-15:
        return np.eye(3)
    k = _skew(w / a)
    return np.eye(3) + math.sin(a) * k + (1 - math.cos(a)) * k @ k


def _log(r: F) -> F:
    c = max(-1.0, min(1.0, (np.trace(r) - 1) / 2))
    a = math.acos(c)
    v = np.array([r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1]])
    return v * (0.5 if a < 1e-9 else a / (2 * math.sin(a)))


@dataclass
class Capture:
    """One capture as System sees it: thinned local points, normals, onboard pose, fix."""

    pts: F
    nrm: F
    rot0: F
    cen0: F
    fix: F | None
    nfix: int
    fix_sigma: float | None = None
    """Per-capture fix sigma when the fix reports one (navcam), else RegParams.fix_sigma_m."""
    att: F | None = None
    """Sensor-to-world rotation from the nav camera's resection, if reported."""
    att_sigma: float | None = None
    _index: Any = field(default=None, init=False, repr=False)

    def nearest(self, world: F, rotation: F, centre: F) -> tuple[NDArray[np.int64], F]:
        """Rigid pose updates leave a capture's local search tree unchanged."""
        if self._index is None:
            self._index = o3d.core.nns.NearestNeighborSearch(o3d.core.Tensor.from_numpy(self.pts))
            self._index.knn_index()
        local = (world - centre) @ rotation
        nb, d2 = self._index.knn_search(o3d.core.Tensor.from_numpy(local), 1)
        return nb.numpy().ravel(), d2.numpy().ravel()


@dataclass
class Normal:
    """Block-sparse normal equations H x = -g over 6-vectors (rotation, translation) per pose."""

    n: int
    blocks: dict[tuple[int, int], F] = field(default_factory=dict)
    g: F = field(init=False)

    def __post_init__(self) -> None:
        self.g = np.zeros(6 * self.n)

    def add(self, idx: tuple[int, ...], jac: F, r: F, w: F) -> None:
        """Residuals r (m,) with Jacobian jac (m, 6*len(idx)) over poses idx, weights w (m,)."""
        jw = jac * w[:, None]
        for a, i in enumerate(idx):
            jwa = jw[:, 6 * a : 6 * a + 6]
            self.g[6 * i : 6 * i + 6] += jwa.T @ r
            for b, j in enumerate(idx):
                blk = jwa.T @ jac[:, 6 * b : 6 * b + 6]
                prev = self.blocks.get((i, j))
                self.blocks[(i, j)] = blk if prev is None else prev + blk

    def solve(self, iters: int = 500) -> F:
        """Preconditioned conjugate gradients with block-Jacobi preconditioning."""
        keys = np.array(list(self.blocks), dtype=np.int64)
        mats = np.stack(list(self.blocks.values()))
        rows, cols = keys[:, 0], keys[:, 1]
        diag = np.tile(np.eye(6), (self.n, 1, 1)) * 1e-6
        on = rows == cols
        diag[rows[on]] += mats[on]
        inv = np.linalg.inv(diag)

        def mul(x: F) -> F:
            xb = x.reshape(-1, 6)
            y = np.zeros_like(xb)
            np.add.at(y, rows, np.einsum("kab,kb->ka", mats, xb[cols]))
            return (y + 1e-6 * xb).ravel()

        def pre(x: F) -> F:
            return np.einsum("kab,kb->ka", inv, x.reshape(-1, 6)).ravel()

        b = -self.g
        x = np.zeros_like(b)
        r = b.copy()
        z = pre(r)
        d = z.copy()
        rz = float(r @ z)
        tol = 1e-10 * float(np.linalg.norm(b)) + 1e-30
        for _ in range(iters):
            q = mul(d)
            dq = float(d @ q)
            if float(np.linalg.norm(r)) <= tol or dq <= 0:
                break
            alpha = rz / dq
            x += alpha * d
            r -= alpha * q
            if float(np.linalg.norm(r)) <= tol:
                break
            z = pre(r)
            rz_new = float(r @ z)
            d = z + (rz_new / rz) * d
            rz = rz_new
        return x


def prepare(obs: list[dict[str, Any]], p: RegParams) -> list[Capture]:
    """Thin each capture, estimate normals (towards the sensor), pick its tracker fixes."""
    out = []
    for o in obs:
        pc = o3d.geometry.PointCloud(
            o3d.utility.Vector3dVector(o["points_local"].astype(np.float64))
        ).voxel_down_sample(p.voxel_m)
        pc.estimate_normals(o3d.geometry.KDTreeSearchParamKNN(16))
        pts = np.asarray(pc.points).copy()
        n = np.asarray(pc.normals).copy()
        n[np.einsum("ij,ij->i", n, -pts) < 0] *= -1
        fixes = o["fixes"]
        use = []
        if p.fixes == "ts":
            use = [np.array(v) for k, v in fixes.items() if k.startswith("ts")]
        elif p.fixes == "cameras" and "cameras" in fixes:
            use = [np.array(fixes["cameras"])]
        elif p.fixes == "navcam" and "navcam" in fixes:
            use = [np.array(fixes["navcam"])]
        fix = np.mean(use, axis=0) if use else None
        fs = float(fixes["navcam_sigma"]) if p.fixes == "navcam" and use else None
        att = att_s = None
        if p.attitude and p.fixes == "navcam" and "navcam_R" in fixes:
            att, att_s = np.asarray(fixes["navcam_R"], float), float(fixes["navcam_att_sigma"])
        out.append(
            Capture(pts, n, o["R_est"].copy(), o["c_est"].copy(), fix, len(use), fs, att, att_s)
        )
    return out


def _initial(caps: list[Capture]) -> tuple[list[F], list[F]]:
    """Onboard poses, shifted onto the nearest-in-time fix where fixes exist."""
    rot = [c.rot0.copy() if c.att is None else c.att.copy() for c in caps]
    cen = [c.cen0.copy() for c in caps]
    idx = np.array([i for i, c in enumerate(caps) if c.fix is not None], dtype=np.int64)
    if len(idx) == 0:
        return rot, cen
    for i in range(len(caps)):
        j = int(idx[np.argmin(np.abs(idx - i))])
        fix = caps[j].fix
        if fix is not None:
            cen[i] = caps[i].cen0 + (fix - caps[j].cen0)
    return rot, cen


def register(obs: list[dict[str, Any]], p: RegParams) -> tuple[list[F], list[F], dict[str, Any]]:
    """Return per-capture (R, c) estimates and a report. Observations are in capture order."""
    caps = prepare(obs, p)
    rot, cen = _initial(caps)
    pairs = _pairs(caps, p) if p.icp else []
    report: dict[str, Any] = {
        "captures": len(caps),
        "fixed": sum(c.fix is not None for c in caps),
        "attitude_fixed": sum(c.att is not None for c in caps),
        "pairs": len(pairs),
    }
    for it, max_d in enumerate(p.schedule if p.icp else (0.0,)):
        ne = Normal(len(caps))
        _priors(caps, (rot, cen), p, ne)
        used = _icp_terms(caps, (rot, cen), (pairs, max_d, it), p, ne) if p.icp else 0
        delta = ne.solve().reshape(-1, 6)
        for i in range(len(caps)):
            rot[i] = _exp(delta[i, :3]) @ rot[i]
            cen[i] = cen[i] + delta[i, 3:]
        step = round(float(1000 * np.abs(delta[:, 3:]).max()), 3)
        report[f"iter{it}"] = {"pairs_used": used, "step_mm_max": step}
    return rot, cen, report


def _icp_terms(
    caps: list[Capture],
    poses: tuple[list[F], list[F]],
    gate: tuple[list[tuple[int, int]], float, int],
    p: RegParams,
    ne: Normal,
) -> int:
    """Point-to-plane residuals between overlapping captures, Huber-weighted."""
    rot, cen = poses
    pairs, max_d, seed = gate
    rng = np.random.default_rng(seed)
    used = 0
    # Transform just the sampled rows, freeing the two full world arrays for local trees.
    for i, j in sorted(pairs, key=lambda ij: ij[1]):
        count = len(caps[i].pts)
        s = rng.choice(count, min(p.samples, count), replace=False)
        x = caps[i].pts[s] @ rot[i].T + cen[i]
        nb, d2 = caps[j].nearest(x, rot[j], cen[j])
        ni = caps[i].nrm[s] @ rot[i].T
        nj = caps[j].nrm[nb] @ rot[j].T
        close = np.sqrt(d2) < max_d
        ok = close & (np.abs(np.einsum("ij,ij->i", ni, nj)) > 0.85)
        if ok.sum() < 20:
            continue
        x, nj = x[ok], nj[ok]
        y = caps[j].pts[nb[ok]] @ rot[j].T + cen[j]
        r = np.einsum("ij,ij->i", nj, x - y)
        a = np.abs(r) / p.icp_sigma_m
        w = np.where(a <= p.huber, 1.0, p.huber / np.maximum(a, 1e-12)) / p.icp_sigma_m**2
        jac = np.hstack([np.cross(x - cen[i], nj), nj, -np.cross(y - cen[j], nj), -nj])
        ne.add((i, j), jac, r, w)
        used += 1
    return used


def _pairs(caps: list[Capture], p: RegParams) -> list[tuple[int, int]]:
    """Capture pairs whose nominal footprint centres are close and views not opposed."""
    looks = np.array([c.rot0[:, 2] for c in caps])
    foot = np.array([c.cen0 for c in caps]) + looks * p.standoff_m
    out = []
    for i in range(len(caps)):
        d = np.linalg.norm(foot - foot[i], axis=1)
        for j in np.flatnonzero((d < p.overlap_m * p.pair_reach) & (np.arange(len(caps)) > i)):
            if float(looks[i] @ looks[j]) > 0.3:
                out.append((i, int(j)))
    return out


def _priors(caps: list[Capture], poses: tuple[list[F], list[F]], p: RegParams, ne: Normal) -> None:
    """Weak absolute onboard prior (gauge), gravity tilt, tracker fixes, odometry chain."""
    rot, cen = poses
    eye = np.eye(6)
    sig0 = np.array([p.tilt_sigma_rad, p.tilt_sigma_rad, math.radians(10), 1.0, 1.0, 1.0])
    for i, c in enumerate(caps):
        res = np.concatenate([_log(rot[i] @ c.rot0.T), cen[i] - c.cen0])
        ne.add((i,), eye, res, 1 / sig0**2)
        if c.fix is not None:
            s = (c.fix_sigma or p.fix_sigma_m) / math.sqrt(max(1, c.nfix))
            ne.add((i,), eye[3:], cen[i] - c.fix, np.full(3, 1 / s**2))
        if c.att is not None and c.att_sigma:
            ne.add((i,), eye[:3], _log(rot[i] @ c.att.T), np.full(3, 1 / c.att_sigma**2))
    for i in range(len(caps) - 1):
        a, b = caps[i], caps[i + 1]
        dist = float(np.linalg.norm(b.cen0 - a.cen0))
        sig_p = 0.003 + p.odo_m_per_sqrt_m * math.sqrt(dist)
        sig_y = math.radians(0.05) + p.yaw_rad_per_sqrt_m * math.sqrt(dist)
        er = _log((rot[i + 1] @ rot[i].T) @ (b.rot0 @ a.rot0.T).T)
        res = np.concatenate([er, (cen[i + 1] - cen[i]) - (b.cen0 - a.cen0)])
        w = 1 / np.array([sig_y] * 3 + [sig_p] * 3) ** 2
        ne.add((i, i + 1), np.hstack([-eye, eye]), res, w)


def to_world(obs: list[dict[str, Any]], rot: list[F], cen: list[F]) -> F:
    """All captures' points in the world frame, in capture order."""
    parts = [
        o["points_local"].astype(np.float64) @ r.T + c
        for o, r, c in zip(obs, rot, cen, strict=True)
    ]
    return np.concatenate(parts)
