---
id: sim.scanners
part: sim
stage: acquisition
status: experimental
track: fallback
owner: codex
inputs: [scan plan, station layout, hangar map, object mesh]
outputs: [scan observations, target measurements]
depends_on: []
spec: ../../../../docs/design.md#roadmap-to-submission
serves: [SCAN.SEN, SCAN.SEN.mode, SCAN.PLT.arch.tls]
tests: [tests/test_scan_pipeline.py]
---
# Sim scanners: commercial TLS on fixed stations

Up: [sim](../) · Interface: [pipeline](../../pipeline/README.md)

**Purpose.** Execute a `ScanPlan` with a real terrestrial laser scanner model against the true scene, and measure fiducial targets. The only scanner code that reads the object.

**Sensor model.** Built from the product's `config/sensors.toml` row (default Leica RTC700): range limits, vertical field of view, point rate, catalog spacing settings, random range noise table, range accuracy a + b·r and 10″ angle accuracy, all × 1.5 (`derate`, our assumption: the datasheet holds at 89 % albedo). Per scan: a common range bias for the systematic part of the accuracy; per point: range noise and angle jitter. No return below the minimum range, beyond the maximum, or past 85° incidence (assumption).

**Truth it keeps (Rule 8).** Installed poses differ from the layout by an assumed 30 mm, 0.05° tilt and 2° yaw (1σ). True target centres differ from the surveyed ones by the layout's survey σ (1 mm). Target centres are measured to 75 m with 0.5 mm ⊕ derated angle error. Truth goes to `private/` only.

**Also.** Static collision check of each station against the object (0.3 m clearance), logged for Rule 17. Not modelled: mixed pixels at edges, beam footprint, intensity.
