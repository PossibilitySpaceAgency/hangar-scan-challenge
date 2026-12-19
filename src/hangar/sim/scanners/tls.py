"""Commercial terrestrial laser scanner on a fixed station. Sim side: reads the object.

Truth this module owns and never writes where System reads: the installed station poses
(nominal + install error, Rule 8), the true target centres (surveyed + survey error) and the
scene with the object. Observations carry only what the instrument reports: ranges on its
own angular grid, and target centres in its own frame.

Noise model (per scan, from the catalog row through ``TlsSpec``, derated):
- range = true range + per-scan bias * sqrt(accuracy^2 - noise^2) + noise * N(0, 1)
- the beam leaves at the grid direction plus angle-accuracy jitter per point and axis
- no return below range_min, beyond range_max, or at incidence beyond MAX_INCIDENCE_DEG
Not modelled: mixed pixels at silhouette edges, beam footprint, intensity-dependent noise.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from hangar.artifacts.scans import (
    TARGET_RANGE_M,
    ScanPlan,
    ScanRecord,
    ScanWindow,
    StationLayout,
    TlsSpec,
)
from hangar.catalog import load_sensors
from hangar.kernel.raycast import MeshScene

BATCH = 2_000_000
MAX_INCIDENCE_DEG = 85.0
"""Assumption: no usable return beyond this incidence angle on a matte surface."""
TARGET_CENTRE_SIGMA_M = 0.0005
"""Assumption: 1-sigma target-centre fit at short range, per axis, before angle error."""
COLLISION_CLEARANCE_M = 0.3


@dataclass(frozen=True)
class InstallError:
    """Assumed 1-sigma setup error of a fixed station against its design position."""

    position_m: float = 0.03
    tilt_rad: float = float(np.deg2rad(0.05))
    yaw_rad: float = float(np.deg2rad(2.0))


def _rng(seed: int, *key: object) -> np.random.Generator:
    h = hashlib.sha256(":".join(map(str, (seed, *key))).encode()).digest()
    return np.random.default_rng(int.from_bytes(h[:8], "little"))


def _rot(rx: float, ry: float, rz: float) -> NDArray[np.float64]:
    cx, sx, cy, sy, cz, sz = np.cos(rx), np.sin(rx), np.cos(ry), np.sin(ry), np.cos(rz), np.sin(rz)
    x = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    y = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    z = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return z @ y @ x


@dataclass
class FixedTlsWorld:
    """The simulated installation: scene, true station poses and true target centres."""

    scene: MeshScene
    layout: StationLayout
    specs: dict[str, TlsSpec]
    seed: int
    install_error: InstallError = field(default_factory=InstallError)
    object_scene: MeshScene | None = None
    """Object alone, for the collision check. None for an empty-hangar run."""

    def __post_init__(self) -> None:
        e = self.install_error
        self.poses: dict[str, NDArray[np.float64]] = {}
        for s in self.layout.stations:
            g = _rng(self.seed, "install", s.id)
            t = np.eye(4)
            tx, ty = g.normal(0, e.tilt_rad, 2)
            dr = _rot(float(tx), float(ty), float(g.normal(0, e.yaw_rad)))
            t[:3, :3] = dr @ s.nominal_rotation()
            t[:3, 3] = np.asarray(s.position_m) + g.normal(0, e.position_m, 3)
            self.poses[s.id] = t
        g = _rng(self.seed, "survey")
        surveyed = np.asarray(self.layout.targets_m, dtype=np.float64)
        self.targets = surveyed + g.normal(0, self.layout.survey_sigma_m, surveyed.shape)
        self.collisions: list[dict[str, Any]] = []
        if self.object_scene is not None:
            for sid, t in self.poses.items():
                d = float(self.object_scene.distance(t[:3, 3])[0])
                if d < COLLISION_CLEARANCE_M:
                    self.collisions.append(
                        {"between": [sid, "object"], "clearance_m": round(d, 3), "phase": "setup"}
                    )

    # --- targets --------------------------------------------------------------------------

    def measure_targets(self, sid: str) -> tuple[NDArray[np.int64], NDArray[np.float64]]:
        spec = self.specs[sid]
        t = self.poses[sid]
        delta = self.targets - t[:3, 3]
        r = np.linalg.norm(delta, axis=1)
        u = delta / r[:, None]
        local = delta @ t[:3, :3]
        el = np.arcsin(np.clip(local[:, 2] / r, -1, 1))
        hit = self.scene.cast(np.broadcast_to(t[:3, 3], u.shape), u).t
        ok = (
            (r <= TARGET_RANGE_M)
            & (r >= spec.range_min_m)
            & (el >= spec.el_min_rad)
            & (el <= spec.el_max_rad)
            & (hit >= r - 0.02)
        )
        g = _rng(self.seed, "targets", sid)
        sigma = np.hypot(TARGET_CENTRE_SIGMA_M, spec.derate * spec.angle_sigma_rad * r[ok])
        noisy = local[ok] + g.normal(0, 1, (int(ok.sum()), 3)) * sigma[:, None]
        return np.flatnonzero(ok), noisy

    # --- area scans -----------------------------------------------------------------------

    def scan(self, sid: str, window: ScanWindow, k: int, out: Path) -> ScanRecord:
        spec = self.specs[sid]
        t = self.poses[sid]
        g = _rng(self.seed, "scan", sid, k)
        bias = g.normal()
        out.mkdir(parents=True, exist_ok=False)
        n = window.count
        cos_max = np.cos(np.deg2rad(MAX_INCIDENCE_DEG))
        jitter = spec.derate * spec.angle_sigma_rad
        with (out / "range.f32").open("xb") as f:
            for a in range(0, n, BATCH):
                b = min(n, a + BATCH)
                d = window.directions(a, b).astype(np.float64)
                # True beam: grid direction plus angle error about two orthogonal axes.
                d = d + g.normal(0, jitter, d.shape)
                d /= np.linalg.norm(d, axis=1)[:, None]
                world = d @ t[:3, :3].T
                hits = self.scene.cast(np.broadcast_to(t[:3, 3], world.shape), world)
                r = hits.t
                inc = np.abs(np.einsum("ij,ij->i", hits.normal, world))
                acc, noise = spec.accuracy_m(r), spec.noise_sigma_m(r)
                with np.errstate(invalid="ignore"):
                    r = (
                        r
                        + bias * np.sqrt(np.maximum(acc**2 - noise**2, 0))
                        + noise * g.normal(size=len(r))
                    )
                    bad = (
                        ~np.isfinite(r)
                        | (r < spec.range_min_m)
                        | (r > spec.range_max_m)
                        | (inc < cos_max)
                    )
                r[bad] = np.nan
                r.astype("<f4").tofile(f)
        s0, s50 = (float(spec.point_sigma_m(np.array([x]))[0]) for x in (0.0, 50.0))
        rec = ScanRecord(
            sid,
            spec.product,
            k,
            window,
            n,
            round(n / spec.point_rate_hz + spec.window_overhead_s, 2),
            (s0, (s50 - s0) / 50.0),
        )
        rec.save(out)
        return rec


def execute(world: FixedTlsWorld, plan: ScanPlan, obs: Path) -> dict[str, Any]:
    """Run every request of the plan. Returns the Sim log (timings, collisions): no truth."""
    obs.mkdir(parents=True, exist_ok=True)
    log: dict[str, Any] = {"acquisition": plan.acquisition, "sensors": {}}
    for req in plan.requests:
        d = obs / req.sensor_id
        d.mkdir(exist_ok=True)
        spec = world.specs[req.sensor_id]
        entry = log["sensors"].setdefault(
            req.sensor_id, {"instrument_s": 0.0, "instrument_upper_s": 0.0, "scans": 0}
        )
        if req.measure_targets:
            ids, local = world.measure_targets(req.sensor_id)
            np.savez(d / "targets.npz", ids=ids, local=local)
            entry["instrument_s"] += spec.target_s * len(ids)
            entry["instrument_upper_s"] = entry.get(
                "instrument_upper_s", 0.0
            ) + spec.target_s * len(ids)
            entry["targets"] = len(ids)
        start = len(list(d.glob("scan-*")))
        t0 = time.time()
        for k, w in enumerate(req.windows, start=start):
            rec = world.scan(req.sensor_id, w, k, d / f"scan-{k:03d}")
            entry["instrument_s"] += rec.duration_s
            # Upper bound: the vertical mirror sweeps a full turn per column, so only
            # window-height / 360 deg of the pulses land in the window (area-scan mechanics
            # are not published).
            cols = w.shape[1]
            full = cols * (2 * np.pi / w.step_rad) / spec.point_rate_hz + spec.window_overhead_s
            entry["instrument_upper_s"] = entry.get("instrument_upper_s", 0.0) + round(full, 2)
            entry["scans"] += 1
            entry["rays"] = entry.get("rays", 0) + rec.count
        entry["sim_wall_s"] = round(entry.get("sim_wall_s", 0) + time.time() - t0, 1)
    log["collisions"] = world.collisions
    return log


def private_truth(world: FixedTlsWorld) -> dict[str, Any]:
    return {
        "note": "Sim and Judge only. System never reads this file.",
        "station_poses": {k: v.tolist() for k, v in world.poses.items()},
        "targets_true_m": world.targets.tolist(),
        "seed": world.seed,
    }


def write_json(path: Path, d: dict[str, Any]) -> None:
    path.write_text(json.dumps(d, indent=1) + "\n")


def specs_for(layout: StationLayout) -> dict[str, TlsSpec]:
    rows = load_sensors()
    return {s.id: TlsSpec.from_catalog(rows[s.product]) for s in layout.stations}


class SimStage:
    """Sim side of the fixed-TLS acquisition stage, as ``hangar.pipeline`` drives it."""

    config_name = "stations.json"

    def __init__(
        self, public: Path, hangar: tuple[NDArray[Any], NDArray[Any]],
        obj: tuple[NDArray[Any], NDArray[Any]] | None,
        seed: int, options: dict[str, Any],
    ) -> None:  # fmt: skip
        layout = StationLayout.load(public / self.config_name)
        scene, obj_scene = MeshScene(), None
        scene.add_mesh(hangar[0], hangar[1], "hangar")
        if obj is not None:
            scene.add_mesh(obj[0], obj[1], "object")
            obj_scene = MeshScene()
            obj_scene.add_mesh(obj[0], obj[1], "object")
        self.world = FixedTlsWorld(
            scene, layout, specs_for(layout), seed,
            InstallError(**options.get("install_error", {})), obj_scene,
        )  # fmt: skip

    def execute(self, plan: ScanPlan, obs: Path) -> dict[str, Any]:
        return execute(self.world, plan, obs)

    def private(self) -> dict[str, Any]:
        return private_truth(self.world)
