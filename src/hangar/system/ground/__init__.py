"""Ground mobile scanners (experimental, Phase A): plan stations from the envelope, resect
poses from wall fiducials, fuse windowed scans into one PLY. Reads the map and envelope only."""

import math

from hangar.system.ground.fuse import fuse, scan_directions
from hangar.system.ground.localize import fiducial_layout, resect
from hangar.system.ground.plan import PlanParams, Platform, Scanner, ScanPlan, plan

TLS_3MM = Scanner("leica-rtc700/area-3mm@10m", step_rad=0.0003, rate_pps=2_000_000,
                      setup_s=60.0, max_range_m=60.0)  # fmt: skip
"""Leica RTC700 area scan at the 3 mm @ 10 m step, 2 Mpts/s. Setup covers levelling and targets.
Sim models its noise with the larger RTC360 figures."""

VZ600I_3MM = Scanner("riegl-vz-600i/3mm@10m", step_rad=0.0003, rate_pps=1_070_000, setup_s=5.0,
                     max_range_m=100.0, el_min_deg=-40.0, el_max_deg=65.0,
                     line_s_per_rad=120.0 / (2 * math.pi), window_overhead_s=5.0)  # fmt: skip
"""RIEGL VZ-600i (D32 ground scanner since 12/17 19:35 PT): windows via the open ROS 2 driver's
scan_pattern. Time scales with azimuth width only (120 s per 360 deg at 0.3 mrad, ~1.07 M usable
pts/s from Panorama_6mm). Fixed cost per stop 10 s (12/18, was 60 s setup + 10 s): 5 s Spot
settle (assumed) + 5 s start/stop (datasheet: 5 s low-resolution overview scan); no levelling
(on-board tilt, +-0.008 deg within +-5 deg), registration runs in the background, reflectors are
found inside each window (ROS 2 reflector_search). Vertical field -40..+65 deg. Derived timing:
config/sensors.toml riegl-vz-600i notes, agents/research/ground-platform/scanner-speed/README.md."""

X9_DOME_3MM = Scanner("trimble-x9-premium/3mm@10m", step_rad=0.0003, rate_pps=1_000_000,
                      setup_s=60.0, max_range_m=80.0, dome_only=True,
                      line_s_per_rad=368.0 / (2 * math.pi))  # fmt: skip
"""Trimble X9 at 3 mm @ 10 m: full dome in 6:08 (datasheet); no scan-window API found."""

SCANNERS = {"rtc-window": TLS_3MM, "vz600i": VZ600I_3MM, "x9-dome": X9_DOME_3MM}

PLATFORMS = {
    "A": Platform("A-tls-amr", "Leica RTC360 on a Clearpath Husky A300 (head 1.6 m)",
                  heads_m=(1.6,), body_radius_m=0.6, body_height_m=1.8, mast_radius_m=0.15,
                  drive_mps=1.0, mast_s=0.0),
    "B": Platform("B-mast-amr", "Leica RTC360 on a GEROH KVK 10 mast (2.5-10 m) on a MiR600",
                  heads_m=(1.8, 5.0, 10.0), body_radius_m=0.85, body_height_m=2.6,
                  mast_radius_m=0.15, drive_mps=1.0, mast_s=120.0),
    "C": Platform("C-cable-overhead", "Leica RTC360 hung inverted from a Spidercam-class cable robot",
                  heads_m=(14.0, 18.0), body_radius_m=0.5, body_height_m=0.0, mast_radius_m=0.0,
                  drive_mps=2.0, mast_s=0.0, overhead=True),
    # Ground-platform shortlist (D27: one ground robot beside one drone).
    "G1": Platform("G1-spot-x9", "Trimble X9 on Boston Dynamics Spot (Trimble turnkey kit, head ~1.0 m)",
                   heads_m=(1.0,), body_radius_m=0.6, body_height_m=1.2, mast_radius_m=0.15,
                   drive_mps=1.0, mast_s=0.0),
    "G2": Platform("G2-lowmast-amr", "TLS on a GEROH low-profile SPM 280-8 mast (to 6 m) on a MiR600",
                   heads_m=(2.0, 4.0, 6.0), body_radius_m=0.85, body_height_m=2.0,
                   mast_radius_m=0.15, drive_mps=1.0, mast_s=90.0),
}  # fmt: skip

__all__ = [
    "PLATFORMS", "SCANNERS", "TLS_3MM", "VZ600I_3MM", "X9_DOME_3MM", "Platform", "PlanParams",
    "ScanPlan", "Scanner", "fiducial_layout", "fuse", "plan", "resect", "scan_directions",
]  # fmt: skip
