# Multi-robot fleet sketch sims (FL thread)

Up: [agents/research](../) · Module spec: [design.fleet](../../../src/hangar/design/fleet/README.md) (cost-performance curves, planned) · Code: `fleet_sim.py`, `report.py` (here) · Results: `results/*.json` · Inputs: [ground platform](../ground-platform/recommendation.md), [drone platform](../drone-platform/README.md), [fusion](../fusion/README.md), [scan targets](../envelope/scan-targets.md)

**Status.** Sketch evidence for Corey, 2026-12-17/18. Research prototype, not System code. Nothing here is law.

**Asked (Corey, 12/17 18:06 PT).** Specify several ground and air robots; untethered drones; run sketch sims on multiple bots; a module for cost-performance curves that picks a setup for a given object (the inverse of the challenge). Later the same evening: Spot for ground; index the comparison off non-787 objects ("I expect realworld targets to be much more ground-friendly"); every robot budgets its return to home in the SE corner; one battery pack per drone per scan, no dock (drone-platform config `m400-motioncam-l`).

## Headline (feature-rich objects first; the 787 is a stress case at the end)

Drone = Corey's pick (12/17 20:07 PT, drone-platform thread: "2+ ascent spirits then (quantity calculated against the 787)"; not yet a design.md Decisions row), the **Ascent Spirit + MotionCam-3D L** (fixed 60° mount, aims by yaw, no gimbal; drone-platform config `spirit-motioncam-l`), one battery pair per scan, no dock, home in the SE corner, pose from its own **nav camera resecting on the surveyed wall targets** + ICP + ground anchor. Earlier M400 sweeps are kept below as a cross-check.

1. **One Spot + one Spirit is the pick for compact feature-rich objects.** Rover (concave machine): Spot alone 49.0 % at 3 mm / 96.3 % at 100 mm; + one Spirit **60.1 % / 97.8 %**, RMS 0.96 mm, drone flight 7 min, $326k, 11 sensors. A second Spirit adds nothing (59.9 %).
2. **Wall targets work for drone pose.** The Spirit's nav camera on the wall targets put drone captures within 2.5 mm RMS (4 mm p95) on the rover, against 8–11 mm for the fixed cameras tracking LEDs (σ 10 mm assumption) used in the M400 runs. On the mast, where few targets are in view from up high, it was 11–17 mm and ICP + anchor carried the rest.
3. **Planning halves the drone's job (Corey: "why can't planning reduce need for drone?").** Let the Spot plan for everything it can reach, then send the drone only to the ground plan's residual: on the rover 31 Spirit captures instead of 61 for 58.1 % vs 60.1 % at 3 mm; with the M400, 87 instead of 186 for 56.1 % vs 57.2 %. On the mast, 399 instead of 653, and one battery then suffices.
4. **Tall objects are where the second drone pays.** Guyed mast (20 m): one Spirit's pack flies 502 of 653 planned captures (74.6 % at 3 mm); two Spirits finish the plan in 23 min (76.2 %). That is the case for "2+ Spirits" on real targets.
5. **The scanner's dwell sets the ground clock, not the robot count.** One Spot takes 13 min on the rover if the X9 scans only its window, 126 min with full 6 min domes, because a full-dome job outlasts Spot's 1 h payload battery and forces a Dock charge (0.85 h, catalog: 50 min to 80 %). Windowed scans are worth more than a second $155k Spot; a second Spot is the time lever otherwise (126 → 45 min).
6. **787 sizing (stress case): about 30 one-pack Spirits, against a sensor limit that allows 5.** The 787's drone share plans to 16.2k Spirit captures, 15.2 drone-hours. One pack flies about 560 captures (about 310 for the drone that also flies the 12 min survey). Thirty Spirits flew 94 % of the plan; five, the most the 20-sensor limit allows with nav cameras, fly 17 % in 43 min. Above about 5 drones the band split also crowds them (minimum gap under 2 m; 8 and 22 contacts at 20 and 30 drones). The 787 is not the object to size a ground-friendly business on (Corey, 12/18); finishing it would need docked recharges or a coarser smooth-skin plan.

## What is measured and what is modelled

