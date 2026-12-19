"""Execute a ground-mobile scan plan in the simulated hangar. Sim side: may read the object.

For each station the platform drives the planned floor path, stops with a realistic pose
error (localisation, mast twist), and the scanner measures (1) the wall fiducials it can see
and (2) the commanded az/el window at the commanded angular step, with range and angular
noise derated from the datasheet. The platform body and mast are checked against the object
and the map along every path and at every station; hits are logged, never silently passed.
Only the observation folders cross to System. True poses, collisions and timing go to
private.json for the Judge.
"""

from __future__ import annotations

import hashlib
import itertools
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from hangar.artifacts.scans import GroundScan
from hangar.kernel.raycast import MeshScene

BATCH = 2_000_000


@dataclass(frozen=True)
class ScannerNoise:
    """Derated noise for a phase-based TLS (defaults: Leica RTC360 datasheet x 1.25)."""

    id: str = "leica-rtc360"
    range_sigma_mm: tuple[tuple[float, float], ...] = ((10.0, 0.4), (20.0, 0.5), (40.0, 0.7))
    range_bias_mm: float = 1.0
    """Per-setup range offset, 1 sigma."""
    angular_sigma_arcsec: float = 18.0
    derate: float = 1.25
    min_range_m: float = 0.5
    max_range_m: float = 130.0
    target_range_m: float = 60.0
    target_sigma_mm_at_50m: float = 2.0
    """Fitted target-centre noise, scaled linearly with range (ScanStation P50 datasheet:
    target acquisition 2 mm std dev at 50 m; assumed to carry over to the RTC360)."""
    target_sigma_floor_mm: float = 0.5
    target_min_cos: float = 0.3


VZ600I_NOISE = ScannerNoise(
    id="riegl-vz-600i",
    range_sigma_mm=((10.0, 1.5), (25.0, 1.5), (100.0, 2.0)),
    range_bias_mm=3.0,
    angular_sigma_arcsec=10.0,
    max_range_m=100.0,
)
"""RIEGL VZ-600i datasheet p.7: precision 1.5 mm at 25 m and 2.0 mm at 100 m (held flat below
25 m, assumed; linear between), accuracy 3 mm 1 sigma to 50 m (used as the per-setup range bias,
as the RTC360 default uses its accuracy figure; conservative, since accuracy includes the 1.5 mm
precision), 10 arcsec per axis. Same 1.25 derate. The range bias also shifts the scanned wall
targets along their rays (AC-4, agents/research/accuracy)."""

NOISE = {"leica-rtc360": ScannerNoise(), "riegl-vz-600i": VZ600I_NOISE}


@dataclass(frozen=True)
class PoseError:
    """How far the platform really is from where it was sent (1 sigma unless stated)."""

    xy_m: float = 0.05
    z_m: float = 0.01
    yaw_deg: float = 1.0
    mast_twist_deg: float = 1.0
    """Uniform +- this for a raised mast (Will-Burt quotes +-0.5 to 1 deg)."""
    tilt_arcsec: float = 3.0
    """Residual after the scanner's own compensator."""


@dataclass(frozen=True)
class Body:
    radius_m: float
    height_m: float
    mast_radius_m: float
    overhead: bool = False


@dataclass(frozen=True)
class World:
    """The true scene as Sim sees it."""

    scene: MeshScene
    """Map plus object, for ray casting."""
    obj: MeshScene
    hangar: MeshScene
    """Collision geometry from obstacles(), excluding the supporting floor."""
    fid_pts: NDArray[np.float64]
    """True fiducial centres (surveyed values plus survey error)."""
    fid_nrm: NDArray[np.float64]


@dataclass(frozen=True)
class Models:
    noise: ScannerNoise
    err: PoseError
    seed: int


def _rng(seed: int, *key: Any) -> np.random.Generator:
    h = hashlib.sha256(":".join(map(str, (seed, *key))).encode()).digest()
    return np.random.default_rng(int.from_bytes(h[:8], "little"))


