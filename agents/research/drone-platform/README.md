# Drone platform selection (DP thread, 2026-12-17)

Up: [agents/research](../) · Code: [sim.drone](../../../src/hangar/sim/experiments/drone/README.md), [system.aerial](../../../src/hangar/system/experiments/aerial/README.md), `tools/drone_scan.py`, `registration_study.py` (here) · Inputs: [scan targets](../envelope/scan-targets.md), [fusion](../fusion/README.md) · Decisions: D27 (ground + drone), D30 (obstacle avoidance), D31 (feature-rich objects weigh more)

**Status.** Recommendation for Corey, with measured evidence. Code stays under `experiments/`. Nothing here is law.

## Role

One drone fills what the ground robot (Spot + Trimble X9, D32) leaves (D27, D33). It **plans only the ground robot's residual**: the envelope contract tags each patch (`assign`: ground, air or explore; `value`: area, ×1.5 when uncertain), and the ground plan's `hsc.coverage-residual` marks what Spot won't cover densely. The drone takes those targets that it can reach from above. It **never flies under the object**. Spot covers the sides at 3–6 m too, which gives registration overlap. Design and tuning use feature-rich objects (D31, D33), and the 787 is reported separately as the stress case.

## Recommendation (Corey picked 12/17 20:07 PT: "2+ ascent spirits then (quantity calculated against the 787)")

**Five Ascent Spirit coaxial drones (Blue UAS cleared), each with a Photoneo MotionCam-3D L fixed 60° below horizontal (no gimbal; the drone turns to aim), an onboard navigation camera resecting on the wall targets and feeding the autopilot over MAVLink, guarded rotors, and one battery pair per scan.** No dock (D38), no tether (D33), no total station (D34, D35). Every drone ends at the SE home (D37). Config: `load_config("spirit-motioncam-l")`; tool: `--airframe spirit --mount-down-deg 60`.

| Part | Product (catalog id) | Why |
|---|---|---|
| Airframe ×5 | Ascent Spirit (`ascent-spirit`), ≈ $30k est. (quote-only) | Blue UAS (GMR has Navy contracts); 0.65 m rotor span, 6.1 kg MTOW, 3 kg payload on top/bottom quick-connects; two coaxial rotors are easy to guard, so a bump isn't catastrophic (Corey: "a few smaller drones, with protected rotors"); Pixhawk Cube / MAVLink takes our position |
| 3D sensor ×5 | Photoneo MotionCam-3D L (`photoneo-motioncam3d-l`), $18,848 | Active structured light on plain matte skin; 1.25 m standoff. Body-fixed at 60° down loses nothing on the machine (below) |
| Navigation camera ×5 | Lucid TRT245S + 8 mm (`lucid-trt245s-mc`) | Wall-target resection per hover; level with total stations on feature-rich objects |
| Power ×5 | Spirit battery pair + charger (est.) | 38 min derived with ~2.1 kg (vendor 53 min empty / 32 min at 3 kg, two batteries); 80 % planned per scan |
| Rotor guard ×5 | custom | No vendor guard (≈ 0.3 kg in the payload budget) |
| Companion ×5 | Jetson Orin (devkit priced; Orin NX module flies) | Trigger, resection, MAVLink position feed |

