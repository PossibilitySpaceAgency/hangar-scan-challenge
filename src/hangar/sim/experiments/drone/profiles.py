"""Sensor, drone and tracker profiles for the drone-scan experiment (metres, seconds, radians).

Every number carries its grade: spec (datasheet), vendor (web page), derived, or assumption.
Sources are in docs/drone-scan.md § Hardware. Sim reads these; System reads only the fields a
real operator would know (nominal FoV, working range, stated noise), never a realised error.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray

F = NDArray[np.float64]


@dataclass(frozen=True)
class AreaScanner:
    """A pinhole-like 3D camera: one depth image per capture, rays on a regular angular grid."""

    id: str
    fov_h_rad: float
    fov_v_rad: float
    range_min_m: float
    range_opt_m: float
    range_max_m: float
    step_rad: float
    """Simulated ray spacing. Coarser than the native pixel pitch to bound compute; it must
    stay below ~1.5 mm on the surface so the 3 mm coverage test measures registration, not
    decimation."""
    noise_m: float
    """1-sigma range noise at range_opt_m, scaled with range squared (triangulation)."""
    scale_sigma: float
    """1-sigma per-capture range scale error (dimension trueness), a common-mode error."""
    max_incidence_rad: float
    """Returns beyond this incidence angle are dropped (no usable pattern contrast)."""


@dataclass(frozen=True)
class SpinLidar:
    """A 360-degree lidar, inverted under the drone so it sees downwards."""

    id: str
    elev_min_rad: float
    elev_max_rad: float
    step_rad: float
    range_min_m: float
    range_max_m: float
    noise_m: float


@dataclass(frozen=True)
class Drone:
    id: str
    radius_m: float
    """Collision sphere about the airframe centre (props included)."""
    boom_m: float
    """Scanner origin sits boom_m from the airframe centre along the look direction."""
    speed_mps: float
    capture_s: float
    """Hover, settle and capture per structured-light shot."""
    endurance_s: float
    swap_s: float
    hover_sigma_m: float
    att_sigma_rad: float
    drift_m_per_sqrt_m: float
    """Onboard (visual-inertial or lidar-inertial) position random walk per sqrt(metre flown)."""
    yaw_drift_rad_per_sqrt_m: float
    accel_mps2: float = 1.0
    """Acceleration and braking, used for a trapezoidal velocity profile on every segment."""
    hover_sigma_v_m: float = 0.033
    """Vertical hover error, 1 sigma (hover_sigma_m is horizontal)."""
    avoid_range_m: float | None = None
    """D30 onboard obstacle avoidance: detection range for an obstacle ahead (None: no
    avoidance, contacts happen and are logged). The drone brakes and holds when an obstacle
    would come inside the airframe sphere; stopping takes v^2/(2a) + v * avoid_latency_s."""
    avoid_latency_s: float = 0.2


@dataclass(frozen=True)
class Tracker:
    """A fixed robotic total station tracking a 360-degree prism on the drone (position only)."""

    id: str
    position_m: tuple[float, float, float]
    sigma_m: float
    range_max_m: float


# Photoneo MotionCam-3D Color M (Red): FoV from the 0.448 x 0.338 m footprint at 0.497 m (spec,
# p.1); working range 0.497-0.939 m, sweet spot 0.653 m (spec). Noise: the datasheet's 0.04 mm
# temporal figure is lab-grade; we use 0.3 mm (assumption: local planarity 0.24 mm dynamic, max,
# derated for vibration and hangar light). Scale: 1.6 permille relative distance accuracy,
# dynamic mode, 68th percentile (spec) -> sigma 0.16 %.
MOTIONCAM_M = AreaScanner(
    id="photoneo-motioncam3d-color-m-red",
    fov_h_rad=2 * math.atan(0.224 / 0.497),
    fov_v_rad=2 * math.atan(0.169 / 0.497),
    range_min_m=0.497,
    range_opt_m=0.653,
    range_max_m=0.939,
    step_rad=0.0018,
    noise_m=0.0003,
    scale_sigma=0.0016,
    max_incidence_rad=math.radians(70),
)

# Photoneo MotionCam-3D M+ (drone-platform thread, 2026-12-17): range 0.630-1.574 m, sweet spot
# 0.900 m, 793 x 558 mm at the sweet spot (spec, datasheet 11/2020 p.2); 1.05 kg (vendor page).
# Calibration accuracy 0.60 mm dynamic (spec): noise 0.4 mm at the sweet spot (assumption, derated
# like the M). Scale as the M (assumption). Step keeps <= 1.5 mm on the surface at 0.9 m.
MOTIONCAM_MPLUS = AreaScanner(
    id="photoneo-motioncam3d-m-plus",
    fov_h_rad=2 * math.atan(0.3965 / 0.900),
    fov_v_rad=2 * math.atan(0.279 / 0.900),
    range_min_m=0.630,
    range_opt_m=0.900,
    range_max_m=1.574,
    step_rad=0.0016,
    noise_m=0.0004,
    scale_sigma=0.0016,
    max_incidence_rad=math.radians(70),
)

# Photoneo MotionCam-3D L: range 0.778-3.034 m, sweet spot 1.252 m, 1027 x 836 mm at the sweet
# spot, 1-sigma calibration 0.90 mm scanner / 1.25 mm camera mode, 1.10 kg, 628 mm long (spec,
# datasheet 12-2023 p.1). Noise 0.5 mm at the sweet spot (assumption, derated as above).
MOTIONCAM_L = AreaScanner(
    id="photoneo-motioncam3d-l",
    fov_h_rad=2 * math.atan(0.5135 / 1.252),
    fov_v_rad=2 * math.atan(0.418 / 1.252),
    range_min_m=0.778,
    range_opt_m=1.252,
    range_max_m=2.0,
    step_rad=0.0012,
    noise_m=0.0005,
    scale_sigma=0.0016,
    max_incidence_rad=math.radians(70),
)

SCANNERS = {"m": MOTIONCAM_M, "mplus": MOTIONCAM_MPLUS, "l": MOTIONCAM_L}

# Livox Mid-360: 360 x 59 deg (-7 to +52, mounted inverted: -52 to +7), range 0.1-40 m at 10 %
# reflectivity, range precision <= 2 cm at 10 m (spec). Step decimated from the native pattern.
MID360 = SpinLidar(
    id="livox-mid-360",
    elev_min_rad=math.radians(-52),
    elev_max_rad=math.radians(7),
    step_rad=math.radians(0.35),
    range_min_m=0.1,
    range_max_m=40.0,
    noise_m=0.02,
)

# DJI Matrice 400 (audited 2026-12-17, drone-platform thread; vendor = enterprise.dji.com/matrice-400/specs).
# radius 0.85 m: half the 1.07 m diagonal wheelbase (vendor) + half a 25 in 2510F propeller
#   (vendor, 0.635 m), so the sphere encloses the prop tips. Was 0.65 m (props left out).
# speed 1 m/s near structure: assumption (vendor max 25 m/s is irrelevant indoors).
# accel 1.0 m/s^2: assumption, conservative. Not published; max pitch 35 deg (vendor) allows
#   ~6.9 m/s^2. Every leg corner is a stop: trapezoidal velocity profile per segment.
# capture 1.5 s: assumption = ~1.2 s settle after braking + MotionCam acquisition (20 ms frame,
#   static mode a few frames, vendor datasheet 11/2020) + trigger margin.
# endurance 40 min: derived. 53 min hover with 10.67 kg (vendor, H30T) scaled by mass^1.5 to
#   ~12.9 kg (9.74 kg + ~3.2 kg payload incl. MotionCam-L, boom, compute, LEDs) = 40 min, no
#   reserve. A tethered run sets it to infinity (--tether).
# swap 5 min: assumption (no indoor dock; only used untethered).
# hover sigma 0.10 m horizontal / 0.033 m vertical: vendor +/-0.3 m H, +/-0.1 m V with vision
#   positioning, read as 3 sigma. Was 0.05 m isotropic (optimistic).
# attitude sigma 0.3 deg, odometry drift 5 mm/sqrt(m), yaw drift 0.05 deg/sqrt(m): assumptions
#   (Elios 3 SLAM 0.5 % drift used as a class value).
M400 = Drone(
    id="dji-matrice-400",
    radius_m=0.85,
    boom_m=0.55,
    speed_mps=1.0,
    capture_s=1.5,
    endurance_s=40 * 60,
    swap_s=5 * 60,
    hover_sigma_m=0.10,
    att_sigma_rad=math.radians(0.3),
    drift_m_per_sqrt_m=0.005,
    yaw_drift_rad_per_sqrt_m=math.radians(0.05),
    accel_mps2=1.0,
    hover_sigma_v_m=0.033,
)

# Ascent AeroSystems Spirit, coaxial, Blue UAS cleared (drone-platform thread, 2026-12-17; vendor =
# 2025 Spirit compatibility specs PDF, unmannedsystemstechnology.com; Blue UAS: dronelife 2025-09-02).
# radius 0.40 m: 0.648 m rotor tip-to-tip span (vendor) / 2 + 0.076 m custom rotor guard
#   (assumption; no vendor guard). boom 0.30 m: bottom quick-connect mount, scanner below the core.
# endurance 38 min: derived. Dual batteries: 53 min with no payload, 32 min at 3.0 kg (vendor);
#   linear in payload at ~2.1 kg (MotionCam-L 1.1 + nav camera 0.27 + Orin NX 0.2 + mount and
#   guard 0.5) gives 38 min. No reserve.
# hover sigma 0.10 m / 0.033 m: kept from the M400 (assumption; ArduPilot/PX4 fusing the nav
#   camera's external position should do better, untested). Other values as the M400.
# avoid range 20 m: D30 add-on avoidance sensor (assumption, LightWare SF45/B class 360 deg
#   scanning lidar, 50 m rated; no vendor thin-wire figure). Counts toward the 20 sensors.
SPIRIT = Drone(
    id="ascent-spirit",
    radius_m=0.40,
    boom_m=0.30,
    speed_mps=1.0,
    capture_s=1.5,
    endurance_s=38 * 60,
    swap_s=5 * 60,
    hover_sigma_m=0.10,
    att_sigma_rad=math.radians(0.3),
    drift_m_per_sqrt_m=0.005,
    yaw_drift_rad_per_sqrt_m=math.radians(0.05),
    accel_mps2=1.0,
    hover_sigma_v_m=0.033,
    avoid_range_m=20.0,
)
AIRFRAMES = {"m400": M400, "spirit": SPIRIT}

# Robotic total station with prism tracking, e.g. Trimble S9: tracking 4 mm + 2 ppm (DR Plus)
# (spec, as accuracy); we use sigma 3 mm per fix (assumption). Two stations on the 6 m catwalk
# corners so one usually has line of sight.
TOTAL_STATIONS = (
    Tracker("ts-a", (-38.5, -34.0, 7.5), 0.003, 120.0),
    Tracker("ts-b", (38.5, 34.0, 7.5), 0.003, 120.0),
)

# The same two stations on the 12 m catwalk (instrument at 13.5 m): line of sight from above onto
# a drone that only flies over the object (drone-platform thread, overhead role).
TOTAL_STATIONS_HIGH = (
    Tracker("ts-a", (-38.5, -34.0, 13.5), 0.003, 120.0),
    Tracker("ts-b", (38.5, 34.0, 13.5), 0.003, 120.0),
)

# Fixed pass-1 cameras tracking drone LEDs: 15 mm GSD p95 (README state); centroid of a bright
# marker to ~1/3 px, triangulated from 2+ views at 40-60 m: sigma 10 mm (assumption).
CAMERA_TRACK_SIGMA_M = 0.010


@dataclass(frozen=True)
class NavCamera:
    """An onboard camera that fixes the drone's position by resection on the surveyed wall
    targets (drone-platform thread, Corey 18:06 PT). The drone yaws so it faces the nearest wall
    during each hover; Sim counts the targets in view and in line of sight and sets the fix noise
    from them. System gets the fix and its sigma, as a real resection would report them."""

    id: str
    fov_h_rad: float
    fov_v_rad: float
    ifov_rad: float
    centroid_px: float
    """1-sigma target-centre error in pixels (assumption: large coded targets, global shutter,
    hover, residual lens calibration)."""
    extrinsic_m: float
    """1-sigma camera-to-scanner lever-arm error, boom flex included (assumption)."""
    geometry: float
    """Depth-weakness factor for targets on one wall in an 86 deg sector (assumption)."""
    range_max_m: float
    min_targets: int
    extrinsic_rad: float = math.radians(0.03)
    """1-sigma camera-to-scanner rotation error after mount calibration, boom flex included
    (assumption, AC-3: agents/research/accuracy). Dominates the attitude fix."""


# Lucid Triton2 TRT245S + Edmund 8 mm (catalog lucid-trt245s-mc, as on the roof ring): 85.8 x
# 74.0 deg, 0.34 mrad IFOV (catalog, vendor/derived). 0.265 kg, 5 W. Counts as one sensor.
NAVCAM = NavCamera(
    id="lucid-trt245s-mc",
    fov_h_rad=math.radians(85.8),
    fov_v_rad=math.radians(74.0),
    ifov_rad=0.000343,
    centroid_px=0.3,
    extrinsic_m=0.001,
    geometry=3.0,
    range_max_m=60.0,
    min_targets=6,
)


def wall_targets(wall_x: float = 40.0, wall_y: float = 36.0) -> tuple[F, F]:
    """Surveyed wall panels (the same nominal layout the ground robot resects on): every 8 m
    along each wall at heights 1.5, 4, 9 and 16 m. Centres and inward normals."""
    pts, nrm = [], []
    for x in np.arange(-36.0, 36.1, 8.0):
        for z in (1.5, 4.0, 9.0, 16.0):
            for sgn in (-1, 1):
                pts.append((x, sgn * (wall_y - 0.01), z))
                nrm.append((0.0, -sgn, 0.0))
    for y in np.arange(-32.0, 32.1, 8.0):
        for z in (1.5, 4.0, 9.0, 16.0):
            for sgn in (-1, 1):
                pts.append((sgn * (wall_x - 0.01), y, z))
                nrm.append((-sgn, 0.0, 0.0))
    return np.array(pts), np.array(nrm)


def load_config(name: str) -> dict[str, Any]:
    """A reusable robot config (configs/<name>.toml) resolved into DroneSim keyword arguments
    plus the planner settings. Fleet sims override `dock_m` (and `id`) per robot."""
    import tomllib
    from dataclasses import replace
    from pathlib import Path

    raw = tomllib.loads((Path(__file__).parent / "configs" / f"{name}.toml").read_text())
    base = AIRFRAMES[raw.get("sim_airframe", "m400")]
    drone = replace(base, endurance_s=float(raw["endurance_s"]), swap_s=float(raw["swap_s"]))
    if raw["power"] == "tether":
        drone = replace(drone, endurance_s=1e9)
    trackers = {"none": (), "low": TOTAL_STATIONS, "high": TOTAL_STATIONS_HIGH}[raw["trackers"]]
    return {
        "id": raw["id"],
        "sim": dict(drone=drone, scanner=SCANNERS[raw["scanner"]], trackers=trackers,
                    dock_m=tuple(raw["dock_m"]), rth_z_m=float(raw["rth_z_m"])),
        "planner": dict(role=raw["role"], standoff_m=SCANNERS[raw["scanner"]].range_opt_m,
                        radius_m=drone.radius_m, boom_m=drone.boom_m,
                        mount_down_deg=raw.get("mount_down_deg"),
                        target_spacing_m=float(raw["target_spacing_m"])),
        "navcam": bool(raw["navcam"]),
    }  # fmt: skip
