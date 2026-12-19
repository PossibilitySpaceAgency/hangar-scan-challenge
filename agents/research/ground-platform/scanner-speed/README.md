# Is Spot's scanner needlessly slow per stop? (12/18)

Corey, 12/18 07:41 PT: "Are we sure Spot's sensor needs to be that slow per scan? Can we use one that doesn't need 360?"

**Answer.** The VZ-600i already doesn't scan 360°: each stop scans only a window (mean 39–117° wide, ~25–50 s with start/stop at 3 mm @ 10 m). Two thirds of the ~90 s stop is the **60 s `setup_s` placeholder** in `VZ600I_3MM` (`hangar.system.ground`), which has no source beyond "levelling and targets"; the VZ-600i needs no levelling. Cutting setup to 20 s makes each stop ~40 s faster and the joint scan **2–10 min shorter**, but **3 mm coverage barely moves** (−0.9 to +1.5 pp; +2.1 pp on the mast with a 40-stop cap), because Spot runs out of new target faces, not out of time. Swapping to a non-360 area sensor (Zivid / Photoneo on Spot's arm) would cover less area per second and needs a custom integration. Recommendation: keep the VZ-600i. The sourced fixed cost per stop is ~7–12 s, not 70 s (§ Sourced per-stop overhead); modelling it honestly shortens scans by 5–12 min but costs 0.4–3.2 pp at 3 mm on three cases with today's greedy planner.

## Where the stop time goes (baseline, main 7b13249, placement a, seed 7)

Stop = `setup_s` 60 s + window width × 120 s/360° + 10 s start/stop (derived, `config/sensors.toml` riegl-vz-600i notes).

## Joint runs, 60 s vs 20 s setup (everything else identical)

| Setup | Case | 3 mm | 100 mm | RMS mm | Spot stops | s per stop | mean window az° | Spot end min | Drone end min | Scan ends min |
|---|---|---|---|---|---|---|---|---|---|---|
| 60 s | concave | 69.2 % | 98.6 % | 1.39 | 18 | 91 | 62 | 29.9 | 17.6 | 29.9 |
| 20 s | concave | 69.7 % | 98.5 % | 1.57 | 20 | 52 | 65 | 20.1 | 17.6 | 20.1 |
| 60 s | small | 66.6 % | 100.0 % | 1.69 | 10 | 86 | 49 | 16.9 | 9.9 | 16.9 |
| 20 s | small | 65.7 % | 100.0 % | 1.51 | 11 | 43 | 39 | 10.3 | 11.5 | 11.5 |
| 60 s | mast | 85.2 % | 94.3 % | 2.17 | 14 | 109 | 117 | 28.5 | 18.0 | 28.5 |
| 20 s | mast | 86.7 % | 94.3 % | 2.53 | 20 | 68 | 113 | 26.3 | 20.4 | 26.3 |
| 60 s | rocket | 53.6 % | 82.9 % | 2.27 | 15 | 92 | 66 | 26.9 | 21.3 | 26.9 |
| 20 s | rocket | 53.2 % | 83.2 % | 2.69 | 15 | 53 | 68 | 16.9 | 21.3 | 21.3 |

Baseline reproduces the c72d0dd joint numbers in `agents/research/joint-runs/` exactly. 20 s with a 40-stop cap (`ground-drone-m40.json`): concave identical to the 20-stop run (the time-boxed planner `_greedy_budget` stops when no candidate adds a new dense face, not at the cap). Mast with the 40 cap: **87.3 % / 94.3 %, 23 stops, Spot ends at 29.8 min** (+2.1 pp over baseline), the only case where the faster stops bought coverage, because mast had hit the 20-stop cap.

