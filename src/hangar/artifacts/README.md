---
id: artifacts
part: shared
stage: shared
status: experimental
track: core
owner: codex
inputs: []
outputs: [installation, coverage, measurements, envelope, run report]
depends_on: [kernel]
spec: ../../../docs/design.md#code-structure
serves: [SHELL.found]
tests: [tests/test_artifacts.py, tests/test_run_report.py]
---
# Artifacts

Up: [hangar](../) · Spec: [design § Code structure](../../../docs/design.md#code-structure) · [design § The firewall](../../../docs/design.md#the-firewall)

**Purpose.** The typed files that cross part boundaries. Parts exchange these, never each other's internals.

**Contract.** JSON plus NumPy `.npz`, metres, world frame Z up, floor z = 0 (S1). Every file carries a `schema` string; readers reject an unknown schema.

| Artifact | Producer → consumers | Files | Holds |
|---|---|---|---|
| `Installation` (`hsc.installation/1`) | Design → Sim, System, UI, Judge | `installation.json` | Cameras (product, intrinsics, pose), mounts, crane state assumed at install, site modifications, BOM lines |
| `CoverageMap` (`hsc.coverage/1`) | Design → UI | `coverage.json` + `coverage.npz` | Per-cell node status, views, best GSD (mm), two views ≥ 60° apart; stats with denominator, pitch and crane x (P3); cells seen per camera; cells blocked per map part |
| `GroundScan` (`hsc.ground_scan/1`) | Sim → System | `station-k/scan.json` + `range.f32` | Commanded window (degrees), angular step (radians), product, stop index and complete-bin shape. Row-major float32 metres, NaN for missing range. |
| `Measurements` (`hsc.measurements/2`) | Sim → System, UI | `measurements.json` + `measurements.npz` | One change mask per camera: `0` no change, `1` change, `255` no data (lost camera, saturated, out of service). Optional downsample factor and landmark observations (background and capture rows of static map ID, u, v in full-resolution pixels). Legacy v1 loads without landmarks and unregistered cameras give no evidence. No depth, no object labels |
| `Envelope` (`hsc.envelope/2`) | System → UI, Judge, later passes | `envelope.json` + `envelope.npz` | Grid spec, object estimate `cls`, survey footprint `survey_cls` with its own regions, platform clearance evidence `clearance_cls` (v1 reads fall back to the original classes and regions), support / contradiction / view counts, candidate regions in world coordinates, unresolved volume, recovery reason |
| `RunReport` (`hsc.run_report.operator/2`) | System side (`run_report.py`, CLI `tools/run_report.py`) → UI report modal, hosted report page | `run-report.json` | Verdict, six proposed acceptance checks, one recommended action, measured-surface tiles (points, 5 mm-voxel area, estimated surface RMS σ, 3 mm-grade and drone shares), unverified zones (envelope faces with no surface within one cell and no scanner ray through them; gaps beside measured surface with no returns, else `away`, or `seen empty` when rays crossed 90 % of their cells), `seen_empty` faces. 3 mm-grade is the expected share within 3 mm, mean erf(3/(σ√2)). Ray origins come from the System's own pose estimates (`public/ground/poses.json`, `public/poses.json`). `found` fails with no points and warns when the scan measured surface the cameras missed. `unverified` fails above 50 % of flagged face area (the project lead, card 12/18). Cells and rays run in chunks, so memory stays near 2.5 GB at 85 M points. Reads `public/` and non-truth summary keys only. `method.calibration` lists per-robot scales, counts and raw fallback count. Uses the best contributor and public capture log for anchored Spirits. Unsupported points retain fused σ. Legacy v1 displays raw σ |

Sim's private run data (object, true pose, faults) never goes in these files. It goes in `private.json` beside them, which only Sim and Judge read (E1).

**Pose convention.** `rotation` columns are the camera axes (x right, y down, z forward) in world coordinates, as in [kernel/camera](../kernel/camera/README.md).

**Limits.** Masks are binary change detection. Intensity images, depth and colour come in later passes.
