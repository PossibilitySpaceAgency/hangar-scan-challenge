"""Ground mobile scanners: planner geometry, fiducial resection, and a Sim -> System round trip."""

import math

import numpy as np
import pytest

from hangar.artifacts.envelope import CANDIDATE, RULED_OUT, Envelope, GridSpec
from hangar.kernel.raycast import MeshScene, box_mesh
from hangar.sim.ground import Body, Models, PoseError, ScannerNoise, World, execute, obstacles
from hangar.site import load_map, map_available
from hangar.system.ground import PLATFORMS, TLS_3MM, fiducial_layout, fuse, plan, resect
from hangar.system.ground.plan import scan_window

BOX = (np.array([-1.0, -1.0, 0.0]), np.array([1.0, 1.0, 1.5]))


def _envelope() -> Envelope:
    g = GridSpec((-39.75, -35.75, 0.25), 0.5, (160, 144, 62))
    c = g.centres()
    cls = np.full(len(c), RULED_OUT, np.int8)
    inside = np.all((c > BOX[0] - 0.25) & (c < BOX[1] + 0.25), axis=1)
    cls[inside] = CANDIDATE
    z = np.zeros(len(c), np.uint8)
    return Envelope(g, cls, z, z, z, (), "test")


def _rot(yaw_deg: float) -> np.ndarray:
    c, s = math.cos(math.radians(yaw_deg)), math.sin(math.radians(yaw_deg))
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


def test_resect_recovers_pose_and_rejects_too_few() -> None:
    pts, _ = fiducial_layout()
    rot, t = _rot(37), np.array([3.0, -4.0, 1.6])
    local = (pts - t) @ rot + np.random.default_rng(1).normal(0, 0.001, pts.shape)
    ids = np.arange(len(pts))
    pose, why = resect(ids, local, pts)
    assert pose is not None, why
    assert np.linalg.norm(pose.origin - t) < 0.002
    assert np.abs(pose.rotation - rot).max() < 1e-4
    assert resect(ids[:5], local[:5], pts)[0] is None


def test_scan_window_wraps_across_180() -> None:
    s = np.zeros(3)
    pts = np.array([[-10.0, 1.0, 0.0], [-10.0, -1.0, 0.0], [-10.0, 0.0, 2.0]])
    lo, hi, el_lo, el_hi = scan_window(s, pts, 1.0)
    assert lo < 180 < hi and hi - lo < 20
    assert el_lo < 0 < el_hi


@pytest.mark.skipif(not map_available(), reason="hangar map not present")
def test_plan_execute_fuse_round_trip(tmp_path) -> None:  # noqa: ANN001
    hmap = load_map()
    env = _envelope()
    plat = PLATFORMS["A"]
    sp = plan(hmap, env, plat, TLS_3MM)
    assert len(sp.stations) >= 2 and sp.dense_fraction > 0.5
    for st in sp.stations:  # the base keeps clear of the search cells
        assert np.hypot(*st.xyz[:2]) > 1.0 + plat.body_radius_m
    v, f = box_mesh(*BOX)
    scene, obj = hmap.scene(), MeshScene()
    scene.add_mesh(v, f, "object")
    obj.add_mesh(v, f, "object")
    pts, nrm = fiducial_layout()
    world = World(scene, obj, obstacles(hmap.vertices, hmap.triangles), pts, nrm)
    body = Body(plat.body_radius_m, plat.body_height_m, plat.mast_radius_m)
    coarse = dict(sp.to_dict(), step_rad=0.003)  # 10x coarser than planned, to keep it fast
    private = execute(coarse, world, body, Models(ScannerNoise(), PoseError(), 3), tmp_path)
    assert private["collisions"] == []
    report = fuse(hmap.scene(), env, tmp_path / "obs", tmp_path / "system")
    assert report["rejected"] == 0 and report["points"] > 100
    for st, true in zip(report["stations"], private["true_poses"], strict=True):
        assert np.linalg.norm(np.subtract(st["origin_m"], true["origin_m"])) < 0.003


def test_historical_target_scorer_imports():
    from hangar.system.experiments.mobile import PlanParams as LegacyParams
    from hangar.system.experiments.mobile.plan import visibility
    from hangar.system.ground import PlanParams
    from hangar.system.ground.plan import visibility as current

    assert LegacyParams is PlanParams and visibility is current
