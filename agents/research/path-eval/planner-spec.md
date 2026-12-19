# Scan planner spec (ground-drone stage)

Status: as built on main 91adc77 (12/18 ~10:20 PT). Owner: Claude path-eval thread. Evidence: [README.md](README.md). Conventions, not law. Code: `src/hangar/system/acquire/{ground,drone,fleet,deconflict}.py`, `src/hangar/system/ground/plan.py`, `src/hangar/system/experiments/aerial/plan.py`.

## Goal

Within one time box (one drone battery, ~30 min, every robot back at the SE home), maximise 3 mm surface coverage of an unknown object, with zero contacts, in as little time as the coverage allows (time is 20 % of the score; nothing yet stops early when coverage per minute falls). Planning reads public data only: hangar map, envelope (fixed cameras), `scan_targets.json`, catalog values, and its own earlier measurements. It never reads the object or Sim truth.

## Inputs

| Input | Used for |
|---|---|
| Envelope (0.5 m cells: ruled out / candidate / unresolved) | target faces, keep-out, free space, search box |
| `scan_targets.json` | keep-out margin, per-target value (drone cut) |
| Hangar map | collisions, floor routes, roof/crane limits |
| `platforms.json` (stage config) | robot counts, time box, scanner and airframe values, opt-in keys |
| Ground `residual.json` (written before Spot moves) | the drone's share: faces Spot won't see densely |
| Drone round-0 lidar survey | coarse map for drone stances and keep-out |

## Pipeline

1. **Robot choice** (`fleet.py`, opt-in `ground.fleet.auto`). Probe the ground planner with every envelope face. The drones stay home if the drone-able surface it leaves (up-facing above head + one cell, or above 5 m) is under 1 m². Spot stays home if under 15 % of faces are ground-only and at least 60 % are above 5 m. The result goes to `ground/fleet.json`.
2. **Ground (Spot + VZ-600i)** (`ground/plan.py`). Targets are exposed faces of candidate cells plus unresolved cells within 2 m, at most 4,000 sampled. Stations sit on a 2 m floor grid, collision-free and reachable from home. Visibility is a raycast. A face is "dense" at ≤ 4 mm expected spacing. Selection is greedy by new dense faces per second (window scan + setup + walk), re-toured on a 0.5 m floor grid with the walk home, inside the box. With `fill`, selection is by gain in view quality, 1 − Π(1 − q) with q = min(q_max, 1.5 mm / spacing), so Spot keeps adding closer and second views until the box is full. `fill: "solo"` applies fill only when the drones stay home. Each station gets the smallest az/el window over its seen faces.
3. **Drone survey** (round 0). Lidar ring 3 m outside the candidate search box at 2 m over its top, plus one pass along x at the box's centre y (not a full lawnmower: wide tops are under-mapped), split across drones. Each drone leaves its pad straight up to the return height (18.5 m).
4. **Drone detail** (round 1, `drone.py` + `aerial/plan.py`). Targets are surface points from the coarse map, kept if overhead role (up-facing or above 5 m) and not ground-dense in the residual, plus 10 % anchor targets on the 3–6 m band. Stances use a fixed 45° mount, with heading the only free variable: facing the normal, facing outward, then 8 headings. Each stance must be clear of the coarse map, the hangar and unseen space, and have a clear sky column. Targets are split into strips along the box's long side, one per drone. Tours are nearest-neighbour within a strip; blocked moves go up and over. The densify ladder (spacing 1 → 0.4×, up to 3 views) keeps the densest plan that fits the battery uncut, else value-cuts.
5. **Deconfliction** (`deconflict.py`). The fleet's plans are timed with the planner's own leg model. A later drone holds in place, or climbs to the return height, holds and descends, so centres stay ≥ 2 m apart. A planned conflict on a scan leg is never flown: the hold is retried at 4×, else the capture is dropped and the next leg detours over the top. A blocked exit climbs and holds high. Not covered: non-scan legs (survey lidar, climbs) and an exit where holding high is no better are still flown with the conflict reported; the first drone is never moved. Every leg is stamped with `not_before_s`.
6. **Stopping rule.** Ground stops when no station adds dense faces (or quality gain under 0.1 % of faces with fill), at 20 stations, or when the box is spent. Drone stops at the end of its tour or its battery (80 % of pack less the survey). The mission ends when the slower robot is home.

## Opt-in keys (default off)

Default since 505cb08: `ground.fleet.auto` and `ground.fill: "solo"`. Still opt-in: `ground.fill_quality_max`, `drone.work_height: "local"`, `drone.airframe.two_opt`, `drone.max_captures_per_m2`, `drone.cross_over_unresolved`.

## Measured (placement a, 3 mm)

Old default (c72d0dd): small 66.6, concave 69.2, mast 85.2, rocket 53.6, 787 36.0 %. New default (fleet auto + fill "solo", 505cb08): small 70.1 % (Spot alone), the rest unchanged. Before the sourced 10 s VZ stop time (fc1d42d); the overnight lead reruns on the frozen tree. Fill with q_max 0.8 on every case (envelope thread, d49cbc3): small 71.7, mast 86.3, concave 70.4 %, 0 contacts. Rocket and 787 not yet run.

