"""G1 stage integration on an analytic hall and a box."""

import json

import numpy as np

from hangar.artifacts import CANDIDATE, RULED_OUT, Envelope, GridSpec
from hangar.artifacts.scans import ScanPlan
from hangar.kernel.coverage import hall_mesh
from hangar.kernel.raycast import box_mesh
from hangar.sim.platforms.ground import SimStage
from hangar.site import HALL, HangarMap
from hangar.system.acquire.ground import PRODUCT, SystemStage
from hangar.system.fusion import read_cloud


def test_spot_x9_route_to_registered_returns(tmp_path, monkeypatch):
    v, t = hall_mesh(HALL)
    hall = HangarMap(v, t, np.zeros(len(t), np.int64), np.zeros(len(t), bool), 0.0, "test")
    grid = GridSpec((-39.5, -35.5, 0.5), 1.0, (80, 72, 24))
    cls = np.full(grid.shape, RULED_OUT, np.int8)
    cls[39:41, 35:37, :2] = CANDIDATE
    n = np.zeros(cls.size, np.uint8)
    env = Envelope(grid, cls.ravel(), n, n, n, (), "test")
    (tmp_path / "platforms.json").write_text('{"ground":{"step_mrad":0.8,"max_stations":1}}')
    targets = dict(schema="hsc.scan_targets/1", keep_out={"margin_m": 0.5})
    (tmp_path / "scan_targets.json").write_text(json.dumps(targets))
    stage = SystemStage(tmp_path, hall, env, {})
    plan = stage.plan(0, [])
    assert plan and len(plan.requests[0].windows) == 1
    plan.save(tmp_path / "plan-0.json")
    obj = box_mesh([-0.8, -0.8, 0], [0.8, 0.8, 1.6])
    sim = SimStage(tmp_path, (v, t), obj, 7, {})
    obs = tmp_path / "obs"
    log = sim.execute(ScanPlan.load(tmp_path / "plan-0.json"), obs)
    assert log["sensors"][PRODUCT]["full_dome_s"] == 87
    assert log["sensors"][PRODUCT]["rays"] * 4 == next(obs.glob("*/range.f32")).stat().st_size
    assert "true_poses" not in log
    poses, rejected = stage.localize(obs)
    assert not rejected and len(poses) == 1
    p = poses[0]
    true = np.array(sim.private()["station_poses"][f"{PRODUCT}/{p.scan}"])
    assert np.linalg.norm(p.matrix[:3, 3] - true[:3, 3]) < 0.005
    assert stage.plan(1, poses) is None
    stage.fuse(poses, tmp_path / "result")
    cloud = read_cloud(tmp_path / "result/cloud.ply")
    assert len(cloud) > 100 and np.all(cloud["scan"] == p.scan)
    assert np.all(cloud["mask"] == 1)
    monkeypatch.setattr("hangar.system.acquire.ground.MAX_POINTS", 256)
    limited = list(stage.returns(poses))
    assert 0 < sum(len(batch.ray) for batch in limited) <= 256
    assert stage.sampling["bounded"]
    assert all(np.all(np.diff(batch.ray.astype(int)) > 0) for batch in limited)
    np.savez(
        obs / f"station-{p.scan}" / "targets.npz", ids=np.array([], int), local=np.zeros((0, 3))
    )
    assert stage.localize(obs) == ([], {f"{PRODUCT}/{p.scan}": "only 0 targets"})


def test_normals_follow_measured_plane_and_stop_at_gaps():
    from hangar.system.acquire.ground import _normals

    xyz = np.array([[0.0, 0.0, 0.0], [0.02, 0.0, 0.0], [0.0, 0.02, 0.0]])
    ray = np.array([0, 4, 40])
    sight = np.tile([0.6, 0.0, -0.8], (3, 1))
    normals = _normals(xyz, ray, 10, sight)
    np.testing.assert_allclose(normals[0], [0.0, 0.0, -1.0])
    np.testing.assert_allclose(normals[1:], sight[1:])


def test_ground_budget_reserves_late_blocks():
    from hangar.system.acquire.ground import _quotas, _sample

    assert _quotas([200, 100, 100], 100) == [50, 25, 25]
    assert sum(_quotas([17] * 101, 997)) == 997
    picks = _sample(117, 35, np.random.default_rng(7))
    assert len(np.unique(picks)) == 35 and min(picks) >= 0 and max(picks) < 117
    np.testing.assert_array_equal(picks, _sample(117, 35, np.random.default_rng(7)))


def test_low_obstacle_trips_both_contact_labels():
    from hangar.kernel.raycast import MeshScene
    from hangar.sim.ground import Body, World, obstacles
    from hangar.sim.ground.execute import _collisions

    floor, triangles = box_mesh([-2.0, -2.0, -0.1], [2.0, 2.0, 0.0])
    v, t = box_mesh([-0.05, -0.05, 0.0], [0.05, 0.05, 0.10])
    clear = obstacles(floor, triangles)
    blocked = obstacles(np.vstack((floor, v)), np.vstack((triangles, t + len(floor))))
    body = Body(0.6, 1.2, 0.15)

    def sweep(obj, site):
        world = World(MeshScene(), obj, site, np.empty((0, 3)), np.empty((0, 3)))
        return _collisions(world, body, [(-1.0, 0.0), (1.0, 0.0)], (1.0, 0.0, 1.0), 0)

    assert not sweep(MeshScene(), clear)
    for events, name in (
        (sweep(blocked, clear), "object"),
        (sweep(MeshScene(), blocked), "hangar"),
    ):
        assert events[0]["against"] == name
        assert events[0]["part"] == "body" and events[0]["samples"] > 0


def test_scan_directions_gather_matches_full_window():
    from hangar.system.ground import scan_directions

    meta = {"window_deg": [-30.0, 40.0, -20.0, 60.0], "step_rad": 0.0003, "cols": 977}
    full = scan_directions(meta, 12_345, 112_345)
    idx = np.sort(np.random.default_rng(1).choice(100_000, 500, replace=False))
    assert np.array_equal(scan_directions(meta, 12_345, 112_345, idx), full[idx])
    assert np.allclose(np.linalg.norm(full, axis=1), 1, atol=1e-6)
    assert scan_directions(meta, 5, 5).shape == (0, 3)


def test_no_stations_keeps_spot_home(tmp_path):
    """A tiny object can leave no candidate cells: Spot stays home instead of a Sim crash."""
    v, t = hall_mesh(HALL)
    hall = HangarMap(v, t, np.zeros(len(t), np.int64), np.zeros(len(t), bool), 0.0, "test")
    grid = GridSpec((-39.5, -35.5, 0.5), 1.0, (80, 72, 24))
    n = np.zeros(grid.shape[0] * grid.shape[1] * grid.shape[2], np.uint8)
    env = Envelope(grid, np.full(n.size, RULED_OUT, np.int8), n, n, n, (), "test")
    cfg = '{"ground":{"scanner":"vz600i","step_mrad":0.3,"max_stations":4}}'
    (tmp_path / "platforms.json").write_text(cfg)
    targets = dict(schema="hsc.scan_targets/1", keep_out={"margin_m": 0.5})
    (tmp_path / "scan_targets.json").write_text(json.dumps(targets))
    assert SystemStage(tmp_path, hall, env, {}).plan(0, []) is None
    assert json.loads((tmp_path / "poses.json").read_text())
