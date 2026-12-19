"""Exercise orchestration separately from platform selection and sensor accuracy."""

from importlib import import_module
from types import SimpleNamespace

from hangar.artifacts.scans import ScanPlan
from hangar.pipeline.stages import StageRef
from hangar.sim.cameras import Placement

runner = import_module("hangar.pipeline.run")


def test_ground_precedes_drone_and_datum_stays_private(tmp_path, monkeypatch):
    cfg_file = tmp_path / "shared.json"
    cfg_file.write_text("{}")
    ground = StageRef("ground", "sim", cfg_file)
    drone = StageRef("drone", "sim", cfg_file, ground=ground)
    monkeypatch.setitem(runner.STAGES, "pair", drone)
    seen = []

    class Sim:
        config_name = "config.json"

        def __init__(self, pub, scene, obj, seed, opts):
            seen.append(opts.get("ts_offset_mm"))

        def execute(self, plan, obs):
            return {"sensors": {}, "collisions": []}

        def private(self):
            return {"truth": "private"}

    def system(step, pub, stage, opts, round_=0):
        assert "ts_offset_mm" not in opts
        if step == "envelope":
            for name in ("installation.json", "envelope.json", "envelope.npz", "scan_targets.json"):
                (pub / name).touch()
        elif step == "plan" and not round_:
            assert (pub / "scan_targets.json").exists()
            if stage == "drone":
                assert (pub / "ground/poses.json").read_text() == "ground"
                assert not (pub / "ground/result").exists()  # fused once, in the joint fuse
                assert not list(pub.rglob("*private*"))
            ScanPlan(stage, ()).save(pub / "plan-0.json")
        elif step == "localize":
            (pub / "poses.json").write_text(stage)
        elif step == "fuse":
            (pub / "result").mkdir()
            for name in ("cloud.ply", "fuse.json"):
                (pub / "result" / name).touch()

    monkeypatch.setattr(runner, "_system", system)
    monkeypatch.setattr(runner, "load", lambda name: Sim)
    scene = SimpleNamespace(vertices=[], triangles=[])
    monkeypatch.setattr(runner, "_cameras", lambda *args: (scene, None))
    offset = (5.0, -4.0, 3.0)
    cfg = runner.RunConfig(stage="pair", ts_offset_mm=offset)
    private, _, logs, wall = runner._scan(None, Placement(0, 0, 0), tmp_path, cfg)
    assert seen == [None, offset]
    assert [log["platform"] for log in logs] == ["ground", "drone"]
    assert private["ground"]["truth"] == private["drone"]["truth"] == "private"
    assert "ground_fuse" not in wall and "drone_fuse" in wall


def test_footprint_uses_each_scan_and_rotation(tmp_path):
    import numpy as np

    from hangar.artifacts.scans import PoseEstimate, save_poses

    unit = np.eye(4)
    turn = np.eye(4)
    turn[:3, :3] = [[0, 0, 1], [0, 1, 0], [-1, 0, 0]]
    poses = [
        PoseEstimate("head", tuple(map(tuple, m)), "fixture", {}, scan=i)
        for i, m in enumerate([turn, unit])
    ]
    save_poses(tmp_path / "poses.json", poses, {})
    private = {"station_poses": {"head/0": unit, "head/1": unit}, "footprint_range_m": 2}
    result = runner.pose_errors(private, tmp_path)
    assert np.isclose(result["head/0"]["footprint_mm"], np.sqrt(8) * 1000)
    assert result["head/1"]["footprint_mm"] == 0


def test_ground_stage_admission():
    from hangar.pipeline.admission import check_installation
    from hangar.pipeline.stages import STAGES, load

    ref = STAGES["ground"]
    check_installation(runner.DEFAULT_INSTALLATION, ref.default_config)
    assert load(ref.system).config_name == load(ref.sim).config_name == "platforms.json"