## Known weaknesses

1. **Targets come from the envelope hull, not the object.** A 0.6 m object gets a 4.5 m hull. Spot sizes its work from hull faces and stops early when the envelope tightens (exact-window fix: small 66.6 → 46.4 %). Fill with q_max < 1 is the current mitigation.
2. **Drone search box = candidate bbox.** It shrinks with a tighter envelope and ignores unresolved cells above it. The crossing at 2 m over the candidate top hit the mast whip once (opt-in `cross_over_unresolved` fixes it, −0.9 pp). Thin parts the fixed cameras can't see are missed outright: on the edge-case antenna cart (4.7 m tall) the search box tops out at z 1.75 m and the upper dipole is never scanned. Padding the box from unresolved cells won't help where the carve rules the whip's cells out; it needs a minimum box height or a lidar pass above the box.
3. **Separation is planned, not live.** Avoidance stops make a drone late, and nothing re-times it (rocket a 0.99 m; mast fill trial 0.81 m, no contact).
4. **Strip partition fights tour improvement.** 2-opt and a low work height shorten tours by 10–25 % but break the one-way sweep that deconfliction relies on (rocket: two contacts). The drones still climb to 18.5 m to hold, so 40–58 % of drone path is vertical on concave.
5. **60 % of drone targets have no stance on lattices** (mast: coarse map plus fixed 45° mount).
6. **Greedy everywhere.** Set cover, nearest-neighbour tours and the densify ladder are one-pass heuristics, with no look-ahead or joint Spot + drone optimisation of who covers what.
7. **Spot's invisible obstacles.** It touches a guy wire on the mast, because nothing sensed it.
8. **Three reach numbers.** Spot owns sides up to 6 m (`ground/plan.py` `ground_reach_m`), while the fleet rule and the drone use 5 m, so 5–6 m sides are double-assigned and the fleet's ground-only share is approximate.
9. **Open loop.** Spot plans once (round 0) and never re-plans from its own measured cloud.
10. **Memory cap on the ladder.** `drone.max_captures` (700 legs per round, all drones, bf19bca) keeps drone localize under the hosted 12 GiB (antenna cart peaked at 12.7 GB). Gate cases use at most 675 legs, so it doesn't bind there.
11. **Fixed fleet size.** Two Spirits fly whenever drones fly, even when the box is too small for two strips 2 m apart.

## Next (after the freeze, falsifiable)

- Fill q_max 0.8 on all five cases: default if no case drops and contacts stay 0.
- Drone count from strip width (1 drone if the box's long side is under ~6 m): concave and small-b.
- Live separation: re-time holds from Sim-side progress, or a hold-at-altitude handshake.
- Size the drone search box from candidate ∪ unresolved over the footprint, with a floor extent.
- Raise the search box top to the highest VZ return over its footprint from ground round 0 (System-legal), and space captures by footprint, not the dense ladder. Test: antenna cart (edge-cases, 8,-12 yaw 25; box top 1.75 m, object 4.7 m, upper dipole 0 %, 1,146 legs at z 1.2-1.9 m) plus the five gate cases.

## Independent review (12/18 ~10:30 PT, read-only, against main 91adc77)

The spec text above is corrected for its findings (survey pass, headings, which conflicts are still flown, reach numbers, time in the goal). Its ranked waste and upgrades, kept here for the next owner:

1. **Spot's scan windows cover every face it sees** (cos > 0.2, out to 100 m), not just the faces it adds (`ground/plan.py` `scan_window` over `seen`). VZ time scales with azimuth width, so this costs ~20–40 s per station. Upgrade: windows over contributed faces only, then recompute `station_s`. Expect 2–4 more stations per box. No contact risk.
2. **The ground-to-drone hand-off matches nearest sampled hull face by position only** (`aerial/plan.py` `residual_targets`). On large envelopes it drops tops next to dense sides. Upgrade: raycast from Spot's planned stations to each drone target.
3. **Drones climb to 18.5 m for entries, holds and detours**: 40–58 % of drone path is vertical.
4. **The densify ladder re-shoots targets that already have stances** while ~60 % of lattice targets have none. That battery would do more as a second look angle or a lower standoff on the stanceless targets.
5. **Compute.** `_greedy_budget` rebuilds a floor grid and runs Python Dijkstra for up to 8 trial tours per pick. The fleet probe plans everything twice. Visibility raycasts run three times. Caching cuts planning from minutes to seconds.
6. **Safety.** Plan separation at 3 m until it is live (the default rocket already flew 0.99 m from a 2 m plan). Accept 2-opt only when deconflict reports 0 unresolved. Role "all" `_route` can fly through when nothing clears within 6 m and ignores the hangar map and FreeSpace (drones-only fleet choice). With `work_height: local`, sky columns are checked only to the local height, but holds climb to 18.5 m.
