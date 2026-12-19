---
id: site
part: shared
stage: scene
status: experimental
track: core
owner: codex
inputs: [hangar map STL]
outputs: [labelled map mesh, crane x, hall dimensions]
depends_on: [kernel.raycast, kernel.coverage]
spec: ../../../docs/design.md#stages-pass-1
serves: [SHELL.found, SCENE, SCENE.map, SCENE.map.upload, SCENE.map.parts, SCENE.assume, SCENE.assume.small, SCENE.assume.crane, SCENE.out, SCENE.survey, SCENE.ctrl, SCENE.robots, SCENE.safety, SCENE.base]
tests: [tests/test_site.py]
---
# Site

Up: [hangar](../) · Spec: [design § Stages](../../../docs/design.md#stages-pass-1) · [design § The firewall](../../../docs/design.md#the-firewall)

**Purpose.** Load the hangar map, name the structure each triangle belongs to, and move the crane. Map only: no object ever passes through here, so Design, Sim and System can all use it.

**Contract.**
- `load_map(path=None, crane_x_m=None) -> HangarMap`. Path defaults to `.local/site/assets/Hangar_model.stl`, and `$HSC_HANGAR_MAP` must resolve to that same path when set. Cached per path.
- `HangarMap`: `vertices` (m), `triangles`, `labels` (index into `PARTS`, one per triangle), `crane` (bool per triangle), `crane_x_m`, `scene()` (a one-mesh `MeshScene`, so kernel primitive IDs index `labels`), `with_crane_at(x_m)`, `part_triangle_counts()`.
- `HALL`: `GableHall` 80 × 72 m, eaves 24 m, ridge 31 m, floor z = 0, centred on the origin, ridge along x (S1).
- `PARTS`: floor, walls, wall_fixtures, roof, deck_6m, guardrail_6m, deck_12m, guardrail_12m, stairs, runway_beams, crane_bridge, crane_hook_trolley, other.

**Behavior.**
- *Crane x.* Every triangle in the 19.4–23.5 m band more than 2 m from both walls is bridge or trolley; runway beams and rails hug the walls. The crane centre is the midpoint of their x extent: −12.0 m in the supplied map (extent −13.4 … −10.6 m).
- *Crane triangles.* All three vertices inside the box crane_x ± half-width, |y| ≤ 35.35 m, z 19.4–23.5 m. The flat rail-top patches under the end trucks (z 21.48–21.51 m, |y| ≥ 34.69 m, under 1 m long in y) stay with the rail. In the supplied map: 188 triangles.
- *Moving the crane.* The map shares vertices between the end trucks and the rails, so the crane gets its own vertex copies, translated by Δx. Nothing else moves. The hook trolley stays at y ≈ 6 m along the bridge (assumed). Limit |x| ≤ 38 m.
- *Labels.* Centroid rules hand-fitted to the supplied map (ported from `tools/kernel_coverage.py`). On the supplied map every triangle gets a named part (`other` = 0). Difference from the old tool: rail tops near the crane at z 21.2–21.6 m are `runway_beams`, not `crane_bridge`.

**Owns.** S1 (one metric frame for the map). Tests: `tests/test_site.py`.

**Limits.** The labelling rules are specific to this map: a new map needs them re-checked against `part_triangle_counts()`. The crane is treated as one rigid body; the hook height and trolley position along the bridge are not modelled as variables.