def _rot(yaw: float, pitch: float, roll: float) -> NDArray[np.float64]:
    cy, sy, cp, sp, cr, sr = (math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch),
                              math.cos(roll), math.sin(roll))  # fmt: skip
    rz = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
    ry = np.array([[cp, 0, sp], [0, 1, 0], [-sp, 0, cp]])
    rx = np.array([[1, 0, 0], [0, cr, -sr], [0, sr, cr]])
    return rz @ ry @ rx


def true_pose(
    xyz: tuple[float, float, float], body: Body, err: PoseError, seed: int, k: int
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    g = _rng(seed, "pose", k)
    t = np.array(xyz) + np.array([*g.normal(0, err.xy_m, 2), g.normal(0, err.z_m)])
    yaw = math.radians(g.normal(0, err.yaw_deg))
    if xyz[2] > body.height_m + 0.3 and not body.overhead:
        yaw += math.radians(g.uniform(-err.mast_twist_deg, err.mast_twist_deg))
    tilt = math.radians(err.tilt_arcsec / 3600)
    return _rot(yaw, g.normal(0, tilt), g.normal(0, tilt)), t


def obstacles(vertices: np.ndarray, triangles: np.ndarray) -> MeshScene:
    """Remove supporting floor triangles only. A low step still blocks the body."""
    scene = MeshScene()
    raised = triangles[np.max(vertices[triangles, 2], axis=1) > 1e-5]
    if len(raised):
        scene.add_mesh(vertices, raised, "hangar")
    return scene


def _sweep_axes(
    body: Body, path: list[tuple[float, float]], head: tuple[float, float, float]
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Sample points on the body axis along the path and on the raised mast at the station."""
    pts = []
    for a, b in itertools.pairwise(path):
        n = max(1, int(math.dist(a, b) / 0.25))
        pts += [(a[0] + s * (b[0] - a[0]), a[1] + s * (b[1] - a[1])) for s in np.arange(n) / n]
    pts.append(head[:2])
    zs = np.array([head[2]]) if body.overhead else np.arange(0.15, body.height_m + 0.01, 0.2)
    axis = np.array([(x, y, z) for x, y in pts for z in zs])
    mast = np.zeros((0, 3))
    if not body.overhead and head[2] > body.height_m:
        mast = np.array(
            [(head[0], head[1], z) for z in np.arange(body.height_m, head[2] + 0.01, 0.2)]
        )
    return axis, mast


def _collisions(
    world: World, body: Body, path: list[tuple[float, float]], head: tuple[float, float, float],
    k: int,
) -> list[dict[str, Any]]:  # fmt: skip
    """Body axis along the path and mast axis at the station against the object and the map."""
    axis, mast = _sweep_axes(body, path, head)
    log: list[dict[str, Any]] = []
    for name, scene in (("object", world.obj), ("hangar", world.hangar)):
        for part, pts, r in (("body", axis, body.radius_m), ("mast", mast, body.mast_radius_m)):
            q = pts
            if not len(q):
                continue
            d = scene.distance(q)
            if (d < r).any():
                j = int(np.argmin(d))
                log.append(dict(station=k, part=part, against=name, at=q[j].tolist(),
                                penetration_m=float(r - d[j]), samples=int((d < r).sum())))  # fmt: skip
    return log


def _targets(
    world: World, noise: ScannerNoise, pose: tuple[NDArray[np.float64], NDArray[np.float64]],
    g: np.random.Generator,
) -> tuple[NDArray[np.int64], NDArray[np.float64]]:  # fmt: skip
    """Fitted centres (scanner frame) of the fiducials that are visible, in range and facing."""
    rot, t = pose
    d = world.fid_pts - t
    r = np.linalg.norm(d, axis=1)
    u = d / r[:, None]
    facing = -(u * world.fid_nrm).sum(1) > noise.target_min_cos
    cand = np.flatnonzero(facing & (r < noise.target_range_m))
    hits = world.scene.cast(np.broadcast_to(t, (len(cand), 3)), u[cand])
    vis = cand[hits.t >= r[cand] - 0.02]
    local = (world.fid_pts[vis] - t) @ rot
    sig = np.maximum(noise.target_sigma_floor_mm, noise.target_sigma_mm_at_50m * r[vis] / 50)
    local += g.normal(0, 1, local.shape) * (sig / 1000 * noise.derate)[:, None]
    return vis.astype(np.int64), local


def _scan(
    world: World, noise: ScannerNoise, pose: tuple[NDArray[np.float64], NDArray[np.float64]],
    meta: dict[str, Any], g: np.random.Generator, path: Path,
) -> float:  # fmt: skip
    """Cast the commanded window from the true pose and write noisy ranges (NaN = no return).
    Returns this setup's range bias (m), which also applies to the targets it scans."""
    rot, t = pose
    lo, _, el_lo, _ = (math.radians(a) for a in meta["window_deg"])
    step, cols, n = meta["step_rad"], meta["cols"], meta["rows"] * meta["cols"]
    ang = math.radians(noise.angular_sigma_arcsec / 3600) * noise.derate
    rs = np.array(noise.range_sigma_mm)
    bias = g.normal(0, noise.range_bias_mm / 1000)
    with path.open("wb") as f:
        for s in range(0, n, BATCH):
            i = np.arange(s, min(n, s + BATCH))
            az = lo + (i % cols + 0.5) * step + g.normal(0, ang, len(i))
            el = el_lo + (i // cols + 0.5) * step + g.normal(0, ang, len(i))
            ce = np.cos(el)
            dl = np.column_stack((ce * np.cos(az), ce * np.sin(az), np.sin(el)))
            h = world.scene.cast(np.broadcast_to(t, (len(i), 3)), dl @ rot.T)
            sigma = np.interp(h.t, rs[:, 0], rs[:, 1]) / 1000 * noise.derate
            rr = h.t + bias + sigma * g.standard_normal(len(i))
            rr[~np.isfinite(h.t) | (h.t < noise.min_range_m) | (h.t > noise.max_range_m)] = np.nan
            rr.astype("<f4").tofile(f)
    return bias


def execute(
    plan: dict[str, Any], world: World, body: Body, models: Models, out: Path
) -> dict[str, Any]:
    """Write obs/station-k/{scan.json,range.f32,targets.npz}; return private truth."""
    obs = out / "obs"
    obs.mkdir(parents=True, exist_ok=True)
    poses = []
    biases: list[float] = []
    collisions: list[dict[str, Any]] = []
    step = plan["step_rad"]
    for st, path in zip(plan["stations"], plan["paths"], strict=True):
        k = st["index"]
        pose = true_pose(tuple(st["xyz"]), body, models.err, models.seed, k)
        poses.append(dict(rotation=pose[0].tolist(), origin_m=pose[1].tolist()))
        collisions += _collisions(world, body, path, tuple(st["xyz"]), k)
        g = _rng(models.seed, "scan", k)
        folder = obs / f"station-{k}"
        folder.mkdir()
        ids, local = _targets(world, models.noise, pose, g)
        scan = GroundScan(k, tuple(st["window_deg"]), step, models.noise.id)
        bias = _scan(world, models.noise, pose, scan.metadata(), g, folder / "range.f32")
        # The same rangefinder measures the targets: shift each along its ray by the bias.
        local = local + bias * local / np.linalg.norm(local, axis=1, keepdims=True)
        np.savez(folder / "targets.npz", ids=ids, local=local)
        scan.save(folder)
        biases.append(bias)
    back = [tuple(q) for q in plan.get("return_path") or []]
    if len(back) > 1:  # the walk home: body sweep only (mast stowed), logged as station "return"
        hits = _collisions(world, body, back, (*back[-1], 0.0), len(plan["stations"]))
        collisions += [dict(h, station="return") for h in hits]
    return dict(true_poses=poses, collisions=collisions, noise=asdict(models.noise),
                pose_error=asdict(models.err), seed=models.seed,
                range_bias_m=biases)  # fmt: skip