Read:
- Spot is not time-bound on ground-friendly objects once stops are fast. The planner stops when every ground-owned face has one dense view; extra box time only helps if the planner spends it on second views (the open "second views" experiment in `joint-runs/README.md`, planner owned by the "Fix scan path planning and robot choice" thread).
- The drone's finish moves too because it plans from the ground plan's predicted residual: different Spot stops leave it different faces.
- On small and rocket the drone becomes the slower robot, so the scan ends with the drone.
- RMS rises 0.2–0.4 mm with 20 s setup on concave, mast and rocket: the cheaper stops change which stations win (more, sometimes farther). Not diagnosed.
- 3 mm stays view-bound (see `agents/research/accuracy/README.md`: zero-error ceiling), so scanner speed isn't the lever for the 3 mm score.

## Sourced per-stop overhead (Corey 12/18 08:52 PT: "Why 20s setup? Get a more accurate estimate")

The model charges each stop `setup_s` 60 s + `window_overhead_s` 10 s = 70 s fixed, plus the window sweep. Part by part:

| Part | Estimate | Source |
|---|---|---|
| Spot stops and settles | 2–5 s | **Assumed**: no published Spot settle time found |
| Levelling / tilt | 0 s | VZ-600i has a built-in 3-axis accelerometer and gyro; tilt accuracy ±0.008° within a ±5° tilt range ([datasheet](https://www.riegl.com/datasheet_VZ-600i)). Spot standing on a hangar floor is inside ±5°, so no levelling step; tilt is measured |
| Scan start/stop | ≤ 5 s | Datasheet: "5 sec scan time for low resolution overview scans", a whole 360° scan including start and stop. The 10 s in the model is conservative |
| Registration | 0 s on the critical path | Datasheet: "automatic scan data registration as background process while scanning". ROS 2 driver: registration runs after acquisition as a background task, a coarse `pose_fast` comes "a few seconds" later ([ros-riegl-vz README](https://github.com/riegllms/ros-riegl-vz/blob/master/riegl_vz/README.md)). Spot can walk on. System uses fiducial resection anyway |
| Wall targets | 0 s, inside the window | ROS 2 driver `reflector_search`: "automatic reflector search with every scan data acquisition", no separate fine scan. Measured here (`fiducials_in_window.py`, `fiducials.txt`): on the baseline plans, 55 of 57 windows already hold ≥ 4 facing, unoccluded fiducials (median 8–41); the other 2 need ≤ 4° wider (~1.3 s) |
| Cross-check | ≤ ~25 s for everything outside the scan | Datasheet: "up to 66 scan positions per hour (including scan and image acquisition with real-time on-board registration)" = 55 s per position with a person carrying a tripod, of which Panorama_6mm is < 30 s |

**Estimate: ~7–12 s fixed per stop** (settle + start/stop), against 70 s modelled and 30 s in the 20 s run above. Caveats: Spot settle is assumed; reflector centres from in-window points at 0.3 mrad are assumed as accurate as Sim's target model (`target_sigma` in `src/hangar/sim/ground/execute.py`); the fiducial count casts the object only, not hangar structure. Joint runs at 10 s fixed (`setup_s` 5 + `window_overhead_s` 5) are in the next table.

Joint runs at the sourced ~10 s fixed (`setup_s` 5, `window_overhead_s` 5), five cases, against baseline (60 + 10 s); 0 contacts except mast's existing 1 Spot guy-wire touch in both:

| Case | 3 mm base → 10 s | 100 mm | RMS mm | Spot stops | Spot end min | Scan ends min |
|---|---|---|---|---|---|---|
| concave | 69.2 → 69.6 % | 98.6 → 98.6 % | 1.39 → 1.74 | 18 → 20 | 29.9 → 13.3 | 29.9 → 17.6 |
| small | 66.6 → 65.7 % | 100 → 100 % | 1.69 → 1.51 | 10 → 11 | 16.9 → 6.6 | 16.9 → 11.5 |
| mast | 85.2 → 86.7 % | 94.3 → 94.3 % | 2.17 → 1.95 | 14 → 20 | 28.5 → 19.3 | 28.5 → 20.4 |
| rocket | 53.6 → 53.2 % | 82.9 → 83.2 % | 2.27 → 2.69 | 15 → 15 | 26.9 → 11.9 | 26.9 → 21.3 |
| b787 (stress) | 36.0 → 32.8 % | 86.8 → 89.9 % | 2.17 → 2.76 | 10 → 18 | 29.0 → 29.7 | 30.3 → 29.7 |

Read: the honest timing shortens the scan by 5–12 min on the four ground-friendly objects (the drone becomes the slower robot), but it does **not** pass a "no case below c72d0dd" bar: small −0.9 pp, rocket −0.4 pp, 787 −3.2 pp at 3 mm (787 gains 3.1 pp at 100 mm: Spot spends the freed time on 8 more stops that cover more faces at longer range, and the drone, planning from Spot's predicted residual, is handed fewer). The 3 mm losses come from which stations the greedy rate picks, not from the scanner; not diagnosed further.

## Off-the-shelf alternatives

| Option | Per stop | 3 mm fit | Integration on Spot | Verdict |
|---|---|---|---|---|
| RIEGL VZ-600i windows (current) | ~50–90 s, window only | 3 mm @ ≤50 m accuracy, 1.5 mm precision | ROS 2 driver on Spot CORE I/O + mount: **already a custom integration** (no RIEGL–Spot kit found) | Keep |
| Trimble X9 + Trimble Spot kit | 6:08 full dome at 3 mm, no window API | 2.4 mm-class | Turnkey (the only off-the-shelf TLS-on-Spot here) | Tested 12/17: loses 3–21 pp to VZ in the same box (`../recommendation.md`) |
| FARO Focus Premium (Max) + FARO Trek | 57 s–2:16 full dome by setting; on-device area limits exist but no public control API (LS SDK discontinued 2022) | 2 mm @ 10 m (third-party) | Turnkey via Trek/Autowalk ([FARO Trek](https://www.faro.com/en-in/products/construction-bim/faro-trek/)) | Worth a vendor question: if Trek can run a per-stop area profile, it is off-the-shelf and comparable to the VZ. Not modelled |
| Leica RTC360 / RTC series | ~1:40–2:30 full dome at 6 mm, no window | 1.9 mm @ 10 m | No Spot kit found | Slower per stop, no gain |
| Leica BLK ARC (official Spot payload) | Scans while walking | ±10 mm indoor accuracy ([spec](https://data.leica-geosystems.com/leica-blk/blk-arc/tech-specs)) | Turnkey | Fails 3 mm; navigation/search only |
| Zivid 2+ LR110 / Photoneo MotionCam-3D L on Spot arm (non-360 area sensor) | ~1–2 s capture + arm move, ~0.75–0.86 m² per frame at 1.1–1.25 m | 0.26 / 0.15 mm precision, but Zivid trueness 0.35 % (~1.75 mm over half a frame); pose from arm kinematics needs ICP or targets per frame | Not a Spot payload: custom mount, driver, hand-eye calibration, GPU host | Roughly 0.15–0.2 m²/s vs ~0.3–0.6 m²/s for VZ windows at 3–5 m (estimate); more integration. Only pays for close undersides, which the accuracy thread already set aside after Corey said "I'd prefer for DFx to not have to do custom integration and add more complexity" (a preference, not a Decisions row; [accuracy README](../../accuracy/README.md)). Note the VZ-600i on Spot is itself a custom integration |

Sources: catalogue rows in `config/sensors.toml` (each with its datasheet link), [Leica TLS comparison chart](https://dr.leica-geosystems.com/-/media/files/leicageosystems/products/laser-scanner/tls%20comparison%20chart%201125%20en%20lr.pdf?sc_lang=en), [Zivid comparison](https://www.zivid.com/compare-and-select-3d).

## Reproduce

    agents/research/ground-platform/scanner-speed/run.sh VARIANT CASE [STAGE_CONFIG]   # CASE: concave small mast rocket b787
    .venv/bin/python agents/research/ground-platform/scanner-speed/summarize.py runs/scan/spd

The 20 s variant was a local, uncommitted edit of `setup_s=60.0` → `20.0` in `VZ600I_3MM` (`src/hangar/system/ground/__init__.py`), in a separate copy of the tree. Synthetic engineering checks, not commercial sensor results; VZ window timing is derived, not measured.
