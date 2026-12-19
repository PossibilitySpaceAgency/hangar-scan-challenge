---
id: sim.cameras
part: sim
stage: envelope
status: experimental
track: core
owner: codex
inputs: [installation, hangar map, object mesh, placement, faults]
outputs: [measurements, private run data]
depends_on: [kernel, artifacts, site]
spec: ../../../../docs/design.md#gmr-hsc-ui
serves: [SHELL.dock, SHELL.dock.pose, SHELL.dock.crane, SHELL.dock.faults, ENV, ENV.SEN.prof, ENV.RUN, ENV.RUN.in]
tests: [tests/test_scan_pipeline.py, tests/test_system_carve.py]
---
# Fixed-camera change masks

Up: [hangar](../../) · Spec: [design § GMR-HSC-UI (Sim dock)](../../../../docs/design.md#gmr-hsc-ui) · [design § The firewall](../../../../docs/design.md#the-firewall)

**Purpose.** Turn one installation, the map and one placed object into per-camera change masks (`Measurements`).

**Contract.** Inputs: `Installation`, a `HangarMap`, the object mesh posed in the world frame (metres), `Faults`, a seed and a downsample factor d. Output: `Measurements` with one uint8 mask per camera at (height // d, width // d). Mask pixel (i, j) samples the ray through the centre of its d × d block. Occlusion also affects visible static landmarks. Only measured pixels and feature IDs accompany the masks. The caller writes the true placement and faults to `private.json`.

**Behavior.** Two range images per camera: background (map, crane where the map has it) and capture (map + object, crane at `Faults.crane_capture_x_m` if it moved). A pixel is CHANGE when the range differs by more than max(0.05 m, 1 % of range), NO_DATA when both rays escape. Faults: lost camera (all NO_DATA), pose drift before both frames (`drift_deg`) or after the reference (`capture_drift_deg`), random flips, crane moved.

**Reported crane position.** `meta.crane_x_m` holds the bridge position at the background and capture frames, as a crane controller would report it, with assumed σ 0.05 m noise. This is a measurement, not truth.

**Assumption.** Range change stands in for appearance change on plain matte surfaces (graded `assumption`). Lighting, shadows, exposure and texture are not modelled. Contact edges thinner than 5 cm against the floor or a wall do not register.

**Owns.** P2 (fault propagation, with the envelope), E1 input side.

**Limits.** One ray per mask pixel; no partial-pixel coverage, so features thinner than a mask pixel can vanish.


**Paired drift check.** Run `python -m hangar.pipeline case --case b787 --placement a --faults --out runs/drift-a` and `python -m hangar.pipeline case --case empty --placement a --out runs/drift-empty` with fresh output paths. Compare the two nominal cases against each matching 1° yaw fault on camera index 5. Repeat with `--min-contradictions 2` to evaluate the alternative carve. Only the Sim fault log records drift. The crane-unreported control moves the bridge and omits both position reports (`missing_crane_telemetry`), leaving masks unchanged relative to a reported move. The absent measurement is visible to System, the new position stays private.

**Visual calibration assumptions.** Nominal map rays on a 14 × 10 grid define recognizable landmarks, excluding the crane. Both sides reconstruct the same atlas from the public map. Sim perturbs each mount with 5 mm and 0.02° yaw/pitch standard deviations before applying faults. In each frame it projects visible atlas points with independent 0.5 mm feature localization jitter and 0.3 px image noise, rejecting range mismatches over 10 mm. These are synthetic observations. Reliable feature identification on bare surfaces needs validation or installed markers.
