Verdict: at risk — ground-drone submission (main 4152bfc, origin/main e698e17 differs only in agents/COLLAB.md)

# Rules red team: ground-drone submission

**Would a judge disqualify this today? At risk.** I found no instant-disqualification path: no System code reads the object STL, the true poses, the case identity or the Sim's random state, and nothing in the default path is keyed by case. The strongest single reason it is still at risk is Rule 17. Spot and drone-1 start from the same SE home pad, and Sim never checks Spot against a drone. In every committed joint run the two robots occupy the same space at take-off and again when drone-1 lands, and no collision is logged. Meanwhile the write-up says every contact is detected and logged.

Scope: the code firewall, Rule 10 and collisions for `--stage ground-drone`, the hosted service and the lab server. BOM, write-up prose, export and the Readiness panel belong to another thread. I touch them only where they make claims about collisions or evidence.

## Commands run

- `uv run --locked --python /usr/bin/python3.12 python tools/submission/rules_audit.py --run`: 26 rules (0 met, 21 partial, 5 gap, 0 na). 0 with broken evidence. 35 cited tests passed in 113 s.
- `uv run --locked --python /usr/bin/python3.12 lint-imports`: 14 contracts kept, 0 broken (119 files, 264 dependencies).
- `python3 /tmp/rt/sep.py agents/research/joint-runs/*/motion.json`: an ad-hoc script, not committed. It interpolates the committed `hsc.motion/1` tracks every 0.5 s. It flags a sample when a drone centre is within 1.0 m horizontally of Spot and below 1.6 m. That covers Spot's body (radius 0.6 m, height 1.2 m) plus the Spirit sphere (radius 0.4 m). Results are under D1.
- The clone is shallow (102 commits), so the hashes cited as evidence (c72d0dd, 58531aa, 6ac9c6a) can't be resolved here.

## Disqualifying

None found. The traces for attacks 1 and 2 follow.

**Truth reads (Observed, clean).**
- System steps run as `python -I -m hangar.pipeline.system_side` (`src/hangar/pipeline/run.py:47-57`). Each run has a minimal environment and works in a temp scratch folder. That folder is moved to `public/` only after the run, and `private/private.json` is written only in `_finish` (`run.py:255-259`, `run.py:384`).
- The files Sim writes into public are limited to:
  - `obs/station-k/{range.f32,targets.npz,scan.json}` (`sim/ground/execute.py:242-252`)
  - `obs/drone-r/cap-*.npz` holding only `points_local`, `R_est`, `c_est`, plus `meta.json` with index, drone, kind, sensor, t_s, fixes, points and scan (`sim/platforms/drone.py:232-236`, asserted in `tests/test_ground_drone_stage.py:87-116`)
