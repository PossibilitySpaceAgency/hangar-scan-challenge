---
id: system.scan_targets
part: system
stage: envelope
status: experimental
track: core
owner: codex
inputs: [hangar map, installation, envelope]
outputs: [scan_targets.json]
depends_on: [system.envelope.carve, kernel.coverage, kernel.raycast, artifacts, site]
spec: ../../../../agents/research/envelope/scan-targets.md
serves: [ENV.RUN.tgt]
tests: [tests/test_scan_targets.py]
---
# Scan targets

Up: [system](../README.md) · [Contract](../../../../agents/research/envelope/scan-targets.md)

**Purpose.** The System envelope subprocess writes `scan_targets.json` beside
`envelope.npz` for both ground and drone planners. Its patches, regions, gaps and volume totals describe the survey footprint. Viewpoint and path checks use clearance evidence. It groups boundary faces by
orientation, neighbour class and 2 m bin. High uncertainty doubles the area
priority. Free hints only check the endpoint against ruled-out space and map
clearance. Planners must still check footprint, inflated keep-out and travel path.

`reach.py` adds per patch `reach {ground, air, ground_coarse}`, `assign`
(ground | air | explore) and `value` (E-6); the file totals value per assignment in
`value_by_assign`. `gaps` are the unresolved components that touch the candidate, cut
into 8 m tiles and ranked by contact area with the candidate, then volume (E-7).

**Test.** Run `python -m pytest tests/test_scan_targets.py`.
