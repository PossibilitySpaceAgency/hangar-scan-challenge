---
id: system.calibration
part: system
stage: scene
status: planned
track: optional
owner: codex
inputs: [hangar map, installation, measurements]
outputs: [pose_estimate]
depends_on: []
spec: ../../../../docs/design.md#framed-modules
serves: [SCENE.cam]
tests: []
---
# Pre-scan calibration check (framed, spec only)

Up: [system](../README.md) · Spec: [design § Framed modules](../../../../docs/design.md#framed-modules)

**Purpose.** Before a scan, confirm that every fixed sensor still sits where the installation says, using only the map and the sensor's own frames. Then either accept the sensor, correct its pose, or quarantine its evidence.

**Why it exists.** In the field a mount gets bumped between commissioning and a scan, and a stale extrinsic silently cuts real surface. Today a single camera's NO_CHANGE rules a cell out (`system.envelope.carve`, `min_contradictions = 1`), so one moved camera can erase part of the object. In the challenge, sensors are validated before scanning, so this is a commissioning and serviceability module, not a scoring one.

**Contract (proposed).** In: map, installation (nominal poses), a background frame per camera (needs Measurements v2, which carries frames). Out: a `PoseEstimate` per camera (pose, 6×6 covariance, residual, status `ok | corrected | quarantined`). Carve reads the status. A quarantined camera's pixels become no evidence (E2).

**Behaviour (proposed).** Render the map's expected edges from the nominal pose. Register the observed background frame to them (edge distance transform, 2 rotations + 1 roll first, since translation is fixed by the mount). Accept below a residual threshold set from repeat runs, correct within a bounded range, and otherwise quarantine.

**Acceptance check (proposed).** Use the paired drift experiment in the ledger (review of 2026-12-17). With capture-only 1° yaw on one roof camera, the 787 keeps ≥ 99.9 % of its surface, the empty hangar has 0 false positives, and the nominal candidate volume grows by ≤ 10 %.

**Limits.** Featureless views (a roof camera that sees only floor) can't constrain yaw. Name them in the report rather than trusting them. A common survey error moves every pose together, and nothing in-scene detects it.
