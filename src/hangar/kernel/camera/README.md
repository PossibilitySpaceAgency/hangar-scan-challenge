---
id: kernel.camera
part: kernel
stage: shared
status: experimental
track: core
owner: codex
inputs: [sensor width and height in pixels, pixel pitch, focal length, optional Brown-Conrady k1 k2 k3 p1 p2, pose]
outputs: [world rays from pixels, pixels and depth from world points]
depends_on: []
spec: ../../../../docs/design.md#the-firewall
serves: [SHELL.found, ENV.SEN.lens, ENV.SEN.fit]
tests: [tests/test_kernel_camera.py]
---
# Camera

Up: [kernel](../README.md) · Spec: [design § The firewall](../../../../docs/design.md#the-firewall)

**Purpose.** A pinhole camera built from the intrinsics of a real sensor and lens, placed by a pose.

**Contract.** `Intrinsics(width_px, height_px, pixel_pitch_m, focal_m, cx_px?, cy_px?, k1, k2, k3, p1, p2)`, `Pose(position, rotation)` and `Camera(name, intrinsics, pose)`. Units are metres and pixels.
- **World frame.** Metres, Z up.
- **Camera frame.** OpenCV axes: +x is image-right, +y is image-down, +z is forward. `rotation` columns are those axes in world coordinates.
- **Pixel convention.** Continuous coordinates (u, v). u runs along columns and v along rows. The image covers u in [0, W) and v in [0, H). **Pixel (i, j) has its centre at (i + 0.5, j + 0.5).** The default principal point is (W/2, H/2), the corner shared by the four central pixels.
- **Poses.** `Pose.look_at(position, target, up=+Z)`. When forward is within about 8° of the up hint, up falls back to +X, so a camera looking straight down has image-up along +X. `Pose.from_yaw_pitch_roll(position, yaw, pitch, roll)` in degrees: yaw about +Z from +X, pitch up from horizontal, roll about the optical axis with positive turning image-right towards image-down. It has no singularity at pitch ±90°.

**Behavior.**
- `world_to_pixel(points)` returns `uv`, `depth_m` (along the axis) and `range_m`. `uv` is NaN behind the camera.
- `pixel_to_ray(uv)` returns origins and unit directions.
- `in_image(uv, border_px)` tests the half-open image rectangle, shrunk by the border.
- Distortion is applied as Brown-Conrady on normalised coordinates. It is inverted by Newton iteration. The constructor rejects coefficients that fold over inside the image.

**Checks owned.** Round trips at corner, edge and random pixels, with and without distortion. The pixel-centre convention, orientation, FOV, and agreement between yaw/pitch/roll and look-at. See `tests/test_kernel_camera.py`.

**Limits.** No rolling shutter, no lens vignetting and no depth of field. Distortion coefficients for real lenses are unmeasured.
