# Drone scanning — hardware and localisation research (2026-12-17)

Working notes for the drone-scan thread (`src/hangar/sim/experiments/drone/`, `src/hangar/system/experiments/aerial/`). Retrieved 2026-12-17 from the URLs given. Mark: UNVERIFIED where a number was not confirmed. The catalogue entries are the hardware lead's (`config/platforms.toml`, `config/sensors.toml`, `agents/research/hw-drones.md`, `hw-scanners-loc.md`); this note only records what the drone sim assumed and why.

## Why structured light, not lidar or photogrammetry

- 3 mm coverage needs a point within 3 mm of each surface point, so the point's *normal* error (noise + registration) must stay well under 3 mm.
- No drone-borne lidar claims that. Ouster OS0-128 on the Elios 3 surveying payload: ±6 mm 1σ, SLAM ±1.8 cm (https://mfe-is.com/wp-content/uploads/2026/11/flyability-elios-3-technical-specifications.pdf). Hovermap ST-X: ±15 mm general, ±10 mm indoor (https://knowledge.emesent.com/articles/hovermap-specifications). BLK2FLY <20 mm relative. Zenmuse L2 2 cm at 150 m. Livox Mid-360 ≤2 cm at 10 m.
- Photogrammetry (e.g. Zenmuse P1) needs texture. The brief says every object surface is plain and matte, so dense matching on the skin fails; targets fix camera poses, not depth on blank surfaces.
- Active structured light brings its own texture: Photoneo MotionCam-3D Color M (1.05 kg, 0.497–0.939 m, sweet spot 0.653 m, dynamic mode tolerates motion, on-board Jetson; catalogue `photoneo-motioncam3d-color-m-red`), Zivid 2+ LR110 (1.0 kg, 0.7–1.7 m, 0.26 mm, but hover-and-capture only: https://support.zivid.com/camera/api-reference/benchmarks.html).

## Platforms

| Platform | Key numbers | Source |
|---|---|---|
| DJI Matrice 400 | MTOW 15.8 kg, 6 kg payload, 53 min with 0.92 kg H30T, TB100 977 Wh, 45 min charge (BS100, 220 V); vision hover ±0.1 m V / ±0.3 m H, needs texture and light; E-Port V2 120 W; $10,450 + $1,720 per TB100 (Adorama) | https://enterprise.dji.com/matrice-400/specs ; https://www.adorama.com/djim400.html |
| Flyability Elios 3 | 3.3 kg MTOW, caged, 9:10 min with lidar (17 min high-cap), SLAM ±1.8 cm, 0.5 % drift; 50 m tether gives unlimited flight; ~$25k MSRP (robotomated, unsourced) | above; https://www.thedronegirl.com/2025/09/04/flyability-tether-elios-3-drone/ |
| Skydio X10 | 2.11 kg, 35–40 min, ±10 cm VIO hover, no published payload | https://www.skydio.com/x10/technical-specs |
| Voliro T | 6 kg MTOW / 1 kg, 10–14 min, lidar+vision indoor, ±2 cm interaction | https://cdn.voliro.com/wp-content/uploads/2025/06/Voliro-T-Spec-sheet-v3.2.pdf |
| Freefly Astro Max | 8.7 kg / 3 kg, 39 min empty; GPS-denied only with Hovermap | https://freeflysystems.com/astro/specs |

## Pose estimation options (Rule 8)

| Option | Accuracy | Verdict for 3 mm |
|---|---|---|
| Onboard VIO/LIO (DJI vision, Elios SLAM) | ±0.1–0.3 m hover; 0.5 % drift | Useless alone (sim: 41–45 mm RMS, 5–7 % at 3 mm) |
| UWB (Pozyx, Nooploop) | 9–30 cm | Useless |
| Fixed cameras tracking drone LEDs (pass-1 installation, GSD 15 mm) | assumed σ 10 mm position | Good enough as a prior once overlap ICP refines (sim) |
| Robotic total station + 360° prism (Trimble S9: 4 mm + 2 ppm tracking, 10 Hz; Leica MS60) | position only, mm | Best measured prior; needs ICP for attitude |
| Laser tracker 6DoF (Leica AT960 + T-Mac) | tens of µm | 6DoF range ~30 m; several units for an 80 m hangar; priced like a car each |
| Large-volume mocap (OptiTrack PrimeX 41) | 0.1–0.5 mm in studios | Hangar scale = 100+ cameras, blows the 20-sensor limit |
| Overlap ICP between captures | sub-mm locally | Fixes attitude and local offsets; needs an absolute anchor against drift |
| Fiducials on the floor/walls | — | Out of structured-light range (≤0.94 m) on most captures; useful to the lidar or a camera |

## Flight constraints and logistics

- Keep ≥1.5 rotor diameters from walls and ceilings (thrust jumps under a ceiling: https://www.jstage.jst.go.jp/article/jrobomech/30/3/30_344/_article/-char/en). Undersides are the hard case: the scanner looks up and the props blow into a near "ceiling".
- FAA Part 107 does not apply indoors (https://www.faa.gov/faq/do-faa-rules-and-regulations-apply-commercial-uas-or-drone-operations-conducted-indoors-only).
- DJI vision positioning needs texture and > 15 lux; a plain hangar floor can defeat it.
- Batteries: no off-the-shelf indoor dock fits a 1–1.5 kg-payload drone (DJI Dock 3/4 carry their own small drones). Options: Elios tether (but Elios can't carry a MotionCam), a custom swap station (UNVERIFIED product), or several drones. Rule 10 (autonomy) rules out human swaps.
- Vibration: Mainblades is wary of drone-mounted dent sensors for vibration (qualitative). MotionCam dynamic mode or hover-and-capture are the mitigations.

## Prior art

Mainblades (KLM; lidar SLAM against a hangar map, Ouster), Donecle (laser positioning relative to the aircraft), Airbus 2018 indoor inspection drone, Rolls-Royce 2026 engine-exterior drone (lidar, no GPS). None publishes pose accuracy. Sources in the drone thread's research report.
