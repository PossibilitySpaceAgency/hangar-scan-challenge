---
id: system
part: system
stage: envelope
status: experimental
track: core
owner: codex
inputs: [hangar map, installation, measurements]
outputs: [envelope, scan_targets.json]
depends_on: [system.envelope, system.scan_targets]
spec: ../../../docs/design.md#the-firewall
serves: [SHELL.found]
tests: []
---
# System

Up: [hangar](../) · Spec: [design § The firewall](../../../docs/design.md#the-firewall)

**Purpose.** The test-time pipeline. It may read the hangar map, the frozen installation and the measurements, and nothing else (E1).

| Child | Purpose |
|---|---|
| [ground](ground/README.md) | Spot ground scanner and comparison configurations |
| [envelope](envelope/README.md) | Where could the object be? Pass 1 output |
| [scan_targets](scan_targets/README.md) | Group envelope faces and unresolved gaps into observation targets for both platforms |
| [acquire](acquire/README.md) | Acquisition stages: fixed-TLS windows, Spot ground stops, and the drone stage of the ground-drone build |
| [localization](localization/README.md) | Station poses by target resection (Rule 8) |
| [fusion](fusion/README.md) | Scans + poses → object-only PLY with provenance |
| [calibration](calibration/README.md) | Planned: pre-scan check that each fixed sensor is where the installation says |
| [planning](planning/README.md) | Planned: choose the next scans from the envelope and the system's own coverage estimate |
