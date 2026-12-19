"""Joint ground-drone stage: System's drone config matches Sim's, and the stage is registered."""

import json
import math

from hangar.pipeline.stages import ROOT, STAGES
from hangar.sim.experiments.drone import load_config
from hangar.system.acquire.ground import product

CFG = json.loads((ROOT / "config/stations/ground-drone.json").read_text())


def test_stage_runs_drone_after_ground():
    ref = STAGES["ground-drone"]
    assert ref.ground is STAGES["ground"]
    assert ref.default_config.name == "ground-drone.json"
    assert product(CFG["ground"]) == "riegl-vz-600i"


def test_system_drone_values_match_sim_config():
    drone = CFG["drone"]
    sim = load_config(drone["config"])
    body, scanner = sim["sim"]["drone"], sim["sim"]["scanner"]  # type: ignore[index]
    air = drone["airframe"]
    assert math.isclose(air["radius_m"], body.radius_m)
    assert math.isclose(air["boom_m"], body.boom_m)
    assert math.isclose(air["speed_mps"], body.speed_mps)
    assert math.isclose(air["capture_s"], body.capture_s)
    assert math.isclose(drone["endurance_s"], body.endurance_s)
    assert math.isclose(air["standoff_m"], scanner.range_opt_m)
    assert air["mount_down_deg"] == sim["planner"]["mount_down_deg"]  # type: ignore[index]
    assert drone["scanner"]["product"] == scanner.id
    assert math.isclose(drone["scanner"]["fov_v_rad"], scanner.fov_v_rad)
    assert list(drone["home_m"]) == list(sim["sim"]["dock_m"])  # type: ignore[index]
    assert drone["sorties"] == 1  # one pack per scan, no dock (D38)
    assert {s["product"] for s in CFG["stations"]} >= {"riegl-vz-600i", scanner.id}


def test_parallel_scan_time_is_the_slower_robot(tmp_path):
    from importlib import import_module

    runner = import_module("hangar.pipeline.run")
    pub = tmp_path / "public"
    (pub / "result").mkdir(parents=True)
    (pub / "result/fuse.json").write_text('{"points": 1, "sensors": []}')
    (pub / "envelope.json").write_text('{"volumes_m3": {}}')
    logs = [
        {"platform": "ground", "sensors": {"vz": {"instrument_s": 1700.0}}, "collisions": []},
        {"platform": "drone", "sensors": {"mc": {"instrument_s": 200.0}}, "collisions": []},
        {"platform": "drone", "sensors": {"mc": {"instrument_s": 900.0}}, "collisions": []},
    ]
    cfg = runner.RunConfig(stage="ground-drone")
    t = runner._summary(tmp_path, cfg, logs)["scan_time_s"]
    assert t["per_platform"] == {"ground": 1700.0, "drone": 1100.0}
    assert t["total"] == runner.CAMERA_CAPTURE_S + 1700.0
    fixed = runner._summary(tmp_path, runner.RunConfig(stage="fixed-tls"), logs[1:])
    assert fixed["scan_time_s"]["total"] == runner.CAMERA_CAPTURE_S + 1100.0


def test_motion_contract():
    from importlib import import_module

    import numpy as np

    runner = import_module("hangar.pipeline.run")
    pose = np.eye(4)
    pose[:3, 3] = [5.0, 5.0, 1.0]
    private = {
        "ground": {"station_poses": {"riegl-vz-600i/0": pose.tolist()}, "elapsed_s": 100.0,
                   "timeline": [{"arrive_s": 10.0, "scan_s": 30.0,
                                 "window_deg": [0.0, 90.0, -10.0, 10.0]}]},
        "drone": {"airframe": "ascent-spirit", "scanner": "photoneo-motioncam3d-l",
                  "home_m": [36.0, -32.0, 0.0], "mount_down_deg": 45.0,
                  "track": [{"t": 0.0, "p": [36.0, -32.0, 0.0], "phase": "takeoff"},
                            {"t": 50.0, "p": [36.0, -32.0, 0.0], "phase": "dock"}],
                  "captures": [], "collisions": []},
    }  # fmt: skip
    m = runner._motion(private)
    assert m is not None and m["schema"] == "hsc.motion/1" and m["t_end_s"] == 100.0
    ground, drone = m["vehicles"]
    assert ground["sensor"] == "riegl-vz-600i" and len(ground["captures"]) == 1
    assert [s["phase"] for s in ground["samples"]] == ["walk", "stance", "walk", "dock"]
    assert drone["mount_down_deg"] == 45.0
    assert runner._motion({"drone": {}}) is None


def test_drone_observations_carry_no_truth(tmp_path):
    import shutil

    import numpy as np

    from hangar.artifacts.scans import ScanPlan
    from hangar.sim.platforms.drone import SimStage
    from hangar.site import load_map

    shutil.copy(ROOT / "config/stations/ground-drone.json", tmp_path / "platforms.json")
    hangar = load_map()
    sim = SimStage(tmp_path, (hangar.vertices, hangar.triangles), None, 7, {})
    legs = [
        {"path": [[30.0, -26.0, 5.0]], "action": "lidar", "look": [1.0, 0.0, 0.0]},
        {"path": [[30.0, -26.0, 1.6]], "action": "scan", "look": [0.7, 0.0, -0.7]},
    ]
    log = sim.execute(ScanPlan("drone", (), {"round": 0, "legs": legs, "final": True}),
                      tmp_path / "obs")  # fmt: skip
    folder = tmp_path / "obs/drone-0"
    rows = json.loads((folder / "meta.json").read_text())
    assert len(rows) == 2
    for row in rows:
        assert set(row) <= {"index", "drone", "kind", "sensor", "t_s", "fixes", "points", "scan"}
        with np.load(folder / f"cap-{row['index']:05d}.npz") as z:
            assert set(z.files) == {"points_local", "R_est", "c_est"}
    assert set(log) == {"sensors", "collisions"}
    truth = sim.private()
    assert truth["track"][0]["phase"] == "takeoff" and truth["track"][-1]["phase"] == "dock"


