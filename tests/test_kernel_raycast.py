"""Analytic occlusion checks for hangar.kernel.raycast and coverage.observe."""

import numpy as np

from hangar.kernel.camera import Camera, Intrinsics, Pose
from hangar.kernel.coverage import BEHIND, BLOCKED, OUTSIDE_IMAGE, SEEN, observe
from hangar.kernel.raycast import MISS, MeshScene, box_mesh

WIDE = Intrinsics(5328, 4608, 2.74e-6, 6e-3)


def cam_at(pos, target) -> Camera:
    return Camera("c", WIDE, Pose.look_at(pos, target))


def box_scene(lo=(-1, -1, -1), hi=(1, 1, 1)) -> tuple[MeshScene, int]:
    s = MeshScene()
    gid = s.add_mesh(*box_mesh(lo, hi), name="box")
    return s, gid


def test_cast_reports_distance_mesh_and_triangle() -> None:
    s = MeshScene()
    a = s.add_mesh(*box_mesh((4, -1, -1), (6, 1, 1)), name="a")
    b = s.add_mesh(*box_mesh((-6, -1, -1), (-4, 1, 1)), name="b")
    h = s.cast([[0, 0, 0]] * 3, [[1, 0, 0], [-1, 0, 0], [0, 0, 1]])
    np.testing.assert_allclose(h.t[:2], [4, 4], atol=1e-5)
    assert h.geometry_id.tolist() == [a, b, MISS]
    assert h.primitive_id[2] == MISS and np.isinf(h.t[2])
    assert 0 <= h.primitive_id[0] < 12
    assert s.names == {a: "a", b: "b"}


def test_box_between_camera_and_point_blocks_and_beside_does_not() -> None:
    s, gid = box_scene()
    cam = cam_at((-10, 0, 0), (0, 0, 0))
    ob = observe(cam, s, [[10, 0, 0], [10, 3, 0], [10, 0, 2.5]])  # passes 0.375 m over the top face
    assert ob.status.tolist() == [BLOCKED, SEEN, SEEN]
    assert ob.blocker_geometry.tolist() == [gid, MISS, MISS]
    np.testing.assert_allclose(ob.blocker_t_m[0], 9.0, atol=1e-4)
    np.testing.assert_allclose(ob.gsd_m[1], np.hypot(20, 3) * 2.74e-6 / 6e-3)
    assert np.isnan(ob.gsd_m[0])


def test_grazing_rays_along_a_plane() -> None:
    s, _ = box_scene((-10, -10, -1), (10, 10, 0))  # slab, top face at z = 0
    cam_above = cam_at((-20, 0, 0.01), (20, 0, 0.01))
    cam_below = cam_at((-20, 0, -0.01), (20, 0, -0.01))
    assert observe(cam_above, s, [[20, 0, 0.01]]).status.tolist() == [SEEN]
    assert observe(cam_below, s, [[20, 0, -0.01]]).status.tolist() == [BLOCKED]
    # Shallow ray that crosses the top face just before the target: blocked by the face.
    assert observe(cam_above, s, [[5, 0, -0.005]]).status.tolist() == [BLOCKED]
    # A ray exactly in the plane is degenerate; the result must at least be repeatable.
    cam_in = cam_at((-20, 0, 0.0), (20, 0, 0.0))
    first = observe(cam_in, s, [[20, 0, 0.0], [5, 0, 0.0]]).status
    for _ in range(3):
        assert np.array_equal(observe(cam_in, s, [[20, 0, 0.0], [5, 0, 0.0]]).status, first)


def test_point_on_surface_visible_from_front_blocked_from_back() -> None:
    s, gid = box_scene()
    pts = [[-1, 0.2, 0.1], [-1, -0.999, 0.999], [-1, 0, 0]]  # on the -x face, incl. near an edge
    front = observe(cam_at((-10, 0.5, 0.3), (0, 0, 0)), s, pts)
    back = observe(cam_at((10, 0.5, 0.3), (0, 0, 0)), s, pts)
    assert front.status.tolist() == [SEEN] * 3
    assert back.status.tolist() == [BLOCKED] * 3
    assert (back.blocker_geometry == gid).all()
    np.testing.assert_allclose(back.blocker_t_m, 9.0, atol=0.2)  # first hit is the +x face


def test_camera_above_grid_and_above_a_roof() -> None:
    s = MeshScene()
    roof = s.add_mesh(*box_mesh((-50, -50, 30), (50, 50, 30.5)), name="roof")
    grid = np.stack(np.meshgrid(np.arange(-5, 6.0), np.arange(-5, 6.0), [0.5, 10.0]), -1)
    grid = grid.reshape(-1, 3)
    below = observe(Camera("in", WIDE, Pose.look_at((0, 0, 25), (0, 0, 0))), s, grid)
    above = observe(Camera("out", WIDE, Pose.look_at((0, 0, 40), (0, 0, 0))), s, grid)
    assert (below.status == SEEN).all()
    assert (above.status == BLOCKED).all() and (above.blocker_geometry == roof).all()
    # First hit on the roof underside z = 30.5: 9.5 m of drop along each slanted ray.
    expect = 9.5 * above.range_m / (40 - grid[:, 2])
    np.testing.assert_allclose(above.blocker_t_m, expect, atol=1e-3)
    # The camera's own position and the points above it: behind, never seen.
    up = observe(
        Camera("in", WIDE, Pose.look_at((0, 0, 25), (0, 0, 0))), s, [[0, 0, 26], [0, 0, 25]]
    )
    assert up.status.tolist() == [BEHIND, BEHIND]


def test_flush_mount_does_not_self_hit() -> None:
    s, _ = box_scene((-1, -1, -1), (0, 1, 1))  # wall face at x = 0
    cam = cam_at((0.0, 0, 0), (10, 0, 0))  # camera centre exactly on the wall face
    assert observe(cam, s, [[10, 0, 0], [10, 3, 2]]).status.tolist() == [SEEN, SEEN]


def test_outside_image_and_border() -> None:
    s = MeshScene()
    cam = cam_at((0, 0, 0), (10, 0, 0))
    half = np.tan(np.radians(WIDE.fov_deg[0] / 2))
    pts = [[10, -10 * half * 0.999, 0], [10, -10 * half * 1.001, 0]]
    assert observe(cam, s, pts).status.tolist() == [SEEN, OUTSIDE_IMAGE]
    assert observe(cam, s, pts, border_px=20).status.tolist() == [OUTSIDE_IMAGE] * 2


def test_occupancy_and_distance() -> None:
    s, _ = box_scene()
    assert s.inside([[0, 0, 0], [0, 0, 3]]).tolist() == [True, False]
    np.testing.assert_allclose(s.distance([[0, 0, 3], [0, 0, 0.5]]), [2, 0.5], atol=1e-5)
    empty = MeshScene()
    assert np.isinf(empty.distance([[0, 0, 0]])).all()
    assert empty.cast([[0, 0, 0]], [[1, 0, 0]]).geometry_id.tolist() == [MISS]
