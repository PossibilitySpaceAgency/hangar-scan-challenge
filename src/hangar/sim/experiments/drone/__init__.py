"""Drone-scan experiment, truth side. See README.md."""

from hangar.sim.experiments.drone.profiles import (
    AIRFRAMES,
    M400,
    MID360,
    MOTIONCAM_M,
    SCANNERS,
    SPIRIT,
    TOTAL_STATIONS,
    TOTAL_STATIONS_HIGH,
    load_config,
)
from hangar.sim.experiments.drone.world import DroneSim, Leg, Mission, look_rotation, rot_small

__all__ = [
    "AIRFRAMES",
    "M400",
    "SPIRIT",
    "MID360",
    "MOTIONCAM_M",
    "SCANNERS",
    "TOTAL_STATIONS",
    "TOTAL_STATIONS_HIGH",
    "load_config",
    "DroneSim",
    "Leg",
    "Mission",
    "look_rotation",
    "rot_small",
]