- System's drone stage reads only:
  - `platforms.json`
  - `ground/fleet.json` and `ground/residual.json` (both written by System's ground stage)
  - `scan_targets.json`
  - `obs/`
  - the ground `poses.json`

  See `system/acquire/drone.py:131-153`, `261-275`, `418-420`.
- No System, site, artifacts, catalog or kernel module refers to `runs/`, `.local/` objects or `environ`. The only exception is the published map path in `site/hangar_map.py:24`.
- The hosted service runs the pipeline with `--skip-judge`. It strips `score`, `pose_error`, `placement` and `object` from `run.json` (`service/contract.py:113,126`, `service/runner.py:96-100`).

**Case-keyed behaviour (Observed, clean in the default path).**
- `config/stations/ground-drone.json` has no `fill`, `fill_quality_max` or `fleet` keys. The `fill: "solo"` branch (`system/acquire/ground.py:190`) and `fleet.auto` (`ground.py:138`) are therefore off in the submission.
- No case id, mesh path or object name reaches System. `--stage` carries an import path and `--options` carries only `plan.target_spacing_m` (`pipeline/scan.py:326-328`).
- The hosted argv has no per-object input (`service/contract.py:96-100`). The lab passes a layout and a stage, never a stage config (`lab/jobs.py:136-168`, `203-206`).
- Case names in System appear only in comments (`system/acquire/fleet.py:94-96`, `drone.py:170-172`).

## Rule gaps

**D1. Rule 17: Spot and drone collisions are never checked, and Spot shares drone-1's pad. (Observed, high)**
- `run.py:211-214` says so explicitly: "Cross-robot contact is not checked (the drone stays overhead of the ground robot's floor band)." `sim/platforms/drone.py:142-174` (`separation`) compares drones only with each other.
- Spot's home is `HOME_XY = (36.0, -32.0)` (`system/ground/plan.py:28`). Drone-1's dock is `[36.0, -32.0, 0.0]` (`sim/experiments/drone/configs/spirit-motioncam-l.toml`, `config/stations/ground-drone.json` `home_m`). Drone-1 is placed at dock + 1 m (`sim/experiments/drone/world.py:104`). Spot's body is a 0.6 m radius, 1.2 m tall cylinder (`system/ground/__init__.py:42`). Both leave home at t = 0 (`run.py:333-338`).
- In all five committed runs (`agents/research/joint-runs/{small,concave,mast,rocket,b787}-a/motion.json`), drone-1 and `ground-1` overlap at t = 0–1 s and again when drone-1 lands (for example concave at 1794.5–1795 s, b787 at 1786.5–1787.5 s). By then Spot is parked at home. The `collisions` lists show none of this. Drone-2's pad is 3 m west and stays more than 1.1 m clear horizontally.
- **Fix:** move drone pads off Spot's home (or give Spot its own home cell). Add a Spot-vs-drone check to `separation()` using `ground.timeline` and the drone tracks, logged into the round's `collisions`. Add one test where a drone track crosses a Spot stance.

**D2. Rule 17: Spot's drive home is not collision-checked. (Observed)**
- System puts `return_path` in the plan (`system/ground/plan.py:149`).
- Sim's `execute` iterates only `zip(plan["stations"], plan["paths"])` (`sim/ground/execute.py:240-242`). Nothing under `src/hangar/sim` reads `return_path`.
- `docs/how-a-scan-works.md:26` and `config/writeup.toml:54` ("Any contact along a swept path is detected and logged") overstate this.
- **Fix:** run `_collisions` on `return_path` as a final leg with a `phase: "return"` label.

**D3. Rule 17, D30, Rules 1 and 2: drone obstacle avoidance is omniscient and unlogged, and no product backs it. (Observed)**
- `world.py:120-147` `_avoid` brakes whenever the airframe sphere would come within 0.02 m of anything in the true scene along the whole leg. `avoid_range_m` (20 m, `profiles.py:215`) is only an on/off switch. There is no range limit, no field of view and no minimum detectable diameter, so a 6 mm guy wire is always seen.
- D30 (Law) asks for "a sensor with a stated range and minimum detectable diameter, in the catalog, the Sim and the planner".
- The Spirit catalog entry lists `obstacle_sensing` under `gaps` and says "No vendor rotor guard or obstacle sensing listed: D30 needs an add-on sensor" (`config/platforms.toml:542,549`).
- Avoided events go only to `private()` (`sim/platforms/drone.py:92`, `131-133`). Nothing in pipeline, lab or service reads `avoided`, so suppressed contacts never reach the sim-log, the summary or the viewer.
- **Fix:** pick the avoidance product, or use the Mid-360 already in the installation with its datasheet range and FoV. Enforce range and minimum diameter in `_avoid`. Write `avoided` into the round log and `motion.json`.

**D4. Rules 17 and 9: Sim takes robot geometry and ground timing from System's plan. (Observed)**
- Sim's ground collision body is `Body(*meta["body"])`, where `meta["body"]` is written by System (`sim/platforms/ground.py:69`, `system/acquire/ground.py:157`).
- Spot's mission time is `meta["station_s"]`, `meta["drive_s"]` and `meta["return_s"]`, all computed by System (`ground.py:77-82`, `system/acquire/ground.py:158-174`).
- Sim never measures time from its own executed path and catalog speeds. A planner bug that under-reports the body or the drive time passes silently.
- **Fix:** Sim loads Spot's footprint and speed from the catalog or its own platform table. It recomputes drive time from the executed paths and window time from its own scanner model.

**D5. Rule 17 fidelity: drone-to-drone contact uses approximate tracks and centre spheres only. (Observed for the code; the effect is Inferred)**
- `separation()` interpolates tracks with "times proportional to distance" (`sim/platforms/drone.py:68-69`, `83`). Sim's own clock uses a trapezoidal profile with a stop at every corner (`world.py:189-195`), so positions over time are approximate.
- The sphere is `radius_m` per airframe (`drone.py:161`). It ignores the 0.3 m boom and the scanner sphere that `_check_path` does check against the scene (`world.py:166-168`).
- **Fix:** sample positions from the trapezoidal profile and include the scanner sphere.

**D6. Rule 8: the drone nav-camera fix is truth plus Gaussian noise, not a resection. (Observed, low)**
- `_navcam_fix` returns `c + N(0, sig)` and a noisy true rotation (`world.py:301-333`).
- `fixes["cameras"]` is truth plus 1 cm and is "assumed always triangulable" (`world.py:284-285`). It is published in every capture's `meta.json`, but the default `navcam+icp` doesn't use it (`system/acquire/drone.py:58`).
- Spot's ground resection really is estimated from simulated target observations. The drone's is a parametric stand-in. R8's gap line should say so.

## Rules.toml corrections (owner edits)

| Rule | Current | Finding | Proposed |
|---|---|---|---|
| R17 | partial; gap "Physical contact coverage and viewer display remain unverified" | Cited tests cover only fixed TLS and low G1 obstacles. No test covers drone-to-drone, Spot-to-drone, the return path or avoidance. | Keep partial. Gap: "Spot–drone contact not checked (run.py:211), drone-1 pad = Spot home; Spot return path unchecked; avoidance suppresses contacts unlogged (D1–D3)." Add a test citation once D1 lands. |
| R11 | partial | Same evidence. Object contacts on Spot's return path and drone contacts suppressed by avoidance are invisible. | Gap: add "return path; avoidance events not logged". |
| R6 | partial; gap "The hosted default is F1 fixed-tls at 12 mm" | Wrong. `service/contract.py:131` has `DEFAULT_PIPELINE = "ground-drone"`. | Gap: "Not deployed. Hosted default ground-drone; no hosted-size timing of a ground-drone job yet." |
| R9, B1 | partial; "The paired pipeline still needs an end-to-end run" | Out of date. Five joint runs are committed (`agents/research/joint-runs/*/summary.json`). The evidence still cites only fixed TLS and mobile tests. | Cite `tests/test_ground_drone_stage.py` and the joint-runs summaries. Gap: "re-run at the frozen commit". |
| R10 | partial | Evidence is `test_fixed_tls_http_cli_parity` (F1), not the default pipeline. | Add a test that the ground-drone argv and `ground-drone.json` carry no case id, mesh name or forced fleet keys. |
| R7 | partial | Fair. Also cite `tests/test_ground_drone_stage.py::test_drone_observations_carry_no_truth`. Add the dynamic-import hole (H1) to the gap. | Keep partial. |
| R8 | partial | Fair for ground. The drone fix is parametric (D6). | Add D6 to the gap. |
| B5 | partial; "Placement b has been evaluated" | Held-out placements have been opened and acted on (E2). | Gap: "small-part b opened 12/18 (2e10c31); add fresh unseen placements". |

## Evidence quality

**E1. README results table: no commit or command, and it can't be checked against HEAD. (Inferred)**
- `README.md:15-19` and `docs/how-a-scan-works.md:36-40` quote the c72d0dd joint runs. The summaries are committed, but the PLYs aren't.
- Default-path code has changed since: `system/acquire/deconflict.py` in 2e10c31 and 160c484.
- 2e10c31 says "Placement-a plans unchanged", and that is the only evidence that the numbers still hold.
- The README table should name its commit. Re-run all five cases at the freeze commit.

**E2. A held-out placement was opened and acted on. (Observed)**
- The 2e10c31 commit message reads "Blind pass small b flew a planned 0.72 m conflict (one contact). Now 0 contacts ... 77.1 %". Small-part b is held out in `config/cases.toml`, and code was changed in response to its result.
- `config/writeup.toml:59` still claims discovery "results hold on held-out placements", and B5 already admits placement b was evaluated.
- Mark the opened b placements as spent and add new unseen placements before M3.

**E3. Fleet thresholds were tuned and evaluated on the same cases. (Observed, not in the default path yet)**
- `system/acquire/fleet.py:19-20` says the thresholds are "tuned on the joint-run 3 mm score". The head-height allowance at `fleet.py:92-96` is justified by the drill press's true 3 mm coverage.
- `agents/research/path-eval/README.md` proposes making `ground-drone-fleet-fill.json` the default, accepted on "every placement-a case no worse". Those are the same cases it was tuned on.
- This is generic logic, not per-object settings. If it ships, though, Rule 10 and the brief's unseen-object claim rest on cases it was tuned on. Validate it on unseen placements first.
- The `fleet.ground` / `fleet.drones` force keys (`fleet.py:71-79`) and `drones-only.json` must never be chosen per case for a reported number.

**E4. Write-up claims that contradict code. (Observed; the other thread owns the prose)**
- `config/writeup.toml:39` says the scanner is "fixed 60° down". The config and Sim use 45° (`ground-drone.json` `mount_down_deg`, `spirit-motioncam-l.toml`), as does `docs/how-a-scan-works.md`.
- `writeup.toml:54` says "Any contact along a swept path is detected and logged". D1–D3 contradict this.
- `writeup.toml:60-61` quotes architectures that came before the submission stage (for example "Spot timed as an X9") and cites no artifact.

## Hygiene

- **H1. Dynamic import inside System's process. (Observed)** `pipeline/system_side.py:545-562` calls `load(a.stage)` on whatever import path `--stage` names. `hangar.sim.platforms.drone:SimStage` would import inside System's process, and import-linter can't see dynamic imports. Fix: reject any `--stage` that doesn't start with `hangar.system.`.
- **H2. Mixed run folder. (Observed)** `pipeline/cases.py:84-94` writes `private.json`, `score.json`, `score.npz` and the exposure file into the same folder as System's envelope. `tools/drone_scan.py:383` later reads System input (`_region`) from that folder. System never runs there, but a judge would flag a public/private mix. Fix: use the `public/` and `private/` split that `run.py` already uses.
- **H3. Spot contact timestamps. (Observed)** `_motion` timestamps a Spot contact at the station's arrival time (`run.py:371-375`). The contact can happen anywhere on the leg before it, so the viewer and the log show the wrong time. Log `t` per sample in `_collisions`.
- **H4. Drone payload. (Observed, for the BOM thread)** The Spirit payload derivation (`config/platforms.toml:546`) omits the Livox Mid-360 that the drone Sim flies as its survey lidar. That understates mass by about 0.27 kg, and with it the endurance derate.

## Next falsifiable experiment

Re-run `tools/run_scan.py .local/objects/concave-machine/model.stl --x 10 --y -8 --yaw 30 --stage ground-drone --samples 50000` with a Spot-vs-drone check added to `separation()`. Prediction: at least two Spot-to-drone-1 contacts (take-off and landing) until the pads move. With drone pads offset from `HOME_XY`, prediction: zero, with 3 mm coverage within 0.5 pp.
