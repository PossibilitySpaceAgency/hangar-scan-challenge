Verdict: FAIL — claude-ol c9f39b9^..6298116 (OL commits only)

# Handoff review: Claude overnight lead (OL)

**Range.** `c9f39b9^..HEAD` (HEAD 6298116) on main. I reviewed only the commits whose subjects start with "Joint", "Drone stage", "Drone returns", "motion.json", "U6", "Midnight gate" or "COLLAB: OL": c292476, 5a63486, 74b4d56, c40bcaa, 8b8742e, fd80a14, 7978475, c7a6480, 91e7be8, dd16bdf, 4ca0729, 6298116 and c9f39b9. dd16bdf ("Joint run fuses the ground once") matches the prefix but is the PERF thread's commit, made on paths OL lent it. I reviewed it with the rest.

**check.sh.** The caller reports it passed at 6298116, so I did not run it again. Observed: `pytest tests/test_ground_drone_stage.py tests/test_stage_sequence.py tests/test_ground_stage.py` gave 10 passed. The working tree was clean.

## The questions the caller asked

- **System/Sim firewall: clean (Observed).**
  - The drone System stage (`src/hangar/system/acquire/drone.py`) reads only these files from public/: `platforms.json`, the envelope, `scan_targets.json`, `ground/residual.json`, `ground/poses.json`, the ground envelope and observations (through `GroundStage`), `obs/drone-{0,1}` and the map scene.
  - It runs as `python -I` with cwd=public (`run.py:40-50`).
  - In `runs/scan/ol-joint/small-a`, the Sim→System files carry only sensor-side data:
    - `obs/drone-*/meta.json` has the keys `index kind sensor t_s fixes points scan`.
    - The `cap-*.npz` files hold `points_local R_est c_est`.
  - `fixes` are noisy measurements (`sim/experiments/drone/world.py:270-287`). `R_est`/`c_est` are IMU-drifted estimates (`world.py:265-268`).
  - True poses, `on_object`, the track, contacts and avoidance holds stay in `SimStage.truth`. They are written only to `private/private.json` and to `motion.json` at the run root. `motion.json` is evaluation-side, per D25.
  - `tests/test_stage_sequence.py:42` already asserts that no `*private*` file exists under public at drone plan time.
- **Parallel scan-time claim: correct as modelled (Observed).**
  - The ground System writes `residual.json` at plan time (`system/acquire/ground.py:131-137`), before the ground Sim executes. So the drone's round-1 plan depends only on the ground plan, not on what the ground robot observed.
  - `_summary` sums each platform's rounds and takes the maximum across platforms (`run.py:179-189`).
  - Check against the runs: concave-a gives ground 1794.9 s, drone 1313.3 s, total (2 + 1794.9)/60 = 29.95 min. This matches the gate table, and all four rows of the gate table match their `summary.json`.
  - Caveats, all already listed in the gate's Known limits: cross-robot contact is unchecked even though both robots leave the same SE home at t=0, and compute time is excluded. The ground Sim times itself from System's plan estimates (note N5).
- **README/manifest drift: yes, blocking.** See B1 and B2.
- **Tests: they do not pin the new behaviour.** See B3.

## Findings

