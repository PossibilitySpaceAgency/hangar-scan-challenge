"""Fixed-TLS fallback: scan artifacts, resection, and one small end-to-end run."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from hangar.artifacts.scans import ScanPlan, ScanRequest, ScanWindow, StationLayout, TlsSpec
from hangar.catalog import load_sensors
from hangar.kernel.raycast import box_mesh
from hangar.site import map_available
from hangar.system.localization import ResectionError, resect

ROOT = Path(__file__).resolve().parents[1]
LAYOUT = ROOT / "config/stations/fixed-tls-12.json"


def test_window_grid_and_plan_roundtrip(tmp_path: Path) -> None:
    w = ScanWindow(0.0, 0.1, -0.05, 0.05, 0.001, "test")
    assert w.shape == (100, 100)
    d = w.directions()
    assert d.shape == (10_000, 3)
    assert np.allclose(np.linalg.norm(d, axis=1), 1, atol=1e-6)
    plan = ScanPlan("fixed-tls", (ScanRequest("s", "leica-rtc700", (w,), True),), {"round": 1})
    plan.save(tmp_path / "p.json")
    back = ScanPlan.load(tmp_path / "p.json")
    assert back == plan and back.rays == 10_000


def test_rtc700_spec_from_catalog() -> None:
    s = TlsSpec.from_catalog(load_sensors()["leica-rtc700"])
    assert s.range_max_m == 270 and s.point_rate_hz == 2e6
    assert np.isclose(np.rad2deg(s.el_min_rad), -60) and np.isclose(np.rad2deg(s.el_max_rad), 90)
    assert min(s.settings.values()) == pytest.approx(0.8e-4)
    assert s.noise_sigma_m(np.array([10.0]))[0] == pytest.approx(1.5 * 0.0002)


def test_resection_recovers_pose_and_rejects_too_few() -> None:
    rng = np.random.default_rng(1)
    surveyed = rng.uniform([-40, -36, 0], [40, 36, 20], (20, 3))
    c, s = np.cos(0.3), np.sin(0.3)
    rot = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
    origin = np.array([3.0, -2.0, 10.0])
    local = (surveyed - origin) @ rot + rng.normal(0, 0.0005, surveyed.shape)
    p = resect("s", surveyed, local)
    assert np.linalg.norm(p.matrix[:3, 3] - origin) < 0.002
    assert np.allclose(p.matrix[:3, :3], rot, atol=1e-4)
    with pytest.raises(ResectionError):
        resect("s", surveyed[:5], local[:5])


def test_layout_stays_at_the_walls_or_roof() -> None:
    lay = StationLayout.load(LAYOUT)
    assert len(lay.stations) + 8 <= 20  # Rule 4, with the 8 pass-1 cameras
    for s in lay.stations:
        x, y, z = s.position_m
        assert abs(x) > 38.5 or abs(y) > 34.5 or z > 20, s.id


@pytest.mark.skipif(not map_available(), reason="hangar map not present")
def test_small_box_end_to_end(tmp_path: Path) -> None:
    from hangar.pipeline.run import RunConfig, run
    from hangar.sim.cameras import Placement

    v, t = box_mesh([-0.5, -0.5, 0.0], [0.5, 0.5, 1.0])
    stl = tmp_path / "box.stl"
    import trimesh

    trimesh.Trimesh(v, t).export(stl)
    out = tmp_path / "run"
    cfg = RunConfig(options={"plan": {"target_spacing_m": 0.01}})
    s = run(stl, Placement(3.0, -4.0, 20.0), out, cfg)
    from hangar.system.fusion.cloud import read_cloud

    report = json.loads((out / "report.json").read_text())
    assert "object" not in report and "placement" not in report
    cloud = read_cloud(out / "public/result/cloud.ply")
    assert all(report["sensors"][i] for i in np.unique(cloud["sensor"]))
    assert s["points"] > 1000
    assert s["score"]["coverage_100mm"] > 0.75  # the floor face is never visible
    assert s["score"]["rms_mm"] < 10
    assert not any("rejected" in e for e in s["pose_error"].values())
    public = {p.name for p in (out / "public").rglob("*")}
    assert "private.json" not in public and "box.stl" not in public
    assert json.loads((out / "public/poses.json").read_text())["schema"] == "hsc.poses/1"


def test_rectangles_cover_marked_tiles_exactly() -> None:
    from hangar.system.acquire.fixed_tls import _rectangles

    mark = np.zeros((6, 8), bool)
    mark[1:4, 2:5] = True
    mark[4, 6] = True
    got = np.zeros_like(mark)
    for r0, r1, c0, c1 in _rectangles(mark):
        got[r0 : r1 + 1, c0 : c1 + 1] = True
    assert (got == mark).all()


def test_cloud_header_roundtrip(tmp_path: Path) -> None:
    from hangar.system.fusion import read_cloud
    from hangar.system.fusion.cloud import VERTEX, header

    v = np.zeros(3, VERTEX)
    v["x"] = [1, 2, 3]
    with (tmp_path / "c.ply").open("wb") as f:
        f.write(header(3))
        v.tofile(f)
    assert list(read_cloud(tmp_path / "c.ply")["x"]) == [1, 2, 3]


def test_tls_scan_of_a_wall_is_unbiased_and_noisy(tmp_path: Path) -> None:
    from hangar.artifacts.scans import Station
    from hangar.kernel.raycast import MeshScene
    from hangar.sim.scanners import FixedTlsWorld, InstallError

    scene = MeshScene()
    scene.add_mesh(*box_mesh([10, -5, -5], [10.1, 5, 5]), "wall")
    lay = StationLayout(
        "t", (Station("s", "leica-rtc700", (0.0, 0.0, 0.0), "upright"),), ((9.99, 0, 0),), 0.0
    )
    spec = TlsSpec.from_catalog(load_sensors()["leica-rtc700"])
    w = FixedTlsWorld(scene, lay, {"s": spec}, 3, InstallError(0, 0, 0))
    rec = w.scan("s", ScanWindow(-0.05, 0.05, -0.05, 0.05, 0.001, "x"), 0, tmp_path / "s")
    r = np.fromfile(tmp_path / "s/range.f32", "<f4")
    d = ScanWindow(-0.05, 0.05, -0.05, 0.05, 0.001, "x").directions()
    x = r * d[:, 0]
    assert rec.count == len(r) == 10_000
    assert abs(np.nanmean(x) - 10.0) < 0.005
    assert 0.0001 < np.nanstd(x) < 0.003


def test_thin_keeps_one_real_point_per_voxel(tmp_path: Path) -> None:
    from hangar.system.fusion import read_cloud
    from hangar.system.fusion.cloud import VERTEX, header
    from hangar.system.fusion.thin import thin

    v = np.zeros(4, VERTEX)
    v["x"] = [0.0001, 0.0002, 0.0105, 0.0205]
    v["ray"] = [1, 2, 3, 4]
    with (tmp_path / "c.ply").open("wb") as f:
        f.write(header(4))
        v.tofile(f)
    rep = thin(tmp_path / "c.ply", tmp_path / "t.ply", 0.01)
    out = read_cloud(tmp_path / "t.ply")
    assert rep["after"] == len(out) == 3
    assert set(out["ray"]) <= {1, 2, 3, 4} and {3, 4} <= set(out["ray"])


def test_collision_evidence_survives_rounds():
    from hangar.pipeline.run import contacts, derived_seed

    event = {"phase": "setup", "between": ["left", "object"]}
    assert contacts([{"collisions": [event]}, {"collisions": []}])["collisions"] == [event]
    assert contacts([{}])["collisions"] is None
    assert contacts([{"collisions": []}])["collisions"] == []
    assert len({derived_seed(7, name) for name in ("camera", "scanner", "judge")}) == 3


def test_score_failure_preserves_cloud(tmp_path, monkeypatch):
    from hangar.pipeline import run as runner

    pub = tmp_path / "public"
    (pub / "result").mkdir(parents=True)
    (tmp_path / "private").mkdir()
    (pub / "result/fuse.json").write_text('{"points":1,"sensors":["left"]}')
    (pub / "envelope.json").write_text('{"volumes_m3":{}}')
    cloud = pub / "result/cloud.ply"
    cloud.write_bytes(b"synthetic")

    def fail(*args):
        raise RuntimeError("forced")

    monkeypatch.setattr(runner, "judge", fail)
    result = ({"object": "test", "placement": {}}, object(), [], {})
    runner._finish(tmp_path, runner.RunConfig(), result)
    assert cloud.read_bytes() == b"synthetic"
    assert json.loads((tmp_path / "summary.json").read_text())["score_error"] == "RuntimeError"
    assert json.loads((tmp_path / "report.json").read_text())["sensors"] == ["left"]


def test_holdout_filter_applies_to_faults_and_cases(monkeypatch, tmp_path):
    import argparse

    from hangar.pipeline import cases

    config = tmp_path / "cases.toml"
    config.write_text("""[[case]]
