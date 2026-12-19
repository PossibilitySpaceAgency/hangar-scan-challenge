---
id: sim.experiments
part: sim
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
# sim.experiments: the drone's truth side (first built as an experiment)

Up: [hangar](../../) · System side: [system.experiments](../../system/experiments/README.md)

**Purpose.** Truth side (Sim) of the drone, used by the `ground-drone` stage.

**Live, still under `experiments/`.** The drone code was parked here on 2026-12-17 and is now the drone side of the `ground-drone` stage, through [sim.platforms](../platforms/README.md). Results: [engineering.md](../../../../docs/engineering.md#ground--drone-stage--2026-12-17).

| Package | Truth side of | Runner |
|---|---|---|
| [drone](drone/README.md) | [system.experiments.aerial](../../system/experiments/aerial/README.md) | `tools/drone_scan.py` |
| [ground](../ground/README.md) (promoted) | [system.ground](../../system/ground/README.md) | `tools/mobile_run.py` |

The Sim/System firewall contracts in `pyproject.toml` still apply here.