def test_system_and_sim_drone_pads_agree():
    from hangar.sim.platforms import drone as sim_drone
    from hangar.system.acquire import drone as sys_drone

    home = CFG["drone"]["home_m"]
    for n in (1, 2, 3):
        assert sys_drone.homes(home, n) == sim_drone.homes(home, n)


def test_partition_gives_equal_strips_with_low_end_starts():
    import numpy as np

    from hangar.system.acquire.drone import partition
    from hangar.system.experiments.aerial import Box

    rng = np.random.default_rng(0)
    pts = rng.uniform([0, 0, 0], [20, 4, 3], (40, 3))  # long side is x
    box = Box(np.zeros(3), np.array([20.0, 4.0, 3.0]))
    strips = partition(pts, 2, box)
    idx = [s for s, _ in strips]
    assert sorted(np.concatenate(idx).tolist()) == list(range(40))
    assert [len(s) for s in idx] == [20, 20]
    assert pts[idx[0], 0].max() <= pts[idx[1], 0].min()  # strips don't overlap along x
    for s, start in strips:  # each drone starts at its strip's low end: all sweep the same way
        assert start[0] == pts[s, 0].min()
    assert len(partition(pts, 1, box)[0][0]) == 40


def test_deconflict_holds_a_drone_off_a_shared_stop():
    import numpy as np

    from hangar.system.acquire.deconflict import Fleet, deconflict
    from hangar.system.experiments.aerial import Airframe

    air = Airframe(speed_mps=1.0, accel_mps2=1.0, capture_s=1.5)
    stop = [5.0, 0.0, 3.0]
    leg = {"path": [stop], "action": "scan", "look": [0.0, 0.0, -1.0]}
    away = {"path": [[5.0, -10.0, 3.0]], "action": "scan", "look": [0.0, 0.0, -1.0]}
    homes = [np.zeros(3), np.array([-3.0, 0.0, 0.0])]
    starts = [(0.0, np.array([5.0, -1.0, 3.0])), (0.0, np.array([5.0, 4.0, 3.0]))]
    fleet, rep = deconflict([[leg, away], [leg]], starts, None, Fleet(air, homes, 18.5))
    assert "wait_s" not in fleet[0][0]
    assert fleet[1][0]["wait_s"] > 0  # the second drone waits until the first has left
    # timetable: each leg's planned start; an early drone hovers until then in Sim
    assert fleet[1][0]["not_before_s"] == fleet[1][0]["wait_s"]
    assert fleet[0][1]["not_before_s"] > fleet[0][0]["not_before_s"]
    assert rep["unresolved"] == [0, 0]
    assert rep["min_gap_m"] >= 2.0


def test_plan_serialisation_keeps_holds():
    from hangar.system.acquire.drone import _ser  # pyright: ignore[reportPrivateUsage]

    leg = {"path": [[0.0, 0.0, 1.0]], "action": "scan", "look": [0, 0, -1], "wait_s": 4.0}
    assert _ser([leg])[0]["wait_s"] == 4.0
    assert "wait_s" not in _ser([{**leg, "wait_s": 0.0}])[0]


def test_progress_lines_are_flushed(capsys):
    from hangar.pipeline.run import progress

    progress("drone round 1 fly")
    assert capsys.readouterr().out == "progress: drone round 1 fly\n"


def test_drone_pads_leave_spot_home_free() -> None:
    from hangar.sim.platforms.drone import homes as sim_homes
    from hangar.system.acquire.drone import homes as sys_homes

    pads = sim_homes([36.0, -32.0, 0.0], 2)
    assert pads == sys_homes([36.0, -32.0, 0.0], 2)
    assert all(abs(p[0] - 36.0) >= 3.0 for p in pads)


def test_cross_robot_flags_shared_pad_only() -> None:
    from hangar.pipeline.run import cross_robot

    spot = {
        "kind": "ground",
        "id": "ground-1",
        "samples": [{"t": 0.0, "p": [36.0, -32.0, 0.0]}, {"t": 100.0, "p": [0.0, 0.0, 0.0]}],
    }
    clear = {
        "kind": "drone",
        "id": "drone-1",
        "samples": [{"t": 0.0, "p": [33.0, -32.0, 0.0]}, {"t": 100.0, "p": [33.0, -32.0, 20.0]}],
    }
    shared = {
        **clear,
        "id": "drone-2",
        "samples": [{"t": 0.0, "p": [36.0, -32.0, 0.0]}, {"t": 100.0, "p": [36.0, -32.0, 20.0]}],
    }
    assert cross_robot([spot, clear])["contacts"] == []
    out = cross_robot([spot, shared])
    assert out["min_m"] == 0.0
    assert [c["vehicle"] for c in out["contacts"]] == ["drone-2"]
