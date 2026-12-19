"""Fixed ground normal equations and drone footprint rejection."""

import json
from dataclasses import dataclass

import numpy as np
import pytest

from hangar.system.fusion.anchors import F, GroundAnchor


@dataclass
class Footprint:
    pts: F
    nrm: F


def planes() -> Footprint:
    a, b = np.mgrid[-0.1:0.101:0.01, -0.1:0.101:0.01].reshape(2, -1)
    plane = np.column_stack((a, b, np.ones_like(a)))
    return Footprint(
        np.vstack([np.roll(plane, k, axis=1) for k in (1, 2, 0)]),
        np.repeat(np.eye(3), len(a), axis=0),
    )


class Solve:
    def add(self, idx: tuple[int, ...], jac: F, r: F, w: F) -> None:
        assert idx == (0,)
        self.delta = np.linalg.solve((jac.T * w) @ jac, -(jac.T * w) @ r)
        self.weights = w


def test_plane_terms_recover_datum():
    cap = planes()
    ground = cap.pts.copy()
    anchor = GroundAnchor(ground, np.full(len(ground), 0.0006))
    offset = np.array([0.005, -0.004, 0.003])
    normal = Solve()
    prior = ([np.eye(3)], [offset])
    assert anchor.add_terms([cap], prior, 0.05, 0, normal) == 1
    assert np.allclose(normal.delta[:3], 0)
    assert np.allclose(normal.delta[3:], -offset)
    assert normal.weights.min() == pytest.approx(400000.0)  # Huber 2/5 times 1/(1 mm)^2
    solved = ([np.eye(3)], [offset + normal.delta[3:]])
    (report,) = anchor.finalize([cap], solved, prior, 0.003)
    assert report["anchored"] and report["pairs"] == 300
    assert report["correction_mm"] == pytest.approx(np.sqrt(50))
    assert report["registration_sigma_mm"] == 0.5
    assert np.array_equal(ground, cap.pts)
    json.dumps(report, allow_nan=False)


def test_outlier_reverts_to_prior():
    cap = planes()
    anchor = GroundAnchor(cap.pts, 0.0002)
    prior = ([np.eye(3), np.eye(3)], [np.zeros(3), np.zeros(3)])
    solved = ([np.eye(3), np.eye(3)], [np.array([0.01, 0.0, 0.0]), np.full(3, 0.003)])
    # Use planes separately so the 3 mm displacement stays inside the 4 mm gate.
    flat = Footprint(cap.pts[-441:], cap.nrm[-441:])
    solved[1][1][:2] = 0
    reports = anchor.finalize([cap, flat], solved, prior, 0.003)
    assert [r["rejection"] for r in reports] == ["correction", "residual"]
    assert all(not r["anchored"] and r["registration_sigma_mm"] == 3 for r in reports)
    assert np.allclose(solved[1], 0)


def test_no_correspondences():
    cap = planes()
    anchor = GroundAnchor(cap.pts, 0.0005)
    perpendicular = Footprint(cap.pts, np.roll(cap.nrm, 1, axis=1))
    tiny = Footprint(cap.pts[:29], cap.nrm[:29])
    poses = ([np.eye(3)] * 2, [np.zeros(3)] * 2)
    assert anchor.add_terms([perpendicular, tiny], poses, 0.05, 0, Solve()) == 0
    reports = anchor.finalize([perpendicular, tiny], poses, poses, 0.003)
    assert [r["pairs"] for r in reports] == [0, 29]
    assert all(r["residual_mm"] is None and not r["anchored"] for r in reports)
    with pytest.raises(ValueError, match="positive"):
        GroundAnchor(cap.pts, 0)


def test_rotation_moves_footprint_even_at_fixed_centre():
    cap = planes()
    anchor = GroundAnchor(cap.pts, 0.0005)
    angle = 0.02
    c, s = np.cos(angle), np.sin(angle)
    solved = ([np.array([[c, -s, 0], [s, c, 0], [0.0, 0.0, 1.0]])], [np.zeros(3)])
    prior = ([np.eye(3)], [np.zeros(3)])
    (report,) = anchor.finalize([cap], solved, prior, 0.003)
    assert report["rejection"] == "correction"
    assert np.array_equal(solved[0][0], np.eye(3))
