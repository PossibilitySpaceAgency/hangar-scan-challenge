"""G1 Spot + Trimble X9 stage. One scanner, one measured pose per stop."""

from __future__ import annotations

import json
import math
from collections.abc import Iterator
from dataclasses import replace
from itertools import accumulate
from pathlib import Path
from typing import Any

import numpy as np

from hangar.artifacts import Envelope
from hangar.artifacts.scans import (
    GroundScan,
    PoseEstimate,
    ScanPlan,
    ScanRequest,
    ScanWindow,
    TlsSpec,
    save_poses,
)
from hangar.catalog import load_sensors
from hangar.site import HangarMap
from hangar.system.acquire.fleet import FleetRule, choose
from hangar.system.fusion import Fuser
from hangar.system.fusion.tiles import MAX_POINTS, Returns, ground_sigma, merge_stages
from hangar.system.ground import (
    PLATFORMS,
    VZ600I_3MM,
    PlanParams,
    Platform,
    Scanner,
    fiducial_layout,
    plan,
    resect,
    scan_directions,
)

PRODUCT = "trimble-x9-premium"
PRODUCTS = {"x9": PRODUCT, "vz600i": "riegl-vz-600i"}
"""Ground section key ``scanner``: x9 (full domes, the G1 default) or vz600i (D32: RIEGL
VZ-600i windows through its ROS 2 scan_pattern, time per stop = 5 s setup + azimuth width x 120 s/360 deg + 5 s)."""


def product(cfg: dict[str, Any]) -> str:
    return PRODUCTS[cfg.get("scanner", "x9")]


def _normals(xyz: np.ndarray, ray: np.ndarray, cols: int, toward: np.ndarray) -> np.ndarray:
    """Estimate surface normals from retained neighbouring returns in the organized scan.

    At an edge, hole or block boundary use the sightline back toward the sensor.
    """
    step = 4
    right = np.searchsorted(ray, ray + step).clip(max=len(ray) - 1)
    above = np.searchsorted(ray, ray + step * cols).clip(max=len(ray) - 1)
    ok = (ray % cols + step < cols) & (ray[right] == ray + step) & (ray[above] == ray + step * cols)
    u, v = xyz[right] - xyz, xyz[above] - xyz
    ok &= (np.linalg.norm(u, axis=1) < 0.1) & (np.linalg.norm(v, axis=1) < 0.1)
    n = np.cross(u, v)
    length = np.linalg.norm(n, axis=1)
    ok &= length > 1e-10
    n[ok] /= length[ok, None]
    n[np.einsum("ij,ij->i", n, toward) < 0] *= -1
    n[~ok] = toward[~ok]
    return n


def _chunks(folder: Path, meta: dict[str, Any]) -> Iterator[tuple[int, np.ndarray]]:
    batch = 500_000
    count = meta["rows"] * meta["cols"]
    path = folder / "range.f32"
    if path.stat().st_size != 4 * count:
        raise ValueError("incomplete X9 scan")
    with path.open("rb") as f:
        for start in range(0, count, batch):
            yield start, np.fromfile(f, dtype="<f4", count=min(batch, count - start)).astype(float)


