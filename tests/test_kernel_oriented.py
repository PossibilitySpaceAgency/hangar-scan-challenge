"""Oriented visibility: probe normals, incidence limit, two-sided samples and the area sampler."""

import numpy as np

from hangar.kernel.camera import Camera, Intrinsics, Pose
from hangar.kernel.coverage.oriented import (
    bitmask,
    facing,
    popcount,
    probe_normals,
    sample_surface,
    seen_with_directions,
    surface_views,
)
from hangar.kernel.raycast import MeshScene, box_mesh

LENS = Intrinsics(400, 300, 2e-5, 4e-3)


def _scene_with_box():
    s = MeshScene()
    s.add_mesh(*box_mesh([-1, -1, 0], [1, 1, 2]), "box")
    return s


def test_probe_normals_cover_the_sphere_within_the_limit():
    n, names = probe_normals()
    assert len(n) == len(names) == 14 and np.allclose(np.linalg.norm(n, axis=1), 1)
    rng = np.random.default_rng(0)
    d = rng.normal(size=(2000, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    assert np.degrees(np.arccos((d @ n.T).max(1))).max() < 56  # any view counts for some probe


def test_up_probe_needs_a_camera_above():
    pts = np.array([[0.0, 0.0, 1.0]])
    above = Camera("above", LENS, Pose.look_at([0, 0, 10], [0, 0, 0]))
    side = Camera("side", LENS, Pose.look_at([10, 0, 1], [0, 0, 1]))
    s = seen_with_directions([above, side], MeshScene(), pts)
    n, names = probe_normals()
    f = facing(s.to_camera, n, 75.0)  # (C, D, N)
    up = names.index("up")
    assert f[0, up, 0] and not f[1, up, 0]
    assert f[1, names.index("+x"), 0] and not f[0, names.index("+x"), 0]


def test_surface_views_on_a_box_top_and_side():
    scene = _scene_with_box()
    pts = np.array([[0.0, 0.0, 2.0], [1.0, 0.0, 1.0]])  # top centre, +x face centre
    nrm = np.array([[0, 0, 1.0], [1.0, 0, 0]])
    cams = [
        Camera("above", LENS, Pose.look_at([0, 0, 12], [0, 0, 0])),
        Camera("east", LENS, Pose.look_at([12, 0, 1], [0, 0, 1])),
        Camera("west", LENS, Pose.look_at([-12, 0, 1], [0, 0, 1])),
    ]
    sv = surface_views(cams, scene, pts, nrm)
    assert sv.mask.tolist() == [0b001, 0b010]  # west sees neither: the box is in the way
    flipped = surface_views(cams, scene, pts, -nrm, two_sided=True)
    assert flipped.mask.tolist() == [0b001, 0b010]  # winding does not matter when two-sided


def test_bitmask_and_popcount():
    m = np.array([[1, 0, 1], [1, 1, 0]], bool)
    b = bitmask(m)
    assert b.tolist() == [3, 2, 1] and popcount(b).tolist() == [2, 1, 1]


def test_sample_surface_area_and_every_triangle():
    v, t = box_mesh([0, 0, 0], [2, 3, 4])
    pts, nrm, tri, area = sample_surface(v, t, 0.25, seed=1)
    assert np.isclose(area.sum(), 2 * (6 + 8 + 12))
    assert set(tri.tolist()) == set(range(len(t)))
    assert np.allclose(np.linalg.norm(nrm, axis=1), 1)
    assert (pts >= -1e-9).all() and (pts <= np.array([2, 3, 4]) + 1e-9).all()
