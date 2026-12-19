---
id: kernel.coverage
part: kernel
stage: shared
status: experimental
track: core
owner: codex
inputs: [cameras, MeshScene, world points, hall dimensions, grid pitch]
outputs: [per camera-point status, per-point views, min GSD, max view separation, blocker mesh and triangle, search-volume grid with per-node status]
depends_on: [kernel.camera, kernel.raycast]
spec: ../../../../docs/design.md#acceptance-checks
serves: [SHELL.found, SCENE.vol, SCENE.vol.pitch, ENV.COV]
tests: [tests/test_kernel_coverage.py]
---
# Coverage

Up: [kernel](../README.md) · Spec: [design § Acceptance checks](../../../../docs/design.md#acceptance-checks) · [design § Stages](../../../../docs/design.md#stages-pass-1)

**Purpose.** Decide which cameras see which world points, and sample the search volume. Each point gets a reason.

**Contract.**
- `observe(camera, scene, points, border_px, near_m, eps_abs_m, eps_rel, tnear_m)` returns `CameraObservation`: per point a status, range, GSD, blocker mesh, blocker triangle and blocker distance.
- `coverage(cameras, scene, points, ...)` returns `Coverage`: per (camera, point) status, blocker and GSD, plus per point `views`, `in_frame`, `min_gsd_m`, `max_separation_deg` and `point_class`.
- `sample_volume(GableHall, pitch_m, roof_clearance_m, structure, structure_margin_m)` returns `VolumeGrid`: every node, with its status and its distance to structure.
- `hall_mesh(GableHall)` is the closed, empty roofed-box fixture.
- **Oriented visibility** (`oriented.py`). `seen_with_directions` and `facing` test points against probe normals (`probe_normals()`: 6 axes and 8 diagonals); `surface_views(cameras, scene, points, normals, two_sided=)` gives each surface sample a uint32 camera bitmask, counting a camera only on the sample's front side within `MAX_INCIDENCE_DEG` = 75°. `two_sided` is for meshes with unreliable winding (the hangar map). `sample_surface` gives area-weighted samples with at least one per triangle. Truth-agnostic: the caller picks the occluder mesh.

**Visibility rule.** A camera sees a point when all three hold:
1. depth > `near_m`;
2. the projection is inside the image, `border_px` from every edge;
3. the ray from the camera to the point hits nothing before `range − eps`.

`eps = max(2 mm, 1e-4 × range)`, so it is 10 mm at 100 m. The tolerance is relative because Open3D casts in float32, and an absolute 1e-6 would make points on surfaces flicker between seen and blocked. Rays start 10 mm from the camera centre, so a flush wall mount does not hit itself.

**Status, never dropped.**
- **Per pair:** `seen`, `behind` (depth ≤ near), `outside_image` or `blocked`. A blocked pair records which mesh and which triangle blocked it.
- **Per point:** `seen` (≥ 1 view), `blocked` (no view, and at least one camera has it in frame but blocked), or `out_of_view` (no camera has it in frame).
- **Per grid node:** `in_volume`, `above_roof` (z ≥ roof(y) − clearance), or `structure` (inside a closed mesh, or within the margin of any triangle). The three counts always sum to the full grid (S2).

**Search volume.** The default hall is 80 × 72 m with eaves at 24 m and a 7 m ridge rise along x: z < 24 + 7·(1 − |y|/36). The roof cavity is included. Cell centres sit at pitch/2 from the walls and floor. The caller sets the dimensions.

**Statistics.**
- GSD = range × pixel pitch / focal, the on-axis IFOV. It is an upper bound off-axis.
- View separation is the largest angle between any two seeing cameras' directions to the point.

**Checks owned.** S2 and P3 at the kernel level:
- an occluder between the camera and the point, and one beside the path;
- grazing rays;
- on-surface points from the front and the back;
- a camera above the grid;
- a flush mount;
- the image border;
- occupancy versus margin;
- determinism.

**Consistency.** With no occluders, the kernel matches the independent analytic frustum oracle in `.local/claude-sizing.py`. That oracle is ported into `tests/test_kernel_coverage.py`. Measured agreement at 1 m pitch, 156,640 cells: 0 cells differ for both L8 and L12. GSD p95 is 21.1 mm and the max is 33.0 mm for L8, as the probe reported.

**Limits.**
- No facing test, because volume points have no normal.
- A cell is one point, its centre. Coverage of a whole cell is not claimed.
- The study tool owns hangar part labels by triangle region. The kernel only reports triangle IDs.
