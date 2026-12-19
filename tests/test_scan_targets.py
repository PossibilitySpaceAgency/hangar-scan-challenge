"""System boundary hints, case subprocess and lab HTTP projection."""

import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
import pytest

from hangar.artifacts import Envelope, Installation
from hangar.artifacts.envelope import CANDIDATE, RULED_OUT, UNRESOLVED, GridSpec
from hangar.lab.server import Store, serve_in_thread
from hangar.site import HangarMap, map_available
from hangar.system.scan_targets import write_targets


def test_boundary_priority_and_gaps(tmp_path: Path) -> None:
    grid = GridSpec((-4.0, -4.0, 0.0), 1.0, (9, 9, 9))
    cls = np.full(grid.shape, RULED_OUT, np.int8)
    cls[4, 4, 4] = CANDIDATE
    cls[4, 4, 5] = cls[4, 4, 6] = cls[4, 4, 7] = UNRESOLVED
    cls[0, 0, 0] = UNRESOLVED
    counts = np.zeros(cls.size, np.uint8)
    env = Envelope(grid, cls.ravel(), counts, counts, counts, (), "fixture")
    floor = HangarMap(
        np.array([[-10.0, -10.0, 0.0], [10.0, -10.0, 0.0], [0.0, 10.0, 0.0]]),
        np.array([[0, 1, 2]]),
        np.array([0]),
        np.array([False]),
        0.0,
        "fixture",
    )
    write_targets(tmp_path, env, Installation("fixture", ()), floor)
    result = json.loads((tmp_path / "scan_targets.json").read_bytes())
    assert result["keep_out"] == {"classes": ["candidate", "unresolved"], "margin_m": 0.5}
    assert [(g["volume_m3"], g["contact_m2"], g["rank"]) for g in result["gaps"]] == [(3.0, 1.0, 0)]
    patches = result["patches"]
    assert sum(p["area_m2"] for p in patches) == 6
    assert all(p["priority"] == 2 and p["id"] == i for i, p in enumerate(patches))
    (top,) = [p for p in patches if p["faces_toward"] == "unknown"]
    assert top["access"] == "overhead" and not top["viewpoint_free"]
    assert sum(p["viewpoint_free"] for p in patches) == 5


def _floor(z: float) -> HangarMap:
    v = np.array([[-50.0, -50.0, z], [50.0, -50.0, z], [0.0, 50.0, z]])
    return HangarMap(v, np.array([[0, 1, 2]]), np.array([0]), np.array([False]), 0.0, "fixture")


def test_box_on_floor_sides_go_to_ground_and_top_to_air(tmp_path: Path) -> None:
    """E-6: a ground scanner reaches the low sides of a box; only the drone sees its top."""
    grid = GridSpec((-12.0, -12.0, 0.25), 0.5, (49, 49, 16))
    c = grid.centres().reshape(*grid.shape, 3)
    cls = np.full(grid.shape, RULED_OUT, np.int8)
    cls[(np.abs(c[..., 0]) <= 1) & (np.abs(c[..., 1]) <= 1) & (c[..., 2] <= 1.5)] = CANDIDATE
    counts = np.zeros(cls.size, np.uint8)
    env = Envelope(grid, cls.ravel(), counts, counts, counts, (), "fixture")
    write_targets(tmp_path, env, Installation("fixture", ()), _floor(-0.6))
    result = json.loads((tmp_path / "scan_targets.json").read_bytes())
    for p in result["patches"]:
        top = p["normal"] == [0, 0, 1]
        assert p["assign"] == ("air" if top else "ground"), p
        assert p["value"] == round(p["area_m2"] * 1.5, 2)  # no camera views: high uncertainty
        if not top:
            assert abs(p["reach"]["ground"][2] - 1.0) < 0.2
    assert result["value_by_assign"]["explore"] == 0


def test_gaps_are_cut_into_tiles_and_ranked_by_contact(tmp_path: Path) -> None:
    """E-7: a long unresolved band touching the candidate becomes tiles, nearest first."""
    grid = GridSpec((-20.0, -2.0, 0.0), 1.0, (41, 5, 5))
    cls = np.full(grid.shape, RULED_OUT, np.int8)
    cls[20, 2, 1] = CANDIDATE
    cls[:, 2, 2] = UNRESOLVED  # a 41 m band over the candidate
    counts = np.zeros(cls.size, np.uint8)
    env = Envelope(grid, cls.ravel(), counts, counts, counts, (), "fixture")
    write_targets(tmp_path, env, Installation("fixture", ()), _floor(-5.0))
    gaps = json.loads((tmp_path / "scan_targets.json").read_bytes())["gaps"]
    assert sum(g["volume_m3"] for g in gaps) == 41
    assert max(g["bbox_max_m"][0] - g["bbox_min_m"][0] for g in gaps) <= 8
    assert gaps[0]["contact_m2"] == 1 and gaps[0]["bbox_min_m"][0] <= 0 <= gaps[0]["bbox_max_m"][0]


@pytest.mark.skipif(not map_available(), reason="hangar map not present")
def test_case_system_writes_targets(tmp_path: Path) -> None:
    out = tmp_path / "cases"
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-m",
            "hangar.pipeline",
            "case",
            "--case",
            "empty",
            "--placement",
            "a",
            "--out",
            str(out),
            "--pitch",
            "2",
            "--downsample",
            "32",
        ],
        check=True,
    )
    targets = json.loads((out / "empty/a/scan_targets.json").read_bytes())
    assert targets["schema"] == "hsc.scan_targets/1"
    assert targets["patches"] == targets["gaps"] == targets["regions"] == []


def test_lab_scan_targets(tmp_path: Path) -> None:
    folder = tmp_path / "cases/object/a"
    folder.mkdir(parents=True)
    artifact = folder / "scan_targets.json"
    artifact.write_text('{"schema":"hsc.scan_targets/1"}')
    server, _ = serve_in_thread(Store(tmp_path, tmp_path / "local"))
    url = f"http://127.0.0.1:{server.server_address[1]}/api"
    try:
        with urllib.request.urlopen(url + "/index") as response:
            assert json.load(response)["cases"][0]["placements"][0]["scan_targets"]
        endpoint = url + "/scan_targets/object/a"
        with urllib.request.urlopen(endpoint) as response:
            assert response.headers.get_content_type() == "application/json"
            assert response.read() == artifact.read_bytes()
        (folder / "private.json").write_text("{}")
        artifact.unlink()
        artifact.symlink_to("private.json")
        with pytest.raises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(endpoint)
        assert error.value.code == 404
    finally:
        server.shutdown()
        server.server_close()