id = "box"
mesh = ""
placements = [{name="a"}, {name="b",held_out=true}]
[[fault]]
id = "lost"
case = "box"
placement = "b"
""")
    monkeypatch.setattr(cases, "CASES", config)
    opts = argparse.Namespace(
        installation=config, all=True, held_out=False, placement=None, faults=True
    )
    assert [job[0] for job in cases.selected_jobs(opts)] == ["box/a"]
    opts.held_out = True
    assert [job[0] for job in cases.selected_jobs(opts)] == ["box/a", "box/b", "fault-lost/b"]


def test_managed_suite_partial_failure(tmp_path):
    from hangar.pipeline.managed import _artifacts, _failure

    cloud = tmp_path / "fixture/a/public/result/cloud.ply"
    cloud.parent.mkdir(parents=True)
    cloud.write_bytes(b"test")
    (tmp_path / "suite.json").write_text('{"fixture/a":{"score_error":"RuntimeError"}}')
    assert _failure(tmp_path) == "RuntimeError"
    assert _artifacts(tmp_path, {})["cloud/fixture/a"]["available"]
    (tmp_path / "fixture/a/summary.json").write_text("{}")
    (tmp_path / "fixture/a/report.json").write_text("{}")
    cloud.unlink()
    retained = _artifacts(tmp_path, {})
    assert retained["report/fixture/a"]["available"] and "cloud/fixture/a" not in retained


def _isolation_fixture(tmp_path):
    import trimesh

    from hangar.artifacts import Installation
    from hangar.kernel.coverage import hall_mesh
    from hangar.sim.cameras import capture
    from hangar.site import HALL, load_map

    pub = tmp_path / "work"
    private = tmp_path / "secret-case/private"
    private.mkdir(parents=True)
    truth = private / "truth.json"
    truth.write_text('{"placement":[0,0,0]}')
    upload = private.parent / "upload.stl"
    box = box_mesh([-3, -2, 0], [3, 2, 3])
    trimesh.Trimesh(*box).export(upload)
    site = tmp_path / "hall.stl"
    hall = trimesh.Trimesh(*hall_mesh(HALL))
    crane = trimesh.Trimesh(*box_mesh([-13, -20, 20], [-11, 20, 22]))
    (hall + crane).export(site)
    inst = Installation.load(ROOT / "config/layouts/recommended.installation.json")
    capture(inst, load_map(site), box, downsample=16).save(pub)
    installation = pub / "installation.json"
    inst.save(installation)

    return pub, site, installation, truth, upload


def test_neutral_system_process(monkeypatch, tmp_path):
    """Run the real child with no readable truth, then force reads via a public input."""
    import os
    import subprocess

    from hangar.artifacts import Envelope
    from hangar.pipeline import run as runner

    pub, site, installation, truth, upload = _isolation_fixture(tmp_path)
    private = truth.parent
    launch = subprocess.run

    def observe(cmd, **kwargs):
        assert cmd[1:4] == ["-I", "-m", "hangar.pipeline.system_side"]
        assert "CASE_ID" not in kwargs["env"]
        assert kwargs["cwd"] == pub
        assert "secret-case" not in str(cmd)
        return launch(cmd, **kwargs)

    monkeypatch.setenv("CASE_ID", "secret-case")
    monkeypatch.setattr(runner, "map_path", lambda: site)
    monkeypatch.setattr(runner.subprocess, "run", observe)
    opts = {"carve": {"pitch_m": 1.0, "exclude_inside": False}}
    # Root can bypass file modes. Withhold the inputs entirely in root-run CI.
    privileged = os.geteuid() == 0
    if privileged:
        private.parent.rename(tmp_path / "withheld")
    try:
        if not privileged:
            private.chmod(0)
            upload.chmod(0)
        runner._system("envelope", pub, "unused", opts)
        assert Envelope.load(pub).regions
        for forbidden in (truth, upload):
            installation.unlink()
            installation.symlink_to(forbidden)
            error = "FileNotFoundError" if privileged else "PermissionError"
            with pytest.raises(RuntimeError, match=error + ".*installation.json"):
                runner._system("envelope", pub, "unused", opts)
    finally:
        if not privileged:
            private.chmod(0o700)
            upload.chmod(0o600)


def test_object_clearance_triggers_setup_contact():
    from hangar.artifacts.scans import Station
    from hangar.kernel.raycast import MeshScene
    from hangar.pipeline.run import contacts
    from hangar.sim.scanners import FixedTlsWorld, InstallError

    obj = MeshScene()
    obj.add_mesh(*box_mesh([0.1, -1, -1], [0.5, 1, 1]), "object")
    stations = tuple(
        Station(name, "leica-rtc700", (x, 0.0, 0.0), "upright")
        for name, x in (("near", 0.0), ("clear", 2.0))
    )
    layout = StationLayout("test", stations, ((3.0, 0.0, 0.0),), 0.0)
    world = FixedTlsWorld(obj, layout, {}, 7, InstallError(0, 0, 0), object_scene=obj)
    log = {"collisions": world.collisions}
    assert contacts([log, log])["collisions"] == [
        {"between": ["near", "object"], "clearance_m": 0.1, "phase": "setup"}
    ]


def test_public_live_link_follows_the_scratch_and_goes(tmp_path: Path, monkeypatch) -> None:
    """The lab's live Run view reads public.live while the run goes; it never outlives the run."""
    import hangar.pipeline.run as pr
    from hangar.sim.cameras import Placement

    seen = {}

    def scan(obj, placement, pub, cfg):
        seen["live"] = (tmp_path / "run/public.live").resolve() == pub.resolve()
        (pub / "envelope.json").write_text("{}")
        return {}

    monkeypatch.setattr(pr, "_scan", scan)
    monkeypatch.setattr(pr, "_finish", lambda out, cfg, result: {})
    pr.run(None, Placement(), tmp_path / "run")
    assert seen["live"] and not (tmp_path / "run/public.live").exists()
    assert (tmp_path / "run/public/envelope.json").is_file()

    def boom(*_):
        raise RuntimeError("scan failed")

    monkeypatch.setattr(pr, "_scan", boom)
    with pytest.raises(RuntimeError):
        pr.run(None, Placement(), tmp_path / "run2")
    assert not (tmp_path / "run2/public.live").is_symlink()