| # | Finding | Location | Grade | Block/note | Smallest fix |
|---|---|---|---|---|---|
| B1 | The acquire README does not describe the drone stage or the VZ-600i ground switch. Its title is "fixed and ground TLS". The **Ground stage** paragraph names only the X9. The manifest `tests:` omits `tests/test_ground_drone_stage.py`, and `depends_on` omits `system.experiments.aerial`. The parent table still says "Fixed-TLS scan windows". | `src/hangar/system/acquire/README.md:8-15,27`; `src/hangar/system/README.md:26` | Observed | block | Add a "Drone stage (`ground-drone`)" paragraph: rounds 0/1, the inputs it reads (the list above), the densify ladder, value_cut, the envelope crop and the 4-sigma band, and the 90 % ground point budget. Add a `scanner: x9 or vz600i` line. Update the manifest and retitle. |
| B2 | The platforms README describes only the datum fault and the X9 ground adapter. It has no drone `SimStage`, no observation layout (`obs/drone-<r>/meta.json`, `cap-*.npz`), no truth track or motion, and no VZ-600i. "charges the time of every full dome" is now false for windowed plans. The manifest `outputs` and `tests` are stale. `sim/README.md` still lists platforms as "Planned" and experiments as "Parked drone truth sides", although both are live in the submission stage. | `src/hangar/sim/platforms/README.md:8-13,19,29`; `src/hangar/sim/README.md:12-13` | Observed | block | Add a Drone acquisition paragraph covering what goes to System and what stays private, and fix the ground paragraph for `station_s` windows. Update the manifest and the two rows in sim/README. |
| B3 | No test pins the new behaviour. The headline number (`scan_time_s.total` = slower platform) is untested, and so are `_motion`, the obs-file key allow-list (the firewall contract above), the ground Sim's VZ `station_s` timing path, and `summary.object` (U6). The new test file checks only config agreement and stage registration. | `tests/test_ground_drone_stage.py:13-36`; `src/hangar/pipeline/run.py:168-217,295-340`; `src/hangar/sim/platforms/drone.py:98-101` | Observed | block | (1) A unit test of `_summary` with two fake logs (`platform` ground/drone) that asserts total = 2 + max. (2) A test that drives `SimStage.execute` on a two-leg plan with no object and asserts that the meta.json keys and npz keys are exactly the sets above. |
| B4 | The OL ledger entry has no "current failure" field. It cites `pytest` at 6438c81, not check.sh at the handoff commit. The OL row in Current ownership is stale: it still says "47b86c5 … next: mast, rocket, 787; check.sh; midnight gate note", although the gate note has landed. | `agents/COLLAB.md:41,640` | Observed | block | Update row 41. Add a handoff line with: check.sh at 6298116, the current failure (or "none"), this review's report, and one next experiment (the 787 joint row). |
| N1 | A stale docstring says "until E-7 lands". E-7 is on main (f144ea7, gate-midnight.md:9). | `src/hangar/system/acquire/drone.py:62-63` | Observed | note | Either reword the docstring or test whether the 5 % filter is still needed now that seen-empty clearing exists. |
| N2 | The ground Sim's catalog fallback labels the noise `id=PRODUCT` (X9) for any product that is not in `NOISE`. A future windowed scanner would carry the wrong noise id. | `src/hangar/sim/platforms/ground.py:56` | Observed | note | `id=product`. |
| N3 | `motion.json` collisions list only the drone's contacts. The Spot guy-wire touch on the mast run does not show in the viewer. | `src/hangar/pipeline/run.py:336-337` | Observed | note | Also map `ground["collisions"]` with `vehicle: "ground-1"`. |
| N4 | The ground Sim's elapsed time and timeline come from System's plan estimates (`station_s`, `drive_s`, `return_s`), so Sim does not measure time independently of the planner. The `drive_s` part predates OL. | `src/hangar/sim/platforms/ground.py:77-95` | Inferred | note | Have Sim recompute window time from its own scanner model, or label the time "planner-estimated" in the summary note. |
| N5 | In parallel mode `upper_bound` is set equal to `total`. That is reasonable, but the note does not say so. | `src/hangar/pipeline/run.py:203-206` | Observed | note | Add "no separate upper bound" to the note, or drop the key for the parallel stage. |
| N6 | The config check leaves `noise_m`, `scale_sigma`, `accel_mps2` and `rth_z_m` unchecked against Sim. They agree today (Observed: 0.0005, 0.0016, 1.0, 18.5). | `tests/test_ground_drone_stage.py:20-36` | Observed | note | Add four asserts. |
| N7 | dd16bdf (PERF) also edited `tests/test_ground_stage.py`, `tests/test_stage_sequence.py` and `src/hangar/pipeline/README.md`. These are outside the four paths PERF's ledger row lists, but inside OL's `pipeline/**` claim. | `agents/COLLAB.md:40,635` | Observed | note | Have OL acknowledge in the handoff line. |
| N8 | The ledger records no claim on `docs/design.md` (gate paragraph) or `agents/plan/gate-midnight.md`. | `agents/COLLAB.md:640` | Observed | note | Name them in the handoff line. |
| N9 | The config comment cites "Corey 12/17" without the Decisions row. The quote exists as D39. | `config/stations/ground-drone.json:3` | Observed | note | Write "(D39)". |

The Law check passed. D19, D27, D32, D36–D39 all quote Corey, and gate-midnight.md and the design.md paragraph say "Not law". I found no new debt entries and no dead code in the OL hunks.
