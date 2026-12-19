---
id: kernel
part: kernel
stage: shared
status: experimental
track: core
owner: codex
inputs: [meshes passed by the caller, camera intrinsics, camera poses, world points]
outputs: [pixels, rays, first hits, visibility, coverage statistics, search-volume grid]
depends_on: []
spec: ../../../docs/design.md#the-firewall
serves: [SHELL.found]
tests: []
---
# Kernel

Up: [hangar](../) · Spec: [design § The firewall](../../../docs/design.md#the-firewall) · [design § Code structure](../../../docs/design.md#code-structure)

**Purpose.** Shared, truth-agnostic geometry: the camera model, the mesh raycaster and point coverage. Written from scratch because the old kernel had unexplained islands; nothing here is ported from the old `recon/ray_grid`, `silhouette`, `optics` or `visibility` code.

**Contract.** The kernel never opens a scene, map or object by itself. The caller passes every mesh. Sim passes the map and the object; Design and System pass the map only. World frame: metres, Z up, floor z = 0 (S1).

| Child | Purpose |
|---|---|
| [camera](camera/README.md) | Pinhole camera from a real sensor and lens, with optional Brown-Conrady distortion. Pixel to ray and world to pixel. |
| [raycast](raycast/README.md) | First hit per ray on caller-supplied meshes, with mesh ID and triangle ID. Open3D `RaycastingScene` (Embree). |
| [coverage](coverage/README.md) | Point visibility per camera, per-point views, GSD and view separation, blocker attribution, and the search-volume sampler. |

**Acceptance checks owned.** P3 (coverage reports its denominator, pitch and views per cell) and S2 (no cell silently dropped), at the kernel level. Tests: `tests/test_kernel_*.py`.

**Failure modes designed against.** These are the plausible causes of the old kernel's unexplained blind-spot islands. Each has a test:
- half-pixel offsets in the pixel-centre convention (camera round trips at corner and edge pixels);
- a ray hitting the surface its target point lies on, from an absolute epsilon that is too small for float32 at 50–100 m (relative epsilon; on-surface front and back test);
- a camera mounted flush to a wall hitting its own mount (ray start offset; flush-mount test);
- grazing rays along a plane (grazing test, plus a repeatability check for the exactly coplanar case);
- a fixed-point distortion inverse that diverges near wide-lens corners (Newton inverse, and a constructor check that rejects distortion that folds over inside the image);
- grid traversal skipping cells: there is no grid traversal; each point gets its own ray.

**Limits.** Volume points have no normal, so there is no facing test: a point on a zero-thickness plane is visible from both sides. GSD is range × pixel pitch / focal length, the on-axis IFOV; it ignores off-axis foreshortening and surface incidence.
