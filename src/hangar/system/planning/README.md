---
id: system.planning
part: system
stage: acquisition
status: planned
track: explore
owner: codex
inputs: [envelope, coverage_estimate, installation]
outputs: [scan_plan]
depends_on: []
spec: ../../../../docs/design.md#framed-modules
serves: [SCAN.MOT, SCAN.MOT.plan, SCAN.MOT.path, SCAN.MOT.sum, SCAN.CLD.recov]
tests: []
---
# Acquisition planning (framed, spec only)

Up: [system](../README.md) · Spec: [design § Framed modules](../../../../docs/design.md#framed-modules)

**Purpose.** Choose the next scans from what the system knows so far: the envelope, the measured surface and its own coverage estimate. Never use truth.

**Why it exists.** This is architecture F's loop (broad survey, then targeted precision recovery), and it underlies every mobile architecture (A–D). The submission uses fixed scanners, so its plan is fixed: each scanner area-scans the envelope's candidate regions it can see. That trivial plan is the first implementation of this interface.

**Contract (proposed).** In: `Envelope`, `CoverageEstimate` (the system's own completeness estimate, never the Judge's `Score`), installation or platform profiles. Out: `ScanPlan`, an ordered list of (sensor, pose or station, scan window, mode, expected gain, expected time).

**Behaviour (proposed).** Score candidate views by expected new measured surface per second, discounted by pose uncertainty and travel time. Stop on diminishing returns or the time budget. Record the reason each view was chosen, so the plan can be replayed.

**Acceptance check (proposed).** On held-out placements, at equal simulated time, the planned views recover more of the remaining surface than a fixed round-robin plan (measured by Judge).

**Limits.** The expected gain comes from inferred geometry, which can be wrong about thin and hidden parts. Inferred geometry is never exported as points.
