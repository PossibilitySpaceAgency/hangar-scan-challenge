"""Round trips and schema checks for the cross-part artifacts."""

import json

import numpy as np
import pytest

from hangar.artifacts import (
    CANDIDATE,
    CHANGE,
    NO_DATA,
    Envelope,
    GridSpec,
    Installation,
    InstalledCamera,
    Measurements,
    Region,
)
from hangar.kernel.camera import Intrinsics, Pose


def _installation() -> Installation:
    cam = InstalledCamera(
        "low-pp",
        "assumed:test",
        Intrinsics(640, 480, 3e-6, 6e-3, k1=-0.01),
        Pose.look_at([30, 30, 2], [0, 0, 10]),
        {"kind": "wall", "structure": "wall +x"},
    )
    return Installation("t8", (cam,), crane_x_m=-12.0, bom=({"item": "x", "usd": 1},))


def test_installation_round_trip(tmp_path):
    inst = _installation()
    inst.save(tmp_path / "i.json")
    back = Installation.load(tmp_path / "i.json")
    assert back.to_dict() == inst.to_dict()
    cam = back.kernel_cameras()[0]
    np.testing.assert_allclose(cam.pose.rotation, inst.cameras[0].pose.rotation)
    assert cam.intrinsics.k1 == -0.01


def test_installation_rejects_unknown_schema(tmp_path):
    d = _installation().to_dict() | {"schema": "other/1"}
    (tmp_path / "i.json").write_text(json.dumps(d))
    with pytest.raises(ValueError):
        Installation.load(tmp_path / "i.json")


def test_measurements_round_trip_and_codes(tmp_path):
    m = np.zeros((4, 5), np.uint8)
    m[0, 0], m[1, 1] = CHANGE, NO_DATA
    Measurements("t8", {"low-pp": m}, 8).save(tmp_path)
    back = Measurements.load(tmp_path)
    assert back.downsample == 8
    np.testing.assert_array_equal(back.masks["low-pp"], m)
    with pytest.raises(ValueError):
        Measurements("t8", {"x": np.full((2, 2), 7, np.uint8)})


def test_envelope_round_trip(tmp_path):
    grid = GridSpec((-1.0, -1.0, 0.5), 1.0, (2, 2, 2))
    assert grid.centres().shape == (8, 3)
    cls = np.full(8, CANDIDATE, np.int8)
    zeros = np.zeros(8, np.uint8)
    reg = Region(1, 8, 8.0, (-1, -1, 0.5), (0, 0, 1.5), (-0.5, -0.5, 1.0), 2.0)
    env = Envelope(grid, cls, zeros, zeros, zeros, (reg,), "t8", {"m": "carve"}, None)
    env.save(tmp_path)
    back = Envelope.load(tmp_path)
    assert back.regions == env.regions
    assert back.volumes_m3()["candidate"] == 8.0


def test_sensor_ply_header_and_vertex_bytes():
    import struct

    from hangar.artifacts.ply import VERTEX, header

    assert header(1) == (
        b"ply\nformat binary_little_endian 1.0\ncomment world metres\n"
        b"element vertex 0000000000000001\nproperty float x\nproperty float y\n"
        b"property float z\nproperty uchar sensor\nend_header\n"
    )
    assert len(header(0)) == len(header(10**16 - 1))
    point = np.array([((1, -2, 3.5), 255)], dtype=VERTEX)
    assert point.tobytes() == struct.pack("<fffB", 1, -2, 3.5, 255)
    for invalid in (-1, 10**16):
        with pytest.raises(ValueError):
            header(invalid)


def test_landmarks_version_and_legacy_masks(tmp_path):
    rows = {"cam": {"capture": [[1.0, 22.0, 33.0]]}}
    Measurements("demo", {"cam": np.zeros((2, 2), np.uint8)}, landmarks=rows).save(tmp_path)
    path = tmp_path / "measurements.json"
    data = json.loads(path.read_text())
    assert data["schema"] == "hsc.measurements/2"
    assert Measurements.load(tmp_path).landmarks == rows
    del data["landmarks"]
    path.write_text(json.dumps(dict(data, schema="hsc.measurements/1")))
    assert not Measurements.load(tmp_path).landmarks


def test_ground_scan_schema_rejects_mismatched_grids(tmp_path):
    from hangar.artifacts.scans import GroundScan

    folder = tmp_path / "station-3"
    folder.mkdir()
    rec = GroundScan(3, (-5.0, 5.0, 0.0, 5.0), 0.01, "x9")
    rec.save(folder)
    meta = rec.metadata()
    ranges = folder / "range.f32"
    ranges.write_bytes(bytes(4 * meta["cols"] * meta["rows"]))
    assert GroundScan.load(folder) == rec
    ranges.write_bytes(b"")
    with pytest.raises(ValueError, match="incomplete"):
        GroundScan.load(folder)
    path = folder / "scan.json"
    data = json.loads(path.read_text())
    path.write_text(json.dumps(dict(data, rows=100)))
    with pytest.raises(ValueError, match="grid"):
        GroundScan.load(folder)
    path.write_text(json.dumps(dict(data, schema="unknown")))
    with pytest.raises(ValueError, match="expected"):
        GroundScan.load(folder)
