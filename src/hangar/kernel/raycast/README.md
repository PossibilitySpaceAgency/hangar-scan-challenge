---
id: kernel.raycast
part: kernel
stage: shared
status: experimental
track: core
owner: codex
inputs: [triangle meshes passed by the caller, rays]
outputs: [first-hit distance, mesh ID, triangle ID and normal per ray; distance and occupancy queries]
depends_on: []
spec: ../../../../docs/design.md#the-firewall
serves: [SHELL.found]
tests: [tests/test_kernel_raycast.py]
---
# Raycast

Up: [kernel](../README.md) · Spec: [design § The firewall](../../../../docs/design.md#the-firewall)

**Purpose.** A truth-agnostic mesh raycaster. The caller decides which meshes exist.

**Contract.**
- `MeshScene.add_mesh(vertices, triangles, name)` returns an integer mesh ID.
- `cast(origins, directions)` returns `Hits(t, geometry_id, primitive_id, normal)`. `t` is measured in units of each direction's length. A miss is `t = inf` with IDs set to `MISS` (−1).
- `distance(points)` gives the unsigned distance to the nearest triangle.
- `closest(points)` gives the closest surface points and triangle IDs.
- `inside(points)` tests occupancy by ray parity. It is only valid for watertight meshes.
- `load_stl(path)` reads a mesh and merges duplicate vertices. `box_mesh(lo, hi)` is a closed test box.

**Behavior.** Open3D 0.20 `t.geometry.RaycastingScene` is Embree-backed and computes in float32. An empty scene returns misses and infinite distances without calling Open3D.

**Checks owned.** Distance, mesh ID and triangle ID per ray. Occupancy and distance on a box. Empty-scene behaviour. See `tests/test_kernel_raycast.py`.

**Limits.** Float32 means hit distances carry about 1e-6 relative error. Callers compare with a tolerance; see [coverage](../coverage/README.md). When the caller passes one merged mesh, a mesh ID says nothing about which part of it blocked the ray. The hangar STL is one connected solid, so the study labels triangles by region and uses `primitive_id`.
