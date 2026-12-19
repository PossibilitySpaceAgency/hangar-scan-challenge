"""Offline fixture integrity. No placement data enters the scanner or planner."""

import json
import tomllib
from pathlib import Path

import numpy as np
import pytest
import trimesh

from hangar.judge.cloud.score import SAMPLES, SEED
from hangar.lab.viewport import meshes
from hangar.sim.cameras import Placement, place_object
from hangar.site import HALL, load_map

ROOT = Path(__file__).resolve().parents[1]
SUITE = tomllib.loads((ROOT / "config/cases.toml").read_text())
OBJECTS = [case for case in SUITE["case"] if case["mesh"]]
# The 787 is the challenge's own mesh: the public export leaves it out (judges have it), so its
# mesh checks skip there instead of failing.
CHALLENGE = "b787"


def _need_mesh(case: dict) -> None:
    if case["id"] == CHALLENGE and not (ROOT / case["mesh"]).is_file():
        pytest.skip("challenge 787 mesh not present (not redistributed in the public export)")


LARGE = {
    "crawler-transporter",
    "shuttle-orbiter",
    "patrol-vessel",
    "truss-bridge",
    "process-vessel",
}


def test_fifteen_objects_and_separate_negative_control():
    ids = {case["id"] for case in OBJECTS}
    assert len(ids) == len(OBJECTS) == len({c["name"] for c in OBJECTS}) == 15
    assert [case["id"] for case in SUITE["case"] if not case["mesh"]] == ["empty"]
    present = {c["id"]: ROOT / c["mesh"] for c in OBJECTS}
    if not (ROOT / next(c["mesh"] for c in OBJECTS if c["id"] == CHALLENGE)).is_file():
        present.pop(CHALLENGE)
    assert meshes(ROOT / ".local") == present
    public = {
        (c["id"], p["name"])
        for c in SUITE["case"]
        for p in c["placements"]
        if not p.get("held_out")
    }
    assert ids >= LARGE
    assert all((f["case"], f["placement"]) in public for f in SUITE["fault"])


@pytest.mark.parametrize("case", OBJECTS, ids=[c["id"] for c in OBJECTS])
def test_surface_sampling(case):
    _need_mesh(case)
    path = ROOT / case["mesh"]
    assert path.with_name("SOURCE.md").is_file()
    v, t = place_object(path, Placement())
    mesh = trimesh.Trimesh(v, t, process=False)
    assert np.isfinite(v).all() and (mesh.area_faces > 0).all()
    # Monte Carlo precision of the global coverage fraction, independent of STL tessellation.
    assert 1.96 * np.sqrt(0.25 / SAMPLES) < 0.0022
    # A dense independent draw for the five additional hangar-scale fixtures.
    large = case["id"] in LARGE
    if large:
        assert np.all(np.ptp(v[:, :2], axis=0) >= [35, 11])
    count = 2_000_000 if large else SAMPLES
    points = trimesh.sample.sample_surface(mesh, count, seed=SEED)[0]
    assert np.isfinite(points).all()
    assert np.count_nonzero(points[:, 2] > 0.003) >= (1_900_000 if large else 150_000)


def clearance(v, t, site):
    # Enclose every triangle, including long edges. Split the aircraft along X so its
    # unoccupied corners cannot spuriously collide with the stairs or the launch pads.
    structure = site.vertices[site.triangles]
    structure = structure[structure[:, :, 2].max(axis=1) > 0]
    config = json.loads((ROOT / "config/stations/ground-drone.json").read_text())["drone"]
    x, y, z = config["home_m"]
    pads = np.array([[x - 3 * k, y, z] for k in range(config["count"] + 1)])
    low = np.vstack([structure.min(axis=1), pads])
    high = np.vstack([structure.max(axis=1), pads])
    groups = np.floor(v[t[:, 0], 0] / 8)
    margin = np.inf
    for group in np.unique(groups):
        block = v[t[groups == group].ravel()]
        gap = np.maximum(low - block.max(0), block.min(0) - high).max(axis=1)
        margin = min(margin, gap.min())
    return margin


@pytest.mark.parametrize("case", OBJECTS, ids=[c["id"] for c in OBJECTS])
def test_placements(case):
    _need_mesh(case)
    a, b = case["placements"]
    assert a["name"] == "a" and not a.get("held_out")
    assert b["name"] == "b" and b["held_out"]
    assert (a["x"], a["y"]) != (b["x"], b["y"])
    site = load_map()
    for p in (a, b):
        v, t = place_object(ROOT / case["mesh"], Placement(p["x"], p["y"], p["yaw"]))
        assert abs(v[:, 2].min()) < 1e-6
        assert np.abs(v[:, 0]).max() < HALL.half_x_m
        assert np.abs(v[:, 1]).max() < HALL.half_y_m
        assert v[:, 2].max() < HALL.eave_z_m
        # A wheel, rail, or base footprint must span two dimensions at floor level.
        feet = v[v[:, 2] < 0.001, :2]
        assert np.linalg.matrix_rank(feet - feet.mean(axis=0), tol=0.01) == 2
        assert clearance(v, t, site) >= 2.0, (case["id"], p["name"])
        for fault in SUITE["fault"]:
            if (fault["case"], fault["placement"]) == (
                case["id"],
                p["name"],
            ) and "crane_capture_x_m" in fault:
                assert clearance(v, t, site.with_crane_at(fault["crane_capture_x_m"])) >= 2.0
