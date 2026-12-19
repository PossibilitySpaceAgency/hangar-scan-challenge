"""Execute a Spot route. Time full X9 domes, retain only commanded ROI measurements."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np

from hangar.artifacts.scans import ScanPlan, TlsSpec
from hangar.catalog import load_sensors
from hangar.kernel.raycast import MeshScene
from hangar.sim.ground import (
    NOISE,
    Body,
    Models,
    PoseError,
    ScannerNoise,
    World,
    execute,
    obstacles,
)

PRODUCT = "trimble-x9-premium"


class SimStage:
    config_name = "platforms.json"

    def __init__(
        self,
        _public: Path,
        hangar: tuple[np.ndarray, np.ndarray],
        obj: tuple[np.ndarray, np.ndarray] | None,
        seed: int,
        _options: dict,
    ):
        self.seed = seed
        self.scene, self.obj, self.hangar = MeshScene(), MeshScene(), obstacles(*hangar)
        self.scene.add_mesh(*hangar, "map")
        if obj is not None:
            self.scene.add_mesh(*obj, "object")
            self.obj.add_mesh(*obj, "object")
        self.truth: dict[str, Any] = {}

    def execute(self, plan: ScanPlan, obs: Path) -> dict[str, Any]:
        meta = plan.meta
        product = meta.get("scanner_product", PRODUCT)
        row = load_sensors()[product]
        spec = TlsSpec.from_catalog(row)
        noise = (
            NOISE[product]
            if product in NOISE
            else ScannerNoise(
                id=product,
                range_sigma_mm=tuple((r, s * 1000) for r, s in spec.noise_table),
                range_bias_mm=spec.range_accuracy[0] * 1000,
                angular_sigma_arcsec=math.degrees(spec.angle_sigma_rad) * 3600,
                min_range_m=spec.range_min_m,
                max_range_m=spec.range_max_m,
                derate=spec.derate,
            )
        )
        pts = np.asarray(meta["fiducials"])
        survey = np.random.default_rng([self.seed, 99]).normal(0, 0.0005, pts.shape)
        world = World(self.scene, self.obj, self.hangar, pts + survey, np.asarray(meta["normals"]))
        self.truth = execute(
            meta, world, Body(*meta["body"]), Models(noise, PoseError(), self.seed), obs.parent
        )
        poses = {}
        for st, tp in zip(meta["stations"], self.truth["true_poses"], strict=True):
            t = np.eye(4)
            t[:3, :3], t[:3, 3] = tp["rotation"], tp["origin_m"]
            poses[f"{product}/{st['index']}"] = t.tolist()
        self.truth["station_poses"] = poses
        if "station_s" in meta:  # windowed scanner: per-window time model (System's plan)
            scan_s = float(sum(meta["station_s"]))
        elif not poses:  # an empty plan (nothing for the ground robot): Spot stays home
            scan_s = 0.0
        else:
            mode = next(m for m in row["setting"] if m["name"] == meta["mode"])
            scan_s = mode["full_dome_s"] * len(poses)
        elapsed = scan_s + meta["drive_s"] + meta.get("return_s", 0.0)
        route = [float(x) for x in meta.get("route_m", [])]
        per_s = meta.get("station_s") or [scan_s / max(len(poses), 1)] * len(poses)
        t = 0.0
        timeline = []
        for k, st in enumerate(meta["stations"]):
            if route and sum(route) > 0:
                t += meta["drive_s"] * route[k] / sum(route)
            timeline.append({"index": st["index"], "arrive_s": round(t, 1),
                             "scan_s": round(float(per_s[k]), 1),
                             "window_deg": st["window_deg"]})  # fmt: skip
            t += float(per_s[k])
        self.truth["timeline"] = timeline
        self.truth["paths"] = meta.get("paths", [])  # floor paths walked, for the motion record
        self.truth["return_path"] = meta.get("return_path", [])
        charges = int(elapsed // 3600)
        elapsed += charges * 0.85 * 3600
        self.truth["elapsed_s"] = elapsed
        stat = dict(
            instrument_s=elapsed,
            instrument_upper_s=elapsed,
            rays=sum(
                (obs / f"station-{st['index']}" / "range.f32").stat().st_size // 4
                for st in meta["stations"]
            ),
            drive_s=meta["drive_s"],
            full_dome_s=scan_s,
            charges=charges,
        )
        return {"sensors": {product: stat}, "collisions": self.truth["collisions"]}

    def private(self) -> dict[str, Any]:
        return self.truth
