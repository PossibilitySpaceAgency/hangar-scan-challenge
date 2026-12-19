---
id: design
part: design
stage: placement
status: experimental
track: core
owner: codex
inputs: [hangar map, catalog optics, layout]
outputs: [installation, coverage, multiview, painted surfaces, occlusion]
depends_on: [kernel, artifacts, site, catalog]
spec: ../../../docs/design.md#stages-pass-1
serves: [SHELL.freeze, ENV, ENV.PLC, ENV.PLC.mount, ENV.PLC.layout, ENV.PLC.sum, ENV.PLC.cmp, ENV.COV, ENV.COV.paint, ENV.COV.multi, ENV.COV.occ, ENV.COV.sum]
tests: [tests/test_design.py]
---
# Design

Up: [hangar](../) · Spec: [design § Stages (Placement)](../../../docs/design.md#stages-pass-1) · [design § Acceptance checks](../../../docs/design.md#acceptance-checks)

**Purpose.** Check where the cameras go and what they see without the object: the mount check (P1) and the raycast coverage of the empty search volume (P3).

**Contract.** In: an `Installation` (frozen layout with catalog optics) and a `HangarMap` with the crane at the x being evaluated. Out: a `CoverageMap` artifact and mount-check rows. Never reads an object ([firewall](../../../docs/design.md#the-firewall)).

**Behavior.**
- **Mount check (P1).** Every camera must lie within 0.6 m of mapped structure, or 1.0 m for roof drops, and at least 0.1 m from it. Clearance and service access are always flagged as unverified, because the map holds no mount design.
- **Coverage.** Uses kernel `coverage` on the in-volume cells: views, best GSD, two views at least 60° apart, cells seen per camera, and cells blocked per map part (each cell counted once per part). The denominator, pitch, structure margin and crane x are recorded (P3).
- **Multi-view coverage** (`multiview.py`). Every search cell is tested against 14 probe normals; a probe counts a camera only from its front side within 75°. This is the layout objective: mean over probes of ≥3, ≥2 and ≥1 views (weights 1, 0.5, 0.25) plus 0.25 × volume ≥1 view, plus an optional weight on roof-cavity cells with ≥3 views (`--cavity`; the recommended layout used 0.3). Volume views alone are direction-blind: three cameras on one side count as three views of a surface that faces away, and an up-facing surface needs cameras above it.
- **Layouts** (`layout.py`, CLI `tools/layout_search.py`). Four low corner slots and four roof slots, one per quadrant; coordinate descent over every mountable candidate from the baseline and 8 random starts. `tools/kernel_coverage.py` is the older volume-objective study.
- **Painted surfaces and occlusion** (`exposure.py`, files written by `reports.py`). Map surface samples with a camera bitmask (bit k = installation camera k); floor area with ≥2 roof views is the top-down overlap check. Hangar occlusion classes each search cell as seen, hidden by the hangar or out of frame, and counts views lost per map part, over the whole volume or any box.
- **Files.** `tools/design_study.py` writes `runs/design/<layout>/{coverage,multiview}.{json,npz}`, `painted.{json,npz}` and `occlusion.json` (schemas `hsc.multiview/1`, `hsc.painted/1`, `hsc.occlusion/1`; each JSON lists its arrays with dtype and shape). `tools/exposure.py` is the Score-side twin for a placed object, labelled offline truth.

**Limits.** Probe normals stand in for unknown object surfaces; they ignore self-occlusion. GSD is the on-axis IFOV × range. No distortion model. Map samples are two-sided, so both faces of a thin deck share one mask.
