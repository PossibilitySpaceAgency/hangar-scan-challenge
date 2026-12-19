---
id: system.envelope.carve
part: system
stage: envelope
status: experimental
track: core
owner: codex
inputs: [hangar map, installation, measurements]
outputs: [envelope]
depends_on: [kernel, artifacts, site]
spec: ../../../../../docs/design.md#stages-pass-1
serves: [ENV.RUN, ENV.RUN.method]
tests: [tests/test_system_carve.py]
---
# Silhouette carve

Up: [envelope](../README.md) · Spec: [design § Stages](../../../../../docs/design.md#stages-pass-1) · [design § Acceptance checks](../../../../../docs/design.md#acceptance-checks)

**Purpose.** Classify every search-volume cell as candidate, ruled out or unresolved from per-camera change masks.

**Contract.** In: `HangarMap` (crane as the map has it), `Installation`, `Measurements`. Out: `Envelope` on a `GridSpec` over the gable hall, pitch default 0.5 m. World frame, metres.

**Behavior.**
1. Grid: kernel `sample_volume` over the hall, roof cavity included. Nodes inside closed structure or within `structure_margin_m` of a map triangle are EXCLUDED with that reason.
2. Expected background: System raycasts the map at mask resolution from the estimated background pose of each registered camera.
3. Each cell is a sphere of radius pitch·√3/2. Its footprint in each mask is the projected square of that radius. The first pass counts mask changes in that square and reads minimum background range from enclosing pyramid blocks. A coarser lookup only widens the footprint, which can turn a contradiction into no evidence, never the reverse.
4. A camera **views** a cell when the cell centre is in frame and the map surface at the centre pixel lies beyond the cell. It **contradicts** the cell when the footprint is fully in frame, every footprint pixel is NO_CHANGE (no CHANGE, no NO_DATA), and the minimum background range clears the near side (far side near interior structure). It **supports** the cell when it views it and any footprint pixel is CHANGE. A NO_DATA, out-of-frame or blocked pixel is no evidence (E2).
5. Class: With the default threshold, a single contradiction against at least `min_support` votes is UNRESOLVED (conflicting evidence). Otherwise contradictions ≥ `min_contradictions` (default 1, experimental 2 via `case --min-contradictions 2`) → RULED_OUT; else supports ≥ `min_support` (default 3) → CANDIDATE; else UNRESOLVED. Two-view support leaves phantom regions (see engineering.md § Pass 1 envelope).
   **Seen empty (E-7).** An UNRESOLVED cell that at least `seen_empty_views` cameras view (default 2; 0 turns it off) while none sees any CHANGE in its footprint becomes RULED_OUT. Only clean views count: the window fully in frame with no NO_DATA pixel, so out-of-frame and masked pixels stay no evidence (E2). An opaque object in the cell would project change into the footprint of every camera that views it, also from in front. This clears the static blind skin along the floor, walls, decks and crane, where part of the footprint lands on nearer structure and the contradiction test cannot pass: on the empty hangar 9,423 → 1,245 m³ unresolved, with no truth cell lost on any case ([evidence](../../../../../agents/research/envelope/unresolved/README.md)). Risks: low-contrast object pixels read as NO_CHANGE (the contradiction rule carries the same), and an object hidden behind nearer structure over its whole window in both clean views (untested). `method.seen_empty_cells` counts them.
6. Regions: 26-connected components of CANDIDATE cells. None is dropped, however small (E3).
7. Crane. If the reported crane positions (in `Measurements.meta.crane_x_m`, from the crane controller) differ by more than 3σ, pixels whose map ray first hits the crane at either position, dilated by `crane_margin_px`, become no evidence. A missing controller report sets `crane_telemetry_available=false` and disables crane masking. Moving structure can then appear as phantom candidates.
8. `recovery_reason` is set when there is no candidate, or candidate plus unresolved cover ≥ 90 % of the volume (E4).

**Owns.** E1 (with tests), E2, E3, E4.

**Limits.** Registration assumes correct static map feature associations and known intrinsics. A common map bias or motion below the thresholds may still bias the carve. Space hidden from every camera stays UNRESOLVED, by design. Range threshold and pixel size set the thinnest feature that can register.

After classification, test each smaller component against the frozen candidate grid. A supporting ray crossing another component more than 1 m before its target loses its vote. Cells left with fewer than `min_support` votes become unresolved. `method.downgraded_cells` contains their flat indices, `downgraded_count` their count. Support arrays preserve raw votes. Half-pitch ray steps can miss grazing intersections.

**Floor review.** Freeze independent survey and clearance grids from the conservative pass. For bottom-layer candidates, `floor.py` projects all eight cube corners, then tests pixel rays for intersection with the cube. A view counts only if the cube fits in frame, at least one ray crosses it and every crossing ray reaches it on the map with a clean 7 × 7 mask neighbourhood. Footprints above 4,096 pixels and distorted lenses abstain. Two such views move the object estimate to unresolved and trigger region recomputation. Support, contradiction and view counts describe the first pass. `method.floor_review` gives the thresholds and demotion count. The survey still covers deferred cells and platform policies still protect them. This rule cannot establish travel clearance or exclude subpixel geometry.

**Registration.** Both frames supply noisy image observations of the same public map features. Starting at the nominal installation, fit six pose parameters independently by Gauss–Newton reprojection. Require ≥12 landmarks, full rank, condition number ≤5000 and per-coordinate RMS below 1 px. Quarantine the view on missing data (including old mask-only replays), failed registration or inter-frame motion above 0.1° or 50 mm. That camera contributes no evidence. See `method.calibration` for fits, residuals and estimated motion. Thresholds are provisional.
