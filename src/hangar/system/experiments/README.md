---
id: system.experiments
part: system
stage: acquisition
status: experimental
track: explore
owner: codex
inputs: [hangar map, envelope]
outputs: [parked scan-stage experiments]
depends_on: [kernel]
spec: ../../../../docs/engineering.md#architecture-comparison--phase-a-2026-12-17
serves: [SHELL.found]
tests: []
---
# system.experiments: the drone's System side (first built as an experiment)

Up: [system](../README.md) · Truth side: [sim.experiments](../../sim/experiments/README.md)

**Purpose.** System side of the drone in the `ground-drone` stage: plan, localize and fuse from the envelope and map only.

**Live, still under `experiments/`.** Parked here on 2026-12-17, now the drone planner behind [system.acquire](../acquire/README.md). Results: [engineering.md](../../../../docs/engineering.md#ground--drone-stage--2026-12-17).

| Package | What it does | Runner |
|---|---|---|
| [aerial](aerial/README.md) | Drone capture planning, nav-camera + ICP registration (total station only as a comparison, D34), fusion; `aerial` is the drone package's System side | `tools/drone_scan.py` |
| [ground](../ground/README.md) (promoted; `tools/mobile_run.py` keeps the old name) | Ground robot station planning, wall-fiducial resection, fusion | `tools/mobile_run.py` |

The Sim/System firewall contracts in `pyproject.toml` still apply here.