**How many.** The 787's drone share needs ≈ 12,300 captures (fleet thread's full-scale Sim); one Spirit pack does ≈ 420 with the flight home, so ≈ 29 drones on one battery each. The 20-sensor rule caps it: 9 non-drone sensors (8 fixed cameras + Spot's X9) + 1 unclear, 2 per drone, so **5 drones**, covering the 787 share's highest-value ≈ 17 %. Dropping the nav cameras would allow 10, but cameras-only tracking lost ≈ 10 points at 3 mm on the 787. BOM `ground-drone`: $654k ($515k–$870k), sensors 19 + 1 unclear.

**v2 (overnight, 12/17 21:00–22:00 PT): default = Spirit + MotionCam-L fixed 45° down.** One fixed angle can't serve both extremes: 60° sees tops (machine 43.4 %) but not tall sides (rocket 5 %); 30° sees sides (rocket 24.7 %) but loses tops (machine 36.1 %, 787 slab 64.8 % vs 69.3 %). 45° holds tops on the machine (42.2 %, truth 47.2 %). Also in v2:
- **Keep out of unseen space.** Stances, sky columns and transits stay out of envelope cells nobody saw (unresolved) and candidate cells the survey lidar didn't explain (no mapped surface within 2 m): `FreeSpace` in `aerial/plan.py`. A lidar-only free-space carve failed, since the survey lidar (Mid-360, −7° to 52°) can't look down. Machine unchanged; rocket stage 3 contacts → 0.
- **Highest value first under the battery.** `target_values` reads `scan_targets.json` (`value`, else `priority`, else area) and `value_cut` drops the lowest-value targets until a tour estimate fits; `budget_cut` trims the routed plan.
- **D30 avoidance in the Sim.** `Drone.avoid_range_m` (Spirit 20 m, an add-on scanning-lidar class sensor, assumption): the drone brakes and holds short of anything the planner missed, skips that capture and reports the sensed obstacle (`avoided[]` in score.json). Planner replanning after a hold is not built. **The avoidance sensor counts toward the 20**: at 3 sensors per drone the fleet drops from 5 to 3 drones (9 + 1 unclear + 3 × 3 = 19).
- **Memory.** The drone tool peaks at 6.1 GB on the rocket stage (15 GB box); the 14 GB out-of-memory was the fleet sim, which thins captures with `--thin-m`.
- **v2 results (Spirit 45°, one battery, Spot's residual, nav camera + ICP, drone share at 3 mm):** concave machine 42.2 % (truth 47.2 %), 71 captures, 8.8 min, 0 contacts; rocket stage 20.4 % (truth 21.8 %), 242 captures, 17.8 min, **0 contacts**, 0 avoidance holds. The keep-out costs the rocket ≈ 4 points against the unsafe v1 plan (24.7 % at 30°) by dropping stances near unseen space. Files: `results/v2-*-spirit45.json`.
- **Hangar crossing.** Drones cross at 18.5 m and climb to a raised transit only over a tall region (roof trusses at ~28.7 m elsewhere); the return leaves the region at the raised height first.

**Mount check, concave machine (one battery, Spot's residual, drone share at 3 mm, nav camera + ICP):**

| Airframe | Scanner mount | Captures | Nav camera | Total station | Truth poses | Contacts |
|---|---|---|---|---|---|---|
| **Spirit** | **fixed 60° down** | 71 | **43.4 %** | 39.9 % | 45.6 % | 0 |
| Spirit | gimbal | — | 42.6 % | 43.3 % | 45.9 % | 0 |
| M400 | fixed 60° down | — | 42.5 % | 41.5 % | 45.2 % | 0 |
| M400 | gimbal | 67 | 42.3 % | 41.2 % | 45.0 % | 0 |

**Trade-offs of leaving DJI.** Gained: Blue UAS, small and guardable, external position into the autopilot (the M400 can't take one, review point 3). Lost: the M400's mmWave wire sensing (D30 now needs an add-on sensor, which counts toward the 20) and a published price. Spirit price, charge time and the rotor guard are catalog gaps.

**Earlier pick (superseded): DJI Matrice 400** with the same scanner and nav camera; its results below stay as evidence. Adversarial review of it: [adversarial-review.md](adversarial-review.md).

**What the rules say about time and charging.** No time limit. Rule 3: "Model the actual battery life and charge time of every battery-powered robot, drone and sensor." Rule 10: "Fully autonomous, from STL upload to PLY. No manual control." Time to full scan is 20 % of the score, compared with other entries, against cost, and with GMR baselines of 39–48 min. So without a dock no one may swap a pack mid-scan: **one battery is the drone's whole job, and the drone's battery sets the stop point for the scan** (D39, a preference). The planner takes targets in tour order and keeps a stop only if the flight home still fits (`budget_cut`). Every target has equal value today; ordering by the envelope's `value` field is the next step.

**Longest endurance that carries the sensor (M400 era).** The M400 was: DJI quotes 59 min flight / 53 min hover (H30T, 10.67 kg); with our 2.1 kg payload, m^1.5 scaling gives ≈ 45 min, and the Sim uses 40 min. Next best found is the Freefly Astro Max at 39 min with no payload. The lever for more coverage per scan is a second M400 flying in parallel (+2 sensors, ≈ $37k), not a dock.

**Alternate: Freefly Astro Max (PX4).** PX4 takes an external position natively, but the Astro has no native obstacle avoidance (D30 would need a Hovermap, +1.57 kg, which uses its whole payload) and no dock.

**Rejected.** Tether (D33); Elios 3 (6 mm σ, manual); Hovermap or BLK2FLY as the measuring sensor (±10–20 mm); Zenmuse P1 photogrammetry (plain matte); Skydio X10 (no payload).

## Final results (12/18): one battery, Spot's leftovers, SE-corner home

Each run: the drone plans only Spot's floor residual (G1 ground plan), takes off from the SE home (36, −32), surveys, captures, and flies home, all inside 80 % of one TB100 (32 min). MotionCam-3D L, `--target-spacing 0.5` (787: 0.65), ICP on. "Drone share" = the drone's part of the truth surface (up-facing or above 5 m). Truth poses are the ceiling. Score files: `results/final-*-residual-1pack.json`.

**Feature-rich objects first (D31, D36).**

| Object | Captures | Mission incl. flight home | Contacts | Nav camera + ICP | Total station + ICP | Truth poses | Nav camera footprint error RMS / p95 |
|---|---|---|---|---|---|---|---|
| Concave machine (48 m²) | 67 | 8.4 min | 0 | **42.3 %** | 41.2 % | 45.0 % | 4.7 / 7.4 mm |
| Rocket stage, 27 m tall, against the west wall (425 m²) | 390 | 23.3 min | 3 events (object) | **24.6 %** | 24.9 % | 25.8 % | 3.7 / 6.0 mm |
| 787 slab x ∈ [−0.5, 0.5], stress case | 392 | 27.9 min | 0 | 69.9 % | 72.8 % | 75.7 % | 4.6 / 7.9 mm |

Share at 3 mm. **Every job fits one pack, with the flight home** (budget_cut 0 on all three). **The nav camera is level with the total station on both feature-rich objects (+1.1 and −0.3 points) and 2.9 points behind on the smooth 787 slab**, under the D34 5-point rule, so no total station. The drone's own cameras count as cameras under D34 (D35).

- **The rocket stage found five planner bugs**, all fixed in `aerial/plan.py` and `drone/world.py`: survey stops outside the hangar wall, a transit height below a 27 m object (now raised up to the roof over tall regions), a nav camera that only faced the nearest wall (now the best of four), a survey ring closed through the object (now opened at the wall), and a blind fallback transit (now the stop is skipped). The nav camera went from 5.9 % to 24.6 %, and contacts from 24 to 3.
- **Remaining contacts:** 3 on the rocket's wall side at 20–21 m, where the survey can't see the gap between the object and the wall. The planner treats unseen space as free. Fix: fly only through space the lidar has seen empty (free-space carving), and keep the M400's own avoidance on (D30).
- **The rocket's low share is coverage, not pose:** truth poses reach only 25.8 %. The drone can't see much of a 27 m cylinder against a wall from above in one pack. That's Spot's and the decks' job.

### Earlier: pose source on the smooth 787 slab (audited parameters, before the residual plan; battery-dock, MotionCam L, 323 captures, 0 contacts, 23.5 min)

| Pose prior + overlap ICP | Share 3 mm | vs total station | RMS mm | Footprint error RMS / p95 mm | Captures with a fix |
|---|---|---|---|---|---|
| Truth poses (ceiling) | 74.9 % | — | 2.24 | 0 | — |
| Total stations (2, 12 m catwalk) | 71.2 % | 0 | 2.83 | 6.1 / 11.5 | 323 |
| **Onboard nav camera on wall targets** | **70.5 %** | **−0.7** | 2.94 | 6.5 / 13.9 | 301 |
| Fixed cameras tracking drone LEDs (σ 10 mm, assumed) | 60.7 % | −10.5 | 4.43 | 10.8 / 18.2 | 323 |

The nav camera's σ comes from the targets it actually sees: per hover, targets in its field of view, facing it and in line of sight, at their mean range (`NavCamera` in `profiles.py`; 0.3 px centroid and 1 mm lever arm are assumptions). 22 of 323 hovers saw fewer than 6 targets and got no fix; ICP and odometry carried them.

## Sim parameter audit (Corey 17:44 PT: check the drone assumptions before concluding)

Every number the drone Sim and planner use, with its source and confidence. **Fixed** marks a value this audit changed; runs before 18:10 PT used the old value.

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Airframe collision radius | **0.85 m** (was 0.65) | ½ × 1.07 m diagonal wheelbase + ½ × 25 in 2510F prop (DJI spec page) | High. **Fixed**: props were left out |
| Hover error, horizontal / vertical (1σ) | **0.10 / 0.033 m** (was 0.05 isotropic) | ±0.3 m / ±0.1 m with vision positioning (DJI), read as 3σ | Medium: vendor bound, σ reading is ours. **Fixed** |
| Speed near the object | 1 m/s | Assumption (vendor max 25 m/s, irrelevant indoors) | Assumption; conservative |
| Acceleration and braking | **1.0 m/s², every leg corner is a stop** (was not modelled) | Assumption; not published. 35° max pitch allows ~6.9 m/s² | Assumption, conservative. **Fixed** |
| Capture time per stop | 1.5 s | Assumption: ~1.2 s settle + MotionCam acquisition (20 ms frame, Photoneo datasheet) + trigger | Assumption: the largest time lever; settle time is not published for any airframe |
| Endurance, untethered | 40 min | Derived: 53 min hover at 10.67 kg (DJI, H30T) × (10.67 / 12.9 kg)^1.5 for ~3.2 kg payload | Derived; unverified (no payload curve published) |
| Endurance, tethered | unlimited | Elistair SAFE-T 2 M400 module (vendor one-pager) | Vendor |
| Battery swap | 5 min | Assumption (no indoor dock exists) | Assumption; unused when tethered |
| Attitude jitter at capture | 0.3° 1σ | Assumption | Assumption |
| Onboard drift | 5 mm/√m, yaw 0.05°/√m | Elios 3 SLAM 0.5 % drift as a class value (Flyability) | Low: DJI publishes none |
| MotionCam-3D L FoV, range | 1027 × 836 mm at 1.252 m; 0.778–3.034 m (we cut at 2.0 m) | Photoneo datasheet 12-2023 | Vendor. The 11/2020 sheet says 976 × 783 mm at 1.239 m and 1.5 kg (vs 1.10 kg) |
| MotionCam L / M+ / M noise at sweet spot | 0.5 / 0.4 / 0.3 mm | Datasheet temporal noise 0.10–0.15 mm and calibration 0.6–1.25 mm, derated for vibration and hangar light | Assumption on top of vendor |
| Scale error | 0.16 % | M datasheet relative accuracy; reused for M+ and L | M vendor; M+ and L assumed |
| Max incidence | 70° | Assumption | Assumption |
| Survey lidar (Livox Mid-360) | 360° × 59°, 0.1–40 m, 2 cm | Livox spec | Vendor; 0.5 s dwell per stop is an assumption |
| Total station fix | 3 mm 1σ, ≤ 120 m, line of sight checked | TS16 3 mm + 1.5 ppm continuous (Leica manual) | Vendor; latency not modelled (hover-and-capture is static) |
| Fixed-camera LED fix | 10 mm 1σ, always visible | Assumption (1/3 px on 15 mm GSD from 2+ cameras) | Assumption: visibility from the real 8 poses is not modelled |
| Transit and return-home height | 18.5 m | Map: crane girders at 20 m, hook at 19.5 m, fin top 17 m | Map |
| Wire detection | 12 mm at 36 m (radar), 21.6 mm at 35 m (lidar) | DJI spec page | Vendor; nothing published below 12 mm. Not yet simulated (D30 placeholder) |

Not modelled yet: yaw time (100°/s), the tether as a collision body, MotionCam dynamic (in-motion) mode, LED visibility.

## Evidence (787, placement a, 1 m slab x ∈ [−0.5, 0.5], recommended camera layout)

`tools/drone_scan.py --case b787 --crop-x=-0.5,0.5 --voxel 0.002 --role overhead --ts high --sensor {m,mplus,l}`; cloud Judge, 50k samples, seed 7. "Share" = the drone's part of the true surface (44.9 m² of 94.2 m² in the slab). Target spacing scaled with footprint (0.35 / 0.5 / 0.65 m). Mission time covers a ~2 m planning band (the box pad), survey 7 min included.

| Sensor | Captures | Mission min | Share 3 mm: truth / TS+ICP / cameras+ICP | Share 100 mm | RMS mm (TS+ICP) |
|---|---|---|---|---|---|
| MotionCam-3D M (0.65 m) | 1,427 | 58.5 | 75.4 / 75.4 / 72.1 % | 77.1 % | 0.56 |
| MotionCam-3D M+ (0.90 m) | 647 | 30.7 | 74.4 / 72.6 / 60.0 % | 77.1 % | 1.59 |
| MotionCam-3D L (1.25 m) | 499 | 26.2 | 76.9 / 73.8 / 57.2 % | 78.4 % | 2.55 |
| **MotionCam-3D L, audited parameters, tethered, top-only survey** | **339** | **24.1** | **73.9 / 72.5 / 59.7 %** | **76.6 %** | **2.61** |
| MotionCam-3D M+, audited parameters, tethered (old survey) | 565 | — | 73.7 / 68.0 / 54.1 % | 77.1 % | 2.75 |

- **Coverage is set by planning, not the sensor.** All three reach the same ~75 % ceiling; the rest of the share is not in view of any stance (one view per target, 185–530 targets with no feasible stance from above).
- **Audited run (bold row): 0 contacts, 0 swaps, 24.1 min** (survey 5.2 + detail 18.9), with the 0.85 m radius and vendor hover error. Survey above the object only (a blind mid-height ring hit the fuselage once the radius grew), capped at 18.5 m under the crane girders.
- **Routing.** First pass had 10 object and 18 hangar contacts (envelope ghost regions blew the box up to the whole hangar, transits through unsensed fuselage). Fixes: keep envelope regions ≥ 5 % of the largest (truth-free), transits over the sensed map, a clear column above every stance, entry and return-home at 18.5 m, keep-out map wider than the study slab. **Tethered L rerun: 0 contacts, 0 swaps, 25.8 min.**
- **Time for the whole share.** The fleet thread's full-scale Sim with the SE home needs **≈ 12.4 drone-hours (12.3k captures)** for the 787's share; my earlier 4.4 h extrapolation was 2.6× low (the slab ran at 32 s per m², not 12.5). One pack flies 340–640 captures. So on the 787, one battery covers the highest-value few percent. Two levers, both untested: a footprint-aware coverage plan instead of one capture per 0.65 m target (estimate ≈ 2×), and MotionCam's dynamic mode scanning in strips while moving (estimate 3–4×, needs per-frame pose). The ground robot runs in parallel.
- **ICP pairing was hard-coded for the M** (0.65 m footprint). Now scaled per sensor (`RegParams.standoff_m`, `overlap_m`); the M+/L rows above predate it, so their TS+ICP and cameras+ICP numbers are conservative.

## Registration without a total station (Corey 17:29 PT)

`registration_study.py`: one drone capture set, registered six ways, Judged drone-only and as a union with the ground robot's cloud (fusion prototype's anchor terms). Camera fixes are an **assumption**: σ 10 mm per fix from LED centroids at 1/3 px across ≥ 2 fixed cameras, always visible; the σ 20 mm row tests that.

**Feature-rich object first (D31): concave machine, placement a, MotionCam-3D L, 40 captures, ground = G2 low mast.**

| Variant | Footprint error RMS / p95 mm | Drone-only 3 mm | Drone share 3 mm | Drone RMS mm | Union 3 mm / 100 mm |
|---|---|---|---|---|---|
| TS + ICP | 3.6 / 7.3 | 27.7 % | 46.7 % | 1.68 | 53.0 / 96.2 % |
| TS + ICP + ground anchor | 2.8 / 5.4 | 31.3 % | 51.3 % | 0.71 | 53.1 / 96.2 % |
| Cameras σ10 + ICP | 6.6 / 12.7 | 25.3 % | 42.1 % | 2.49 | 53.0 / 96.2 % |
| **Cameras σ10 + ICP + ground anchor** | 5.0 / 11.2 | **31.3 %** | **51.2 %** | **0.87** | **53.1 / 96.2 %** |
| Cameras σ20 + ICP + ground anchor | 4.7 / 10.2 | 31.3 % | 51.2 % | 0.77 | 53.1 / 96.2 % |
| No tracker (onboard + ICP + anchor) | 132 / 160 | 7.7 % | 11.1 % | 34.7 | 52.9 / 96.5 % |

- **With the ground anchor, fixed-camera tracking matches the total station** on the feature-rich object (51.2 vs 51.3 % of the drone's share at 3 mm, RMS 0.87 vs 0.71 mm), even at σ 20 mm. 30 of 40 captures anchored.
- **Some external tracker is still required.** Onboard odometry alone drifts to 132 mm; ICP and anchors can't recover a gauge they never get. The fixed cameras are that tracker at no extra sensor or cost.
- **Smooth surfaces (787 slab):** run in progress; result goes here. Risk: wing tops and the crown have little ground overlap, so they depend on drone-drone ICP plus the camera prior. On the slab without anchors, cameras + ICP lost 3 points (M) to 17 points (L) against the TS.

## Obstacle avoidance (D30)

Requirement met by the airframe: M400 mmWave radar detects a 12 mm wire at 36 m and the rotating lidar a 21.6 mm wire at 35 m (vendor). Gap: no published figure below 12 mm (guy wires and antenna whips are often 3–8 mm). Our drone moves at ≤ 1 m/s near the object, so stopping takes well under 1 m. Sim and planner specs are placeholders in the module READMEs; acceptance test on `mast-guyed`.

## Open risks and next experiments

1. **DJI indoor control.** DJI says GNSS-free SDK control should be attitude mode closed by external sensing; vision positioning needs floor texture and light, and DJI's avoidance may be off in attitude mode. Test: PSDK velocity commands with vision positioning over a fiducial-patterned floor; confirm avoidance stays active. If it fails, switch to the Astro Max alternate.
2. **Landing on the home pad.** No dock, but the drone still lands itself at the SE corner indoors: test landing on a fiducial pad with downward vision + nav camera.
3. **Time.** Footprint-aware coverage planning, then a dynamic-mode strip scan, on the same slab.
4. **Camera tracking realism.** Model LED visibility from the actual 8 camera poses (occlusion by the fin and the roof) and the triangulation σ per position, instead of a constant σ.
5. **Planner overlap for anchors (FU-4).** Keep ≥ 10 % of captures on ground-owned surface in the 3–6 m band.
6. **Free-space transits.** Fly only through space the survey lidar has seen empty, so unseen gaps (the rocket's wall side) are never crossed. This would remove the last 3 contacts.
7. **Value per battery.** Order targets by the envelope's `value`/`assign` fields (scan_targets, E-6) instead of tour order, so the one pack goes to the highest-value regions first. This matters most on objects too big for one pack, such as the 787.
