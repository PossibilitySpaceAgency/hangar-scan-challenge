---
id: system.localization
part: system
stage: registration
status: experimental
track: fallback
owner: codex
inputs: [target measurements, station layout]
outputs: [pose estimates]
depends_on: []
spec: ../../../../docs/design.md#roadmap-to-submission
serves: [SCAN.CLD, SCAN.CLD.pose]
tests: [tests/test_scan_pipeline.py]
---
# Localization: target resection

Up: [system](../README.md) · Interface: [pipeline](../../pipeline/README.md)

**Purpose.** Estimate each fixed scanner's world pose from fiducial targets it measured (Rule 8). Port of the deleted `recon/calibration.py` (D29).

**Method.** Weighted rigid fit (Kabsch) of instrument-frame target centres onto surveyed coordinates, weights from an assumed centre error of 0.5 mm + 0.07 mm/m. An evenly spread fifth of the targets (at least 2) is held out as checks. A station is rejected, never given a nominal pose, when fewer than 4 fit + 2 check targets are visible, the spread is under 1 m, the fit RMS exceeds 10 mm or a check exceeds 20 mm.

**Not here.** Registration of moving platforms belongs to the drone thread's `system/registration`; it emits the same `PoseEstimate`, per scan.
