"""Acquisition stage registry: how a platform thread plugs into ``hangar.pipeline``.

A stage is two classes, named here by import path so each process imports only its own side:

System side (runs in the isolated subprocess; may import hangar.system, artifacts, site,
catalog, kernel; never hangar.sim or judge)::

    class SystemStage:
        config_name: str                        # stage config file copied into public/
        def __init__(self, public: Path, hangar: HangarMap, env: Envelope, options: dict): ...
        def plan(self, round_: int, poses: list[PoseEstimate]) -> ScanPlan | None: ...
        def localize(self, obs: Path) -> tuple[list[PoseEstimate], dict[str, str]]: ...

Sim side (runs in the orchestrator; owns truth)::

    class SimStage:
        config_name: str
        def __init__(self, public: Path, hangar: (V, T), obj: (V, T) | None, seed: int,
                     options: dict): ...
        def execute(self, plan: ScanPlan, obs: Path) -> dict: ...   # Sim log, no truth
        def private(self) -> dict: ...                              # truth for the Judge

The loop: for round 0, 1, ...: System plans (None ends the loop), Sim executes into
public/obs, System localizes. Then System fuses every scan with its pose into the PLY.
Observations are ``hsc.scan/1`` folders, poses ``PoseEstimate`` (artifacts/scans.py), so a
drone stage can emit per-scan poses and reuse fusion and the Judge unchanged.
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class StageRef:
    system: str
    sim: str
    default_config: Path
    max_rounds: int = 8
    ground: StageRef | None = None
    """A drone with a ground predecessor uses one joint installation config."""


_GROUND = StageRef(
    "hangar.system.acquire.coordinated:GroundStage",
    "hangar.sim.platforms.ground:SimStage",
    ROOT / "config/stations/ground.json",
    max_rounds=1,
)

STAGES: dict[str, StageRef] = {
    "ground": _GROUND,
    "ground-drone": StageRef(
        "hangar.system.acquire.coordinated:SystemStage",
        "hangar.sim.platforms.drone:SimStage",
        ROOT / "config/stations/ground-drone.json",
        max_rounds=3,
        ground=_GROUND,
    ),
    "fixed-tls": StageRef(
        "hangar.system.acquire.fixed_tls:SystemStage",
        "hangar.sim.scanners.tls:SimStage",
        ROOT / "config/stations/fixed-tls-12.json",
    ),
}


def load(ref: str) -> Any:
    module, name = ref.split(":")
    return getattr(importlib.import_module(module), name)
