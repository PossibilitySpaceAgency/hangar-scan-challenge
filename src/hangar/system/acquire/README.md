---
id: system.acquire
part: system
stage: acquisition
status: experimental
track: core
owner: claude
inputs: [scan_targets.json, hangar map, envelope, station layout, pose estimates, ground residual, drone observations]
outputs: [scan plan, residual.json, pose estimates, cloud]
depends_on: [system.envelope, system.localization, system.mobile, system.scan_targets, system.fusion, system.experiments, catalog]
spec: ../../../../docs/design.md#roadmap-to-submission
serves: [SCAN, SCAN.PLT.arch, SCAN.PLT.arch.tls, SCAN.PLT.arch.ground]
tests: [tests/test_scan_pipeline.py, tests/test_ground_stage.py, tests/test_ground_drone_stage.py, tests/test_path_planning.py, tests/test_planner_policy.py]
---
# Acquire: fixed TLS, ground and drone stages

Up: [system](../README.md) · Interface: [pipeline](../../pipeline/README.md)

**Purpose.** Turn the pass-1 envelope into area-scan windows for fixed commercial laser scanners. This is the first, trivial implementation of the planned [planning](../planning/README.md) interface: no next-best view, no recovery loop.

**Behaviour.** Round 0 asks every station to measure its visible fiducial targets. Round 1 uses the resected poses: open cells (CANDIDATE, plus UNRESOLVED within 2 m of one) that a station can see past the map are projected into its frame and marked on a 1° tile grid; marked tiles merge into rectangular windows. Each window takes the coarsest catalog setting whose grid spacing at its farthest open cell is at most `target_spacing_m` (default 2.5 mm).

**Inputs it may read.** The map, the envelope, the public station layout (nominal positions and surveyed target coordinates), the catalog datasheet rows and System's own pose estimates. Never the object or Sim truth.

**Limits.** Windows are angular rectangles, so they include background rays. Occlusion by the object itself is not predicted. Area-scan duration is reported as a range: the point count at the catalog point rate (lower bound) and a full vertical mirror turn per column (upper bound), each plus an assumed 5 s per window. Leica does not publish how area scan works.

**Ground stage.** The G1 Spot route uses the scan target clearance and envelope. The ground section's `scanner` picks the X9 (full domes, `ground` stage default) or the RIEGL VZ-600i (`vz600i`, D32: windows via its ROS 2 scan_pattern, timed per window by the [ground](../ground/README.md) scanner model); `budget_min` time-boxes the route, walk home included. The planner clips each window to the sensor field of view. Each stop gets a measured wall-target pose or a rejection. Reproject only localized ranges into the envelope, then use the tiled fuser. Neighbouring measured returns estimate normals. A sightline approximation covers gaps and block edges. See [ground](../ground/README.md) for the planning model and run tests/test_ground_stage.py for the adapter contract.

**Ground point budget.** If the localized windows exceed 70 million rays, probe one ray in each group of 128. Count those passing the map and envelope checks, with one extra hit per 500k-ray block so small regions still get a share. Allocate the 70 million slots in proportion to those estimates. Uniformly sample each block in strata, test 25% extra rays where possible and retain at most its allocation after filtering. The seed is fixed across scenes. The original ray and stop indices survive thinning. The estimate and budget are recorded in fuse.json. This bounds disk use at the cost of some sparse detail. It does not guarantee detection of thin components.

