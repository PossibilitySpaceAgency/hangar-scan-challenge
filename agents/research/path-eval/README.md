# Path evaluation and per-volume robot choice

Owner: Claude thread "Fix scan path planning and robot choice" (12/18 PT). Corey 12/18 ~07:30 PT, on a screenshot of the small-part joint run: "These paths for small object are terrible. Need an evaluator. Need to improve/audit planner code. Planner needs to evaluate whether/which bots are appropriate per volume. Small object don't need drones. A tower wouldn't need Spot."

## Evaluator

`tools/eval_paths.py RUN [RUN ...]` (library `hangar.judge.paths`, Evaluation side: reads truth, D25). Per robot: time by phase, horizontal and vertical path, captures, range to the true surface, capture tour over its minimum spanning tree, vertical spikes near the object, height over the object. Per platform (from the fused PLY's `platform` field): 3 mm coverage alone and the marginal gain of each robot, split by surface facing (up / side / down). Flags: robot adds < 2 pp (not needed), climb-heavy (> 35 % vertical), spikes, oversampled (> 40 captures per m² of object), wasteful order (> 1.6x MST), far ground stations (median > 8 m). Thresholds are engineering judgement, not rules. Writes `path_eval.json` into each run.

## Audit (small part a, c72d0dd baseline, 0.35 x 0.60 x 0.90 m drill press, 1.9 m²)

| Robot | Time min | Path m | Vertical m | Captures | Median range m | Tour/MST | Spikes |
|---|---|---|---|---|---|---|---|
| Spot | 16.9 | 144 | 2 | 10 stations | 8.7 | 1.08 | |
| Spirit 1 | 8.9 | 262 | 103 | 117 | 1.35 | 1.89 | 2 |
| Spirit 2 | 9.9 | 289 | 138 | 119 | 1.54 | 1.77 | 5 |

3 mm: union 66.9 %, Spot alone 63.7 %, drones add 3.2 pp. Causes found in the code:

1. **Drone work height = return height.** For the overhead role, entries, sky columns, separation climbs and exits all used `transit_z_m` (18.5 m, under the crane hook) whatever the object's height, so every capture round on a 0.9 m object started with a 17 m descent and holds climbed back to 18.5 m. 40–57 % of drone path was vertical on small and concave.
2. **Densify ladder has no stop but the battery.** On a small object the battery never binds, so the plan goes to 0.2 m spacing and 3 views: 236 captures, 123 per m² of object.
3. **Nearest-neighbour tours** run 1.3–1.9x their spanning tree.
4. **Spot stops when the envelope faces are covered** (17 of 30 min on the small part), from stations a median 8.7 m away; the search hull is 4.5 m wide around a 0.6 m object.
5. **Fleet is fixed.** Two Spirits fly whatever the volume.

## Changes (opt-in by stage config until the joint runs pass)

- `system/experiments/aerial.local_transit` + drone config `work_height: "local"`: work height 2 m (+ airframe radius) over the envelope box, capped under structure; the hall crossing keeps `rth_z_m`.
- Airframe `two_opt: true`: 2-opt on the capture tour (start fixed).
- Drone config `max_captures_per_m2` (25): the ladder stops densifying past this many captures per m² of drone target area.
- Ground config `fill: true` (`PlanParams.fill`): stations picked by gain in view quality (1.5 mm over expected point spacing, capped at 1; face value 1 − Π(1 − q)), so Spot keeps adding closer and second views while the box allows.
- Ground config `fleet: {"auto": true}` (`system/acquire/fleet.py`): before planning, the ground planner is probed with every face; the drones stay home when the drone-able surface it leaves is under 1 m² (up-facing faces up to one cell above the scanner head count as Spot's, since the envelope over-states height by a cell); Spot stays home when under 15 % of faces are ground-only and 60 % are above 5 m (the drones then take every face, role "all"). Writes `ground/fleet.json`. `fleet: {"auto": true, "ground": false}` or `"drones": 0` forces a choice for experiments.

Configs: `ground-drone-paths.json` (drone fixes only), `ground-drone-auto.json` (+ fleet), `ground-drone-auto-fill.json` (+ fleet + fill), `drones-only.json` (Spot forced off).

## Results (placement a, Judge 50k samples, seed 7)

| Case | Config | 3 mm | 100 mm | RMS mm | Scan min | Contacts | Sim min drone gap m | Robots |
|---|---|---|---|---|---|---|---|---|
| small | c72d0dd baseline | 66.6 | 100 | 1.69 | 16.9 | 0 | 2.0 | Spot + 2 Spirits |
| small | drone paths (local height, 2-opt, cap 25) | 67.2 | 100 | 1.87 | 16.9 | 0 | | Spot + 2 Spirits (106 captures, 2 spikes) |
| small | fleet auto | 65.2 | 100 | 2.77 | 19.0 | 0 | | Spot |
| small | fleet auto + fill | **70.1** | 100 | 2.88 | 29.6 | 0 | | Spot (18 stations, median range 5.7 m) |
| mast | c72d0dd baseline | 85.2 | 94.3 | 2.17 | 28.6 | 1 (Spot, guy wire) | 1.97 | Spot + 2 Spirits |
| mast | drone paths + cap 25 | 83.2 | 94.3 | 2.40 | 28.6 | 1 (same) | | cap stopped the ladder at 1 view: −2 pp |
| mast | drone paths (local height, 2-opt) | 85.3 | 94.3 | 2.21 | 28.6 | 1 (same) | 1.84 | |
| mast | **drones only** (Spot forced off) | 22.7 | 51.1 | 2.30 | 28.2 | 0 | 2.46 | 2 Spirits, role all |
| concave | c72d0dd baseline | 69.2 | 98.6 | 1.39 | 30.0 | 0 | | |
| concave | drone paths + cap 25, holds at work height | 68.5 | 98.5 | 1.41 | 30.0 | **1 drone-drone** | 0.80 | |
| concave | drone paths, holds at return height | 69.3 | 98.7 | 1.38 | 30.0 | 0 | 2.0 | |
| rocket | c72d0dd baseline | 53.6 | 82.9 | 2.27 | 26.9 | 0 | 0.99 | |
| rocket | drone paths (local height, 2-opt) | 53.3 | 82.9 | 2.29 | 26.9 | **2 drone-drone** | 0.36 | |

Per-robot marginal 3 mm gain (evaluator): small, drones add 3.2 pp; concave, drones add 21.6 pp and Spot 17.3 pp; mast, drones add 13.4 pp and Spot 53.1 pp.

**Findings.**

- **Towers need Spot (for this mast).** Drones alone reach 22.7 % on the guyed mast. Spot alone reaches 72–74 %. The lattice, dishes and guy-wire anchors are side surfaces low down, which Spot's VZ-600i sees densely from 5 m. The drones' fixed 45° MotionCam can't hold its 1.25 m standoff on a lattice (median 2.9 m), and its coarse lidar map leaves 60 % of targets with no stance. The fleet rule keeps Spot unless under 15 % of faces are ground-only and 60 % are above 5 m. No test object triggers that.
- **Small objects don't need drones** once Spot uses its whole box. With the drones home and Spot filling the box with closer and second views, the small part goes 66.6 → 70.1 %. RMS rises (1.7 → 2.9 mm) because the MotionCam points were the most accurate, and scan time goes from 16.9 to 29.6 min, still within the 30 min box every robot shares. It drops two drones, 236 captures and all flight risk.
- **Drone path fixes are not safe in a two-drone fleet yet.** The lower work height and 2-opt both shorten tours, but the strip partition and planned holds (deconflict) assume each drone sweeps its strip in one direction from a high hold height. 2-opt breaks the one-way sweep (mast: one unresolved planned conflict, 1.84 m). Holds at the work height sit where the other drone works (concave: 0.80 m, one contact). Rocket: 0.36 m, two contacts. Holds now climb to the return height (701e9e5), but 2-opt and the local height stay opt-in and out of the proposed default. A safe version needs separation planned on positions live, or 2-opt constrained to monotone sweeps.
- **The capture-density cap** fixed small-part oversampling but cost the mast 2 pp (it stopped the ladder at one view). With the drones home on small objects, it isn't needed. It's in the code as `max_captures_per_m2`, off by default.

## Proposed default (before the 12:00 PT config freeze)

`ground-drone-fleet-solo.json` = the default `config/stations/ground-drone.json` + `ground.fleet.auto` + `ground.fill: "solo"`, drone paths unchanged. Spot fills its box with closer views only when it works alone, so with both robots the behaviour is the default's. Acceptance (OL's bar): every placement-a case no worse than c72d0dd, with no new contacts. Handed to OL for the flip at 5fbc8da.

| Case | 3 mm | 100 mm | RMS mm | Scan min | Contacts | Sim min drone gap m | Robots |
|---|---|---|---|---|---|---|---|
| small | **70.1** (66.6) | 100 | 2.88 (1.69) | 29.6 | 0 | n/a | Spot alone |
| concave | 69.2 (69.2) | 98.6 | | 30.0 | 0 | 2.01 | Spot + 2 Spirits |
| mast | 85.2 (85.2) | 94.3 | | 28.6 | 1, the same Spot guy-wire touch | 1.97 | Spot + 2 Spirits |
| rocket | 53.6 (53.6) | 82.9 | | 26.9 | 0 | 0.99 (baseline) | Spot + 2 Spirits |
| 787 stress | 36.0 (36.0) | 86.8 | 2.17 | 30.3 | 0, 0 drone-drone | 2.53 | Spot + 2 Spirits |

Brackets are c72d0dd. Only the small part changes: the fleet rule sends the drones home and Spot spends the whole box. Its RMS rises from 1.69 to 2.88 mm because the dropped MotionCam points were the most accurate in the cloud and fill adds farther, more oblique VZ stations. Time rises from 16.9 to 29.6 min, inside the shared 30 min box.

Who decides: System, before any robot moves, from public data only (the envelope from the fixed cameras, the hangar map, the platforms' catalog values): `system/acquire/fleet.py` probes the ground planner and records its decision and shares in `ground/fleet.json`.

Engineering checks on synthetic objects, not commercial sensor results.