def _quotas(weights: list[int], budget: int) -> list[int]:
    """Integer apportionment with no drift or priority for early stops."""
    total = sum(weights)
    if not total:
        return []
    cuts = [0, *(budget * n // total for n in accumulate(weights))]
    return [b - a for a, b in zip(cuts[:-1], cuts[1:], strict=True)]


def _sample(n: int, count: int, rng: np.random.Generator) -> np.ndarray:
    """One observed index per equal-width stratum, without replacement."""
    edges = np.arange(count + 1, dtype=np.int64) * n // count
    return rng.integers(edges[:-1], edges[1:])


class SystemStage:
    config_name = "platforms.json"

    def __init__(self, public: Path, hangar: HangarMap, env: Envelope, _options: dict):
        self.pub, self.hangar, self.env = public, hangar, env
        full = json.loads((public / self.config_name).read_text())
        self.cfg = full["ground"]
        self.drone: dict[str, Any] = full.get("drone", {})
        self.sampling: dict[str, Any] = {}
        self.product = product(self.cfg)
        self.spec = TlsSpec.from_catalog(load_sensors()[self.product])

    def plan(self, round_: int, _poses: list[PoseEstimate]) -> ScanPlan | None:
        if round_:
            return None
        targets = json.loads((self.pub / "scan_targets.json").read_text())
        if targets["schema"] != "hsc.scan_targets/1":
            raise ValueError("expected scan targets v1")
        step = self.cfg["step_mrad"] / 1000
        mode, scanner = self._scanner(step)
        budget = self.cfg.get("budget_min")
        drones = int(self.drone.get("count", 1)) if self.drone else 0
        params = PlanParams(
            max_stations=self.cfg["max_stations"],
            access="ground" if drones else "all",
            clearance_m=targets["keep_out"]["margin_m"],
            budget_s=None if budget is None else 60.0 * float(budget),
            fill=self.cfg.get("fill", False) is True,
            quality_max=float(self.cfg.get("fill_quality_max", 1.0)),
        )
        plat = PLATFORMS["G1"]
        if drones and self.cfg.get("fleet", {}).get("auto", False):
            chosen = self._fleet(plat, scanner, params, drones)
            if chosen is None:
                return None
            params = chosen
        mission = plan(self.hangar, self.env, plat, scanner, params)
        residual = dict(
            schema="hsc.coverage-residual/0-experimental",
            platform=plat.id,
            columns=["x", "y", "z", "nx", "ny", "nz", "ground_owned", "ground_dense"],
            faces=mission.residual,
            est_s=mission.est_s,
        )
        (self.pub / "residual.json").write_text(json.dumps(residual) + "\n")
        if not mission.stations:  # nothing for Spot to see (e.g. no candidate cells): stay home
            save_poses(self.pub / "poses.json", [], {})  # the drone stage's handoff
            return None
        meta = mission.to_dict()
        centres, normals = fiducial_layout()
        meta.update(
            fiducials=centres.tolist(),
            normals=normals.tolist(),
            mode=mode,
            body=[plat.body_radius_m, plat.body_height_m, plat.mast_radius_m],
            drive_s=sum(mission.route_m) / plat.drive_mps,
            return_s=mission.return_m / plat.drive_mps,
            scanner_product=self.product,
        )
        windows = []
        station_s = []
        for station in meta["stations"]:
            if self.product != PRODUCT:  # windowed: the planner's timing model per window
                station_s.append(scanner.window_s(tuple(station["window_deg"])) + scanner.setup_s)
            a, b, c, d = map(math.radians, station["window_deg"])
            c, d = max(c, self.spec.el_min_rad), min(d, self.spec.el_max_rad)
            if c >= d:
                raise ValueError("station outside scanner elevation span")
            station["window_deg"] = list(map(math.degrees, (a, b, c, d)))
            windows.append(ScanWindow(a, b, c, d, step, mode))
        if station_s:
            meta["station_s"] = station_s
        req = ScanRequest(self.product, self.product, tuple(windows), True)
        return ScanPlan("ground", (req,), meta)

    def _scanner(self, step: float) -> tuple[str, Scanner]:
        """Scan mode name and the planner's timing model for the configured product."""
        if self.product == PRODUCT:
            mode = next((k for k, v in self.spec.settings.items() if math.isclose(v, step)), None)
            if mode is None:
                raise ValueError("unsupported X9 angular step")
            return mode, Scanner(PRODUCT, step, self.spec.point_rate_hz, 0, self.spec.range_max_m)
        if not math.isclose(step, VZ600I_3MM.step_rad):
            raise ValueError("VZ-600i model is timed at 0.3 mrad only")
        return "window-0.3mrad", replace(VZ600I_3MM, id=self.product)

    def _fleet(
        self, plat: Platform, scanner: Scanner, params: PlanParams, drones: int
    ) -> PlanParams | None:
        """Choose the robots for this volume (fleet.py), write ground/fleet.json for the drone
        stage, and return Spot's plan parameters, or None when Spot stays home."""
        rule = FleetRule.from_cfg(self.cfg["fleet"])
        fleet = choose(self.hangar, self.env, (plat, scanner, params), drones, rule)
        (self.pub / "fleet.json").write_text(json.dumps(fleet, indent=1) + "\n")
        if not fleet["ground"]:
            save_poses(self.pub / "poses.json", [], {})  # the drone stage's handoff
            return None
        params = replace(params, access=fleet["ground_access"])
        if self.cfg.get("fill") == "solo" and (not fleet["drones"] or fleet.get("ground_solo")):
            params = replace(params, fill=True)  # Spot alone: fill its box
        return params

    def localize(self, obs: Path) -> tuple[list[PoseEstimate], dict[str, str]]:
        surveyed, _ = fiducial_layout()
        estimates = []
        rejected = {}
        for folder in sorted(obs.glob("station-*")):
            k = int(folder.name.split("-")[1])
            with np.load(folder / "targets.npz") as t:
                pose, why = resect(t["ids"], t["local"], surveyed)
            if pose is None:
                rejected[f"{self.product}/{k}"] = why
                continue
            matrix = np.eye(4)
            matrix[:3, :3], matrix[:3, 3] = pose.rotation, pose.origin
            quality = dict(
                fit_rms_sigma=pose.fit_rms_sigma,
                check_max_sigma=pose.check_max_sigma,
                targets=pose.targets,
            )
            estimates.append(
                PoseEstimate(
                    self.product, tuple(map(tuple, matrix.tolist())), "wall resection", quality, k
                )
            )
        return estimates, rejected

    def _blocks(
        self, poses: list[PoseEstimate]
    ) -> Iterator[tuple[PoseEstimate, dict[str, Any], int, np.ndarray]]:
        for p in poses:
            if p.sensor_id != self.product or p.scan is None:
                raise ValueError("expected a resected ground scanner stop")
            folder = self.pub / "obs" / f"station-{p.scan}"
            scan = GroundScan.load(folder)
            if scan.scanner != self.product:
                raise ValueError("unexpected ground scanner")
            meta = scan.metadata()
            for s, r in _chunks(folder, meta):
                yield p, meta, s, r

    def returns(self, poses: list[PoseEstimate], budget: int | None = None) -> Iterator[Returns]:
        """Foreground returns, sampled to at most ``budget`` points (default the PLY cap). A
        joint fuse passes the cap less the drone's raw returns, so it merges at the first voxel."""
        budget = MAX_POINTS if budget is None else budget
        fuser = Fuser(self.hangar, self.env)
        spec = self.spec
        sigma = (
            spec.derate * spec.range_accuracy[0],
            math.sqrt(2) * spec.derate * spec.angle_sigma_rad,
        )

        # Estimate foreground occupancy using one ray per 128-ray stratum.
        # A nonzero floor protects sparse windows missed by the pilot.
        rng = np.random.default_rng(7)
        weights = []
        rays = 0
        for p, meta, s, r in self._blocks(poses):
            rays += len(r)
            probe = _sample(len(r), math.ceil(len(r) / 128), rng)
            probe = probe[np.isfinite(r[probe])]
            hits = 0
            if len(probe):
                d = scan_directions(meta, s, s + len(r), probe)
                _, idx = fuser.points(p.matrix, d, r[probe], sigma)
                hits = len(idx)
            weights.append(128 * (hits + 1))
        bounded = rays > budget
        quotas = _quotas(weights, budget) if bounded else [budget] * len(weights)
        self.sampling.update(
            pilot_stride=128, estimated_returns=sum(weights), bounded=bounded, budget=budget
        )
        for (p, meta, s, r), weight, limit in zip(
            self._blocks(poses), weights, quotas, strict=True
        ):
            assert p.scan is not None
            valid = np.flatnonzero(np.isfinite(r))
            if not len(valid) or not limit:
                continue
            if limit * 5 < weight * 4:
                # Oversample by 25% before the exact map and envelope checks.
                valid = valid[
                    _sample(len(valid), math.ceil(len(valid) * limit * 1.25 / weight), rng)
                ]
            d = scan_directions(meta, s, s + len(r), valid)
            xyz, idx = fuser.points(p.matrix, d, r[valid], sigma)
            if not len(idx):
                continue
            if len(idx) > limit:
                keep = _sample(len(idx), limit, rng)
                xyz, idx = xyz[keep], idx[keep]
            err = ground_sigma(spec, r[valid[idx]], p.quality["fit_rms_sigma"])
            ray = s + valid[idx]
            normals = _normals(xyz, ray, meta["cols"], -d[idx] @ p.matrix[:3, :3].T)
            yield Returns(xyz, err, normals, 0, 0, p.scan, ray)

    def fuse(self, poses: list[PoseEstimate], result: Path) -> dict[str, Any]:
        return merge_stages(
            self.returns(poses),
            [f"ground:{self.product}"],
            result,
            registration={"ground_sampling": self.sampling},
        )
