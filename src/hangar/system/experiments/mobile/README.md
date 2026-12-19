---
id: system.experiments.mobile
part: system
stage: planning
status: experimental
track: explore
owner: codex
inputs: [envelope, hangar map]
outputs: [ground target visibility]
depends_on: [system.mobile]
spec: ../../ground/README.md
serves: [SCAN.PLT.arch.ground]
tests: [tests/test_mobile.py]
---
# Ground scanners

Moved to [ground](../../ground/README.md) after GP release. The old path remains for historical references.

**Purpose.** Keep the research target scorer importable until its owner migrates to hangar.system.ground. Run pytest tests/test_mobile.py.
