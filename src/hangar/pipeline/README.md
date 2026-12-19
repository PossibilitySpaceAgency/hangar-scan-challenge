---
id: pipeline
part: shared
stage: orchestration
status: experimental
owner: codex
inputs: [object stl, installation, stage config]
outputs: [cloud, score, run summary]
depends_on: [runs, catalog, sim.cameras, system.envelope, system.scan_targets, judge, sim.scanners, sim.platforms, system.acquire, system.localization, system.fusion, judge.cloud]
spec: ../../../docs/design.md#roadmap-to-submission
serves: [SHELL.found, SUBMIT.local]
tests: [tests/test_scan_pipeline.py, tests/test_stage_sequence.py]
---
# Pipeline: one run, and the acquisition plug-in point

Up: [hangar](../) · Code: [run.py](run.py), [stages.py](stages.py), [system_side.py](system_side.py)

**Purpose.** Run one object end to end in process: Sim renders and executes, System plans, localizes and fuses in an isolated subprocess, and the Judge scores the cloud. The only module besides tools that may import several parts.

**Run it.**

```sh
uv run --locked python -m hangar.pipeline scan OBJECT.stl --x 5 --y 5 --yaw 0   # default stage: ground-drone
uv run --locked python -m hangar.pipeline scan --rejudge --out runs/scan/NAME     # re-score a finished run
uv run --locked python -m hangar.pipeline suite
uv run --locked python -m hangar.pipeline case --all
```

Object STL → Sim cameras → System envelope → acquisition rounds (System plans, Sim executes, System localizes) → System fusion → `public/result/cloud.ply` → Judge (`judge.cloud`: 3 and 100 mm coverage, RMS). `summary.json` has the scores, pose errors, instrument time and wall time. Each step prints one flushed `progress: <step>` line (cameras, envelope, `<role> round N plan|scan|fly|localize`, fuse, judge, coverage map) for the lab Run job. After scoring it writes `coverage-map.{npz,json}` (Judge-side, see judge/cloud); a failure there sets `coverage_map_error` and keeps the score.

**Records.** The CLI uses a unique runs/r/ID/output directory unless the caller owns the record and provides --out. Use a fresh directory for every invocation. The tools/run_scan.py and tools/run_case.py launchers forward to the same entry points. Held-out cases require --held-out. `--spacing-mm` (default 12 mm) applies to the fixed-TLS fallback stage. Camera, scanner and Judge use separate random streams derived from the run seed. --skip-judge leaves scoring to the adapter.

**Spot against the drones.** `cross_robot()` checks Spot (a 1.2 m vertical segment, radius 0.6 m, along the floor paths it walked, timed by distance) against each drone (radius 0.4 m) on the timed tracks every 0.5 s. These are simplified bodies (capsules and spheres, not product meshes) sampled along the trajectories, so a contact shorter than the sample step or by a part outside the body can be missed. Contacts are added to `collisions` and `motion.json`, and the closest gap goes to `ground_drone_min_m`. Evaluation side only. Parked drones count: the ground planner keeps Spot 0.5 m plus its body radius and clearance off the drone pads (`DRONE_PADS_XY`). `motion.json` also lists each drone's avoidance stops (`avoided`).

**Partial results.** report.json contains the sensor index table and instrument timing. A scoring exception sets score_error in summary.json while retaining the report and PLY. A managed record then fails at judge. Missing collision evidence yields null, and collision_rounds_checked records how many rounds supplied evidence. Static setup contacts repeated across rounds count once.

**Isolation.** System steps run as `python -I -m hangar.pipeline.system_side` in a temporary directory subsequently moved to public/. This workspace holds only the map path, installation, measurements, the stage config and observations. Truth (placement, station poses, true targets) lives in `private/` and the orchestrator. Import contracts keep `system_side` and System from importing Sim or Judge. This is separation by process, working directory and import rules, not an OS sandbox: the child runs as the same user and could open `private/` if its code tried to. Code review and the import contracts are what show it doesn't.

**The submission stage: `ground-drone`.** `scan --stage ground-drone OBJECT.stl` runs Spot + RIEGL VZ-600i and up to two Spirit drones in parallel from one envelope ([config/stations/ground-drone.json](../../../config/stations/ground-drone.json)). The drone plans from the ground plan's predicted residual, so neither waits for the other; `scan_time_s.total` is the slower robot, capped by the drone's one sortie. Both clouds fuse in one voxel merge, and the run root gets `motion.json` for the UI. Walkthrough: [how a scan works](../../../docs/how-a-scan-works.md); results: [engineering](../../../docs/engineering.md#ground--drone-stage--2026-12-17).

**Adding an acquisition stage (drone, ground robot).** Register a `StageRef` in [stages.py](stages.py) with two classes, see the docstring there:
- a System-side class with `plan(round, poses) -> ScanPlan | None` and `localize(obs) -> (poses, rejected)`;
- a Sim-side class with `execute(plan, obs) -> log` and `private() -> truth`.

Fixed observations are `hsc.scan/1` folders (`scan.json` + `range.f32`, plus `dirs.f32` for a non-grid pattern), poses are `PoseEstimate` (per sensor, or per scan for a moving platform), all in [artifacts/scans.py](../artifacts/scans.py). Fusion and the Judge then work unchanged. Pose evidence beyond fiducial targets (odometry, SLAM) is the stage's own file under `obs/<sensor>/`.

Ground windows use `hsc.ground_scan/1` with complete bins and one measured pose per stop. See [artifacts](../artifacts/README.md).

**Ordered acquisition.** A drone StageRef with a ground predecessor shares one installation file and sensor budget. The first System writes ground/poses.json (and its planned residual) before the second plans; the ground stage is not fused on its own. The drone System implements fuse(poses, result), which reads the ground returns once and merges them with its own (PLY `platform` keeps who measured each point). Sim truth stays in the parent until Judge. The acquisition suite's --faults option applies ts_offset_mm only to drone Sim and compares both anchor settings. For Judge, drone Sim supplies private footprint_range_m along camera +Z and station_poses keyed by sensor/scan. Judge reports per-capture errors and drone_footprint_rms_mm in the suite. `ground-drone` is the default and submitted stage. `--stage ground` runs Spot alone and `--stage fixed-tls` the fixed-scanner fallback.
