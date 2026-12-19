---
id: design.patterns
part: design
stage: placement
status: planned
track: optional
owner: codex
inputs: [hangar map, installation, catalog components]
outputs: [installation]
depends_on: []
spec: ../../../../docs/design.md#framed-modules
serves: [ENV.PLC.site]
tests: []
---
# Patterned surfaces (framed, spec only)

Up: [design](../README.md) · Spec: [design § Framed modules](../../../../docs/design.md#framed-modules) · UI: Placement › Site modifications

**Purpose.** Choose where to put high-contrast patterns on the hangar (floor decals, painted wall bands, fiducial panels), price them, and record them in the installation as a site modification. First-stage module, shown in the UI (the project lead, project chat 12/17: "Yes, this is a first-stage module, and should be in UI"). It belongs to installation design, before any object arrives.

**Why it exists.** Three later stages get better evidence from a textured, known background.
- *Discovery.* Fixed cameras detect the object as a change against the empty hangar. A plain grey floor and a grey object give weak contrast. A known pattern behind the object makes the silhouette edge sharp and the change test robust to lighting.
- *Calibration.* Patterns at known map positions give every fixed camera features to check its own pose ([`system.calibration`](../../system/calibration/README.md)), including roof cameras that otherwise see only plain floor.
- *Precision and registration.* Mobile or repositioned scanners can register against fixed patterns, not only against the unknown object (pass 2 and later).

**Contract (proposed).** In: hangar map (surface labels from Site), installation, the pattern products in the catalog (hardware lead: unit price per m² or per panel, install time, the surfaces they suit). Out: `installation.site_modifications[]`, one entry per patterned area, each with `kind: "pattern"`, `surface` (map part), `polygon_m` (map frame), `pattern` (checker, random speckle, ArUco or AprilTag grid), `feature_mm`, `product`, `cost_usd`, `provenance`. The BOM picks these up like any other line.

**Behaviour (proposed).** Start from surfaces each camera sees at a useful grazing angle (from coverage). Pick the pattern scale from the ground sample distance there (feature ≈ 3–5 pixels). Cover the floor first, then low walls. Cap total cost by a budget parameter.

**Acceptance check (proposed).** Every comparison runs paired: the same installation and cases, with and without patterns (D5, a convention not yet confirmed by the project lead). Patterns are kept only if they give a measured gain on the envelope suite: retained surface no lower, candidate volume down by ≥ 10 %, or calibration residual down. The cost goes in the same table.

**Limits.**
- **Today Sim cannot show any gain.** `sim.cameras` detects change from rendered range, not appearance, so a pattern changes nothing. The test needs Measurements v2 with intensity frames (ledger review, 12/17).
- The challenge rules on site modification need checking by the rules audit before this is used in a submission.
- Decals wear and forklifts cover the floor. Name the occlusion assumptions.