| Quantity | Source | Label |
|---|---|---|
| Ground stations, rays per station, ground points, resection | `tools/mobile_run.py --arch G1` (Spot + X9 at 1.0 m), `--access ground` (D27 split) and `--access all` (ground takes everything it reaches) | Measured (Sim + System) |
| Ground fleet time | Stations split into N angular sectors balanced by dwell; each robot drives a nearest-neighbour + 2-opt tour from its Dock at home and back; drive = straight line × detour ratio measured on the planner's own grid paths; dwell = 60 s setup + windowed rays at the X9's 1 MHz (catalog) or a 368 s full dome; Spot 1 h battery with payload, 0.85 h Dock charge (catalog) | Model on measured inputs |
| Drone flights | One survey flight (drone 1), then targets split into M bands along the targets' principal axis; each band planned (`capture_legs`) and flown by its own DroneSim from its own pad at home. Battery: Spirit two-pack endurance 38 min (derived from vendor 53 min empty / 32 min at 3 kg; config `spirit-motioncam-l`), M400 40 min (derived); the plan is cut to 80 % of it incl. the flight home; drones 2..M wait on the pad for the survey | Sim on derived (assumed) endurance. Captures per pack, the mast's 502/653 and the 787 sizing scale with it |
| Drone pose | Spirit: onboard nav camera resecting on the surveyed wall targets (Sim's nav-camera model). M400 runs: fixed cameras tracking LEDs, σ 10 mm (assumption). Both + drone-drone ICP + anchor terms to the ground cloud (fusion prototype). No total station, no tether | Measured (System) |
| Coverage, RMS | Ground + drone union, inverse-variance 1.5 mm voxel merge, cloud Judge, 50k samples | Measured (Judge) |
| Coverage at 15 / 30 min | Same union keeping only points captured by then (final poses), on the **full-dome** ground schedule | Measured subset |
| Drone-drone separation | Minimum distance between drones' estimated positions, interpolated between capture times at 2 s (transits drawn straight) | Approximate check |
| Cost | `runs/bom/ground-drone/bom.json` regrouped per vehicle: site and cameras $112.5k, Spot + X9 + Jetson + Spot Dock $153.3k per ground robot, ~$55k per Spirit and ~$37k per M400 drone (drone-platform thread), $1.7k radio per vehicle | Catalog, except the Spot Dock (placeholder quote) and the Spirit airframe (quote-only estimate, $20–45k band) |
| Sensors | 8 fixed cameras + one TLS per Spot + MotionCam-3D L and nav camera per drone (the drone thread counts one more "unclear") | Count against the 20-sensor limit |

Home is the SE floor corner, taken as (36, −32) on the assumption that map +x is east and +y is north. Spot Docks sit 1.6 m apart along the south wall; drone pads 3 m apart, 4 m north of them.

## Ascent Spirit (the pick), feature-rich objects

`fleet_sim.py --config spirit-motioncam-l --fixes navcam` · `results/*-spirit-motioncam-l.json`. Ground-only rows are the same runs as in the M400 tables.

**Concave machine (Perseverance rover), placement a**

| Config | Ground scope | 3 mm | 100 mm | RMS mm | Time, windowed / full-dome min | Drone min | Drone captures | 3 mm at 15 / 30 min | Cost USD | Sensors | Min drone gap m |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 Spot | all it reaches | 49.0 % | 96.3 % | 1.03 | 13 / 126 | – | – | 17 / 26 % | 269k | 9 | – |
| **1 Spot + 1 Spirit** | D27 split | **60.1 %** | **97.8 %** | 0.96 | 13 / 126 | 7 | 61 | 45 / 50 % | **326k** | 11 | – |
| 2 Spot + 1 Spirit | D27 split | 60.1 % | 97.8 % | 0.96 | 7 / 45 | 7 | 61 | 49 / 57 % | 481k | 12 | – |
| 1 Spot + 2 Spirits | D27 split | 59.9 % | 98.0 % | 0.94 | 13 / 126 | 6 | 61 | 44 / 49 % | 383k | 13 | 0.51 |
| 1 Spot + 1 Spirit, drone on residual | all it reaches | 58.1 % | 97.5 % | 0.92 | 13 / 126 | 6 | 31 | 35 / 41 % | 326k | 11 | – |

**Guyed mast (20 m lattice, dishes, 6–12 mm guy wires), placement a**

| Config | Ground scope | 3 mm | 100 mm | RMS mm | Time, windowed / full-dome min | Drone min | Drone captures flown / planned | 3 mm at 15 / 30 min | Cost USD | Sensors | Min drone gap m |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 Spot | all it reaches | 72.9 % | 93.8 % | 1.34 | 16 / 60 | – | – | 15 / 45 % | 269k | 9 | – |
| 1 Spot + 1 Spirit | D27 split | 74.6 % | 93.8 % | 1.39 | 30 / 120 | 30 | 502 / 653 (pack ran out) | 15 / 53 % | 326k | 11 | – |
| **1 Spot + 2 Spirits** | D27 split | **76.2 %** | **94.7 %** | 1.25 | 23 / 120 | 23 | 653 / 653 | 15 / 56 % | **383k** | 13 | 0.79 |
| 1 Spot + 1 Spirit, drone on residual | all it reaches | 74.7 % | 94.5 % | 1.46 | 26 / 60 | 26 | 399 / 399 | 15 / 48 % | 326k | 11 | – |

The guy wires are in the mesh, but the drone's obstacle sensing (D30) is not simulated; zero contacts here means the planner's keep-out held, not that wires were detected.

**Rocket stage (27 m, lying), placement a.** Spot alone: 45.5 % at 3 mm / 76.8 % at 100 mm, 10 / 39 min. The Spot + Spirit run ran out of memory three times (≈14 GB, even with captures thinned to 2 mm and 4 mm), so there is no drone result for it. Next: stream captures to disk per drone instead of holding them.

## M400 cross-check (earlier drone pick), feature-rich objects

**Concave machine (Perseverance rover), placement a**

`fleet_sim.py --case concave-machine` · `results/concave-machine.json`

| Config | Ground scope | 3 mm | 100 mm | RMS mm | Time, windowed / full-dome min | Drone min | Drone captures | 3 mm at 15 / 30 min | Cost USD | Sensors | Min drone gap m |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 Spot | all it reaches | 49.0 % | 96.3 % | 1.03 | 13 / 126 | – | – | 17 / 26 % | 269k | 9 | – |
| 2 Spot | all it reaches | 49.0 % | 96.3 % | 1.03 | 8 / 45 | – | – | 32 / 46 % | 424k | 10 | – |
| **1 Spot + 1 drone** | D27 split | **57.2 %** | **97.3 %** | 1.05 | 13 / 126 | 13 | 186 | 41 / 46 % | **308k** | 11 | – |
| 2 Spot + 1 drone | D27 split | 57.2 % | 97.3 % | 1.05 | 13 / 45 | 13 | 186 | 47 / 54 % | 463k | 12 | – |
| 1 Spot + 2 drones | D27 split | 57.4 % | 97.3 % | 1.02 | 13 / 126 | 9 | 181 | 41 / 47 % | 347k | 13 | 0.38 |
| 2 Spot + 2 drones | D27 split | 57.4 % | 97.3 % | 1.02 | 9 / 45 | 9 | 181 | 47 / 54 % | 502k | 14 | 0.38 |
| 3 Spot + 2 drones | D27 split | 57.4 % | 97.3 % | 1.02 | 9 / 30 | 9 | 181 | 52 / 57 % | 657k | 15 | 0.38 |
| **1 Spot + 1 drone, drone on residual** | all it reaches | 56.1 % | 97.0 % | 0.95 | 13 / 126 | 9 | **87** | 34 / 40 % | 308k | 11 | – |
| 2 Spot + 1 drone, drone on residual | all it reaches | 56.1 % | 97.0 % | 0.95 | 9 / 45 | 9 | 87 | 44 / 54 % | 463k | 12 | – |

Times include the survey flight (2.4 min) and every robot's return home. Drone-only footprint pose error with cameras + ICP + anchor: 8–11 mm RMS, 15–20 mm p95; the drone's share at 3 mm 66–70 %. Zero contacts in every configuration.

**Guyed mast, M400:** Spot alone 72.9 % / 93.8 %; Spot + 1 M400 76.7 % / 94.7 % (14 min flight, 133 captures); + 2 M400 77.8 %; drone on residual 75.0 % with 87 captures. Two M400s came within 0.38 m of each other on the rover and 4.8 m on the mast.

## 787 (stress case, timing only)

`fleet_sim.py --case b787 --timing-only` (structured-light raycasts skipped: ~16k captures do not fit in memory; flight, battery, return home and collision model unchanged). Ground alone (one Spot, D27 split, 20 stations, measured): 60.1 % at 3 mm / 87.1 % at 100 mm; 86.5 % of ground-owned surface at 3 mm, 26.5 % of drone-owned. Ground time 48 / 253 min (windowed / full dome) with one Spot, 26 / 135 with two, 18 / 53 with three.

**Ascent Spirit, one battery pair per drone** (`results/b787-timing-spirit-motioncam-l.json`; one Spot):

| Spirits | Drone captures flown / planned | Share of plan | Drone clock | Cost USD | Sensors | Min drone gap m | Contacts |
|---|---|---|---|---|---|---|---|
| 2 | 909 / 16,211 | 6 % | 43 min | 383k | 13 | 29.2 | 0 |
| 5 | 2,698 / 16,218 | 17 % | 43 min | 553k | 19 | 1.9 | 0 |
| 10 | 5,562 / 16,214 | 34 % | 43 min | 837k | 29 (over) | 0.2 | 0 |
| 20 | 11,077 / 16,218 | 68 % | 43 min | 1.40M | 49 (over) | 0.3 | 8 |
| 30 | 15,226 / 16,214 | 94 % | 43 min | 1.97M | 69 (over) | 0.2 | 22 |

One Spirit with docked battery swaps (`results/b787-timing-dock-spirit-motioncam-l.json`) needs 15.2 h and 22 swaps for the whole plan. Drones 2..M idle on their pads during the 12 min survey, which is why the clock is 43 min for a 30 min flight. At 20+ drones the pad row runs past the hall and the band split crowds the drones; those contacts are an artefact of this sketch's layout, not a planned fleet.

**M400 cross-check** (`results/b787-timing*.json`, one pack per drone unless noted): 1 drone 343 / 14,223 captures; 5 drones 2,758; docked swaps 12.4 h for one drone, 3.7 h for four, 2.5 h for six (over the sensor limit). The drone-platform thread's earlier 4.4 h single-drone extrapolation was about 2.8× low (12.4 h vs 4.4 h; its slab ran at 32 s per m², not 12.5).

## Recommendation

- **Buy for the object, and lead with ground-friendly ones.** For compact feature-rich objects: **one Spot + one Spirit** ($326k, 11 sensors; rover 60.1 % at 3 mm, 97.8 % at 100 mm, drone flight 7 min). For tall ones (the mast): **one Spot + two Spirits** ($383k, 13 sensors; 76.2 % / 94.7 %), because one pack cannot finish the top. So "2+ Spirits" is right, sized by tall real objects, not by the 787.
- **Plan the drone onto the ground robot's residual.** It halves the drone's captures for 1–2 points at 3 mm, and on the mast it fits the job into one pack. This is the default the design.fleet module should sweep from.
- **First engineering lever: TLS scan windows**, then Spot's battery. Windowed X9 scans take one Spot from 126 to 13 min on the rover and from 253 to 48 min on the 787 with no extra hardware.
- **The 787 is a stress case, not a sizing case.** It needs about 30 one-pack Spirit sorties; the 20-sensor limit allows 5 drones with nav cameras (17 % of its drone share). Finishing it would need docked recharges (15 h with one Spirit) or a coarser plan for smooth skin.

## Limits and next experiments

1. Drone-drone separation is checked at capture times only. Two drones on the 3 m rover came within 0.4–0.5 m: use one drone per object under ~10 m, or band buffers and time-sharing at band boundaries. Next: a separation term in the band split, checked on full trajectories.
2. Ground robot vs drone interference is not checked (the drone never flies under the object, so overlap is limited to the 3–6 m side band).
3. Coverage at a clock time reuses the final drone poses; a partial run would register slightly worse.
4. Held-out placements (b) not run. Next: the rover and the rocket stage at placement b.
5. The Spirit's survey flight uses the Sim's lidar model; whether the Spirit carries a survey sensor (and whether it counts toward the 20) is the drone thread's call.
6. design.fleet's sweep should score configurations with the planner's own estimate first and Judge only the Pareto front; this sketch Judged everything.

## Reproduce

```
uv run --locked python tools/run_case.py --case concave-machine --placement a --out runs/cases
uv run --locked python tools/mobile_run.py --case concave-machine --arch G1 --access ground --envelopes runs/cases --out runs/fleet/ground
uv run --locked python tools/mobile_run.py --case concave-machine --arch G1 --access all --envelopes runs/cases --out runs/fleet/ground
uv run --locked python agents/research/fleet/fleet_sim.py --case concave-machine \
    --ground-run runs/fleet/ground/concave-machine/G1-ground --ground-run-all runs/fleet/ground/concave-machine/G1 \
    --configs 1x0,2x0,1x1,2x1,1x2,2x2,3x2,1x1:min,2x1:min
uv run --locked python agents/research/fleet/report.py agents/research/fleet/results/concave-machine.json
```
Spirit runs add `--config spirit-motioncam-l --fixes navcam` (long objects also `--thin-m 0.004`). Config syntax: `NxM` = N Spots, M drones on the D27 split; `NxM:min` and `Nx0` use the `--access all` ground run, and `:min` sends drones only to the ground plan's residual. `--power dock` swaps batteries instead of one pack per drone. `--timing-only` skips the drone raycast.