**Drone stage (`ground-drone`, the submission build; [gate](../../../../agents/plan/gate-midnight.md)).** `drone.py` runs after the ground stage's plan in the same run, reading `platforms.json` § drone (nominal airframe and scanner values; `tests/test_ground_drone_stage.py` checks they match Sim's `load_config`). With `drone.count` > 1, survey legs are split contiguously, round-1 targets are split into equal strips across the box's longer side (`partition`), and every drone sweeps its strip the same way from the strip's low end, so neighbours are rarely at a shared edge together. Each drone gets its own budget (usable battery minus its own survey time) and registration chain. `deconflict.py` then times every drone's plan with the planner's own leg-time model and adds the shortest hover (`wait_s`, 2 s steps, at most 180 s) before any leg or flight home that would bring two airframe centres within `drone.separation_m` (default 2 m); the plan meta's `separation` reports holds, conflicts left and the closest planned approach. Holds come out of the 20 % battery reserve; if a held plan would land past the usable pack, that drone drops the last 5 % of its tour and the fleet is re-planned. Every leg is stamped with its planned start (`not_before_s`) so a drone that runs early, for example after an avoidance stop skipped a capture, waits for the timetable. Separation is planned, not live: a drone that stops short in another's path is not rerouted (rocket a: 0.99 m after drone 1's avoidance stops, no contact). Round 0: lidar survey rings over the box around the envelope's candidate regions, each drone leaving its pad (SE home) straight up. Round 1: structured-light captures from the [aerial planner](../experiments/aerial/README.md) on the ground plan's predicted residual (`ground/residual.json`, written before Spot moves, so both robots run at once), overhead role, with the FreeSpace keep-out. It densifies target spacing (1, 0.7, 0.6, 0.5 ×, then 2 views, then 0.5 × with 3 views and 0.4 × with 2 and 3 views) and keeps the densest plan that fits one battery uncut; if even the base plan is over budget, it keeps the highest-value targets (scan_targets `value`). Localize registers captures with the nav camera fixes and overlap ICP. Fuse re-reads the ground returns (at most 90 % of the point budget) and adds drone returns cropped to the open envelope and a 4-sigma map band, capped at the budget the ground leaves (a 1-in-64 pilot estimates the kept count, then uniform thinning; `drone_sampling` in fuse.json), in one voxel merge with platform provenance.

**Robot choice per volume (`fleet.py`, enabled by default in `ground-drone` via ground config `fleet: {"auto": true}`).** Before Spot plans, the ground planner is probed with every face. The drones stay home when the drone-able envelope surface it leaves (up-facing above the scanner head plus one cell, or above 5 m) is under 1 m²; Spot then takes every face. Spot stays home when under 15 % of faces are ground-only and 60 % are above 5 m; the drones then take every face (role "all"). The choice and its numbers go to `ground/fleet.json`, which the drone stage reads. Other path options include drone `work_height: "local"` (work 2 m over the box, not at the 18.5 m return height), `airframe.two_opt`, `max_captures_per_m2`, and ground `fill` (see [ground](../ground/README.md)). Evidence: [path-eval](../../../../agents/research/path-eval/README.md); spec: [planner-spec](../../../../agents/research/path-eval/planner-spec.md).

### Route selection

Reproduce the default [joint route trial](../../../../agents/research/path-eval/codex-routes.json)
with `--stage ground-drone --stage-config agents/research/path-eval/codex-routes.json`.
It reserves 21.3% of a 38-minute pack, leaving 1,794.36 seconds.

- With automatic dispatch, `ground.size_fleet` tests whether one Spirit can
  survey, scan and return on the usable pack when the initial rule requests
  Spot and two Spirits. Explicit count overrides take priority. The forecast
  uses the survey perimeter and commute, 75% extra residual area for overlap,
  two captures per dense tile and a second to reposition between views.
  These are estimates. The separate detail planner checks actual planned leg
  times after the survey and can change spacing. `ground/fleet.json` records
  the estimate and decision. No global optimum is claimed.
- `ground.compact` ranks views by the expected increase in point density per
  second, then shortens the closed floor route using segment reversals.
  The density score saturates at 1.5 mm expected spacing. A distant station
  can still win by seeing hidden faces. Tall, narrow volumes use repeat views, with an
  extra exclusion disk for sparse supports. With `first_views_if_sampled`, subsampled
  hulls use the first-view policy below.
- `drone.low_transit` checks the map and clearance cells between the pads and
  survey area. One aircraft crosses at work height. A pair uses a hold and
  return lane 3 m higher. A blocked or out-of-grid slab keeps the configured
  crossing. The simulator flies the plan's `return_height_m` on the final leg.
  See the [paired comparison](#route-and-fleet-comparison-on-the-rover-2026-12-18).

### Optional joint planning

[coordinated.py](coordinated.py) extends the existing stages. These switches are off
unless set in the stage configuration. See the [trial config](../../../../agents/research/path-eval/codex-policy.json)
and [evaluation](../../../../agents/research/path-eval/codex-review.md).

- With `ground.fleet.auto` and `ground.fill: true`, set `ground.first_views_if_sampled`
  to prioritize new dense views when the exposed hull has more faces than the
  planner can sample. Smaller hulls retain the configured repeat-view policy.
- With automatic fleet selection, `ground.sparse_margin_fraction` requests a margin (extra policy capped at 3 m to preserve pad access)
  on ground clearance as a fraction of the search height when the search cells
  occupy less than 5% of their bounding box and height exceeds both horizontal
  dimensions. This heuristic does not certify clearance from unseen wires.
- For the same sparse shapes, `ground.support_radius_fraction` keeps the base
  outside a disk centred on the median XY of cells at or above the median
  occupied height. Its radius scales with height. Scan targets stay unchanged.
  `support_extra_stations` permits additional views outside the disk within
  the same time budget. With `first_views_if_sampled` active on a subsampled hull, `sampled_max_stations`
  limits stops and `sampled_stop_penalty_s` adds a cost to ranking only. The
  schedule still charges the scanner model's actual time. See the
  [experimental config](../../../../agents/research/path-eval/codex-support.json).
- [Return trial](../../../../agents/research/path-eval/codex-return.json)
  combines `drone.over_sparse_supports` (include unresolved height for sparse
  vertical crossings) with `ground.reserve_pads` under auto fleet selection.
  Spot reserves the 0.4 m radius drone pads on the floor grid throughout the
  mission. If the straight return chord crosses a pad margin, reverse the
  cheapest suffix that gives a clear chord. When none exists the floor route
  still avoids the pads, but the straightened replay can still flag a contact.
- With two nonempty detail strips, `drone.stagger_strips` tries delaying either
  departure in 2 s steps up to 180 s. The planner checks linear tracks through
  landing and uses the existing scheduler to stamp the selected plan. If no shift
  works and the original requires climbs or has a conflict, it also tries reversing
  scheduling priority while retaining each aircraft's own targets, exit and pad.
  The separation report records the selected delay or priority change. It can
  retain the original schedule, including its reported conflicts or dropped views.
  The simulator checks executed paths separately. Delayed flights have no live
  synchronization.

## Route and fleet comparison on the rover, 2026-12-18

Simulated joint pipeline, placement a, seed 7, 200,000 identical Judge draws. The reference used the joint configuration at 5280ea9. The trial at 6c545a5 enabled `ground.compact`, `ground.size_fleet` and `drone.low_transit`. Both ran the 20 ground stations they selected. No contact was logged in either.

| Measure | Original, two aircraft | Trial, one aircraft |
|---|---:|---:|
| Spot walk including return | 161.6 m | 108.1 m |
| Median nominal scanner distance to a sampled true surface | 8.09 m | 5.38 m |
| Ground scan windows including setup | 635.6 s | 804.5 s |
| Ground finish | 797.2 s | 912.6 s |
| Maximum flight altitude | 18.50 m | 4.65 m |
| Summed vertical travel | 365.5 m | 40.6 m |
| Ground-contributed coverage at 3 mm | 52.66% | 57.34% |
| Combined coverage at 3 mm | 68.91% | 69.50% |
| Combined coverage at 100 mm | 98.57% | 98.03% |
| RMS | 1.76 mm | 2.40 mm |
| Mission including cameras | 952.3 s | 1,375.4 s |

Ground contribution scores the fused PLY filtered with `where=("mask", 1)`, including shared voxels. Distances use the nearest of the same 200,000 surface samples at each planned station. Both measures use truth only in evaluation. The shorter walk saved 53.5 s, while closer stations needed 168.9 s more mirror time. One aircraft finished inside the usable 1,824 s pack with no separation holds. Two finished sooner. These simultaneous changes cannot isolate the effect of aircraft count on combined coverage. The next comparison should hold Spot fixed and vary only the aircraft count on a held-out placement.
