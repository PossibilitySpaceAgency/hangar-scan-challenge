"""Analytic checks for hangar.kernel.camera: conventions and round trips."""

import numpy as np
import pytest

from hangar.kernel.camera import Camera, Intrinsics, Pose, pixel_centre


def sensor(**distortion: float) -> Intrinsics:
    """24.4 MP 1.2-inch sensor (5328 x 4608 at 2.74 um) behind a 6 mm lens."""
    return Intrinsics(5328, 4608, 2.74e-6, 6e-3, **distortion)


def make(distorted: bool, pose: Pose | None = None) -> Camera:
    extra = dict(k1=-0.05, k2=0.004, k3=-1e-4, p1=4e-4, p2=-3e-4) if distorted else {}
    k = sensor(**extra)
    return Camera("c", k, pose or Pose.look_at((1, 2, 3), (20, 5, 1)))


def edge_and_corner_pixels(w: int, h: int) -> np.ndarray:
    centres = pixel_centre(
        [0, w - 1, 0, w - 1, w // 2, 0, w - 1], [0, 0, h - 1, h - 1, 0, h // 2, h // 2]
    )
    exact_edges = np.array([[0.0, 0.0], [w - 1e-6, 0.0], [0.0, h - 1e-6], [w / 2, h / 2]])
    return np.concatenate([centres, exact_edges])


@pytest.mark.parametrize("distorted", [False, True])
def test_pixel_ray_pixel_round_trip(distorted: bool) -> None:
    cam = make(distorted)
    uv = edge_and_corner_pixels(cam.intrinsics.width_px, cam.intrinsics.height_px)
    origins, dirs = cam.pixel_to_ray(uv)
    np.testing.assert_allclose(np.linalg.norm(dirs, axis=1), 1.0, atol=1e-12)
    for dist in (0.3, 7.0, 95.0):
        back = cam.world_to_pixel(origins + dist * dirs)
        np.testing.assert_allclose(back.uv, uv, atol=1e-6)


@pytest.mark.parametrize("distorted", [False, True])
def test_world_pixel_world_round_trip(distorted: bool) -> None:
    cam = make(distorted)
    rng = np.random.default_rng(3)
    uv = rng.uniform([0, 0], [cam.intrinsics.width_px, cam.intrinsics.height_px], (500, 2))
    _, dirs = cam.pixel_to_ray(uv)
    pts = cam.pose.position + dirs * rng.uniform(0.5, 80, (500, 1))
    proj = cam.world_to_pixel(pts)
    _, dirs2 = cam.pixel_to_ray(proj.uv)
    np.testing.assert_allclose(dirs2, dirs, atol=1e-10)


def test_pixel_centre_convention() -> None:
    cam = make(False, Pose.look_at((0, 0, 0), (1, 0, 0)))
    k = cam.intrinsics
    # The optical axis meets the image at (W/2, H/2), the corner between the four central pixels.
    np.testing.assert_allclose(
        cam.world_to_pixel([[5, 0, 0]]).uv, [[k.width_px / 2, k.height_px / 2]]
    )
    # The image corner u = 0, v = 0 lies half a pixel up and left of pixel (0, 0)'s centre.
    np.testing.assert_allclose(pixel_centre(0, 0), [0.5, 0.5])
    _, d_corner = cam.pixel_to_ray([[0.0, 0.0]])
    half_w = k.width_px * k.pixel_pitch_m / 2
    half_h = k.height_px * k.pixel_pitch_m / 2
    expect = np.array([k.focal_m, half_w, half_h])  # forward +x, image-left is +y, image-up is +z
    np.testing.assert_allclose(d_corner[0], expect / np.linalg.norm(expect), atol=1e-12)


def test_orientation_and_in_image() -> None:
    cam = make(False, Pose.look_at((0, 0, 0), (1, 0, 0)))
    w, h = cam.intrinsics.width_px, cam.intrinsics.height_px
    uv = cam.world_to_pixel([[10, 0, 1], [10, -1, 0], [-10, 0, 0]]).uv
    assert uv[0, 1] < h / 2  # +z is image-up
    assert uv[1, 0] > w / 2  # -y is image-right when looking along +x
    assert np.isnan(uv[2]).all()  # behind
    inside = cam.in_image(
        np.array([[0, 0], [w - 1e-9, h - 1e-9], [w, 0], [10, 10], np.nan * np.ones(2)]), 0
    )
    assert inside.tolist() == [True, True, False, True, False]
    assert cam.in_image(np.array([[10.0, 10.0]]), border_px=16).tolist() == [False]


def test_yaw_pitch_roll_matches_look_at() -> None:
    a = Pose.from_yaw_pitch_roll((1, 2, 3), 30, -20, 0)
    fwd = a.forward
    b = Pose.look_at((1, 2, 3), np.array([1, 2, 3]) + fwd)
    np.testing.assert_allclose(a.rotation, b.rotation, atol=1e-12)
    down = Pose.from_yaw_pitch_roll((0, 0, 10), 90, -90, 0)
    np.testing.assert_allclose(down.forward, [0, 0, -1], atol=1e-12)
    np.testing.assert_allclose(down.rotation[:, 0], [1, 0, 0], atol=1e-12)  # yaw 90: right is +x
    r = Pose.from_yaw_pitch_roll((0, 0, 0), 0, 0, 90).rotation
    np.testing.assert_allclose(r.T @ r, np.eye(3), atol=1e-12)
    np.testing.assert_allclose(r[:, 0], [0, 0, -1], atol=1e-12)  # rolled: image-right is down


def test_non_invertible_distortion_is_rejected() -> None:
    with pytest.raises(ValueError, match="not invertible"):
        sensor(k1=-0.12, k2=0.03, k3=-0.004)  # folds over before the image corner


def test_fov() -> None:
    hf, vf = sensor().fov_deg
    assert hf == pytest.approx(101.16, abs=0.01)
    assert vf == pytest.approx(92.91, abs=0.01)
