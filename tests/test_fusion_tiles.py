"""Cross-platform weighted fusion with edge and output-budget checks."""

import numpy as np
import pytest

from hangar.judge.cloud import iter_ply_xyz
from hangar.system.fusion.tiles import FUSED, Returns, merge_stages


def _returns(z, platform=0, sign=1):
    xyz = np.zeros((len(z), 3))
    xyz[:, 2] = z
    return Returns(
        xyz,
        np.full(len(z), 0.001 * (1 + platform)),
        np.tile([0, 0, sign], (len(z), 1)),
        platform,
        platform,
        70000,
        np.arange(len(z)),
    )


def test_weighted_provenance(tmp_path):
    rep = merge_stages(
        iter([_returns([0.001], 1), _returns([0])]), ["ground:a", "drone:b"], tmp_path
    )
    assert rep["points"] == 1 and rep["merged"]["both_contributed"] == 1
    path = tmp_path / "cloud.ply"
    _, names, chunks = iter_ply_xyz(path, 100)
    assert names == FUSED.names and FUSED.itemsize == 28
    assert next(chunks)[0, 2] == pytest.approx(0.0002)
    v = np.frombuffer(path.read_bytes().split(b"end_header\n")[1], FUSED)[0]
    assert v["sigma_mm"] == pytest.approx(1 / np.sqrt(1.25))
    assert [v[k] for k in ("sensor", "platform", "scan", "ray", "n", "mask")] == [
        0,
        0,
        70000,
        0,
        2,
        3,
    ]


def test_plate_keeps_opposed_faces(tmp_path):
    merge_stages([_returns([0.0001]), _returns([0.0011], 1, -1)], ["ground:a", "drone:b"], tmp_path)
    _, _, chunks = iter_ply_xyz(tmp_path / "cloud.ply", 100)
    np.testing.assert_allclose(np.sort(next(chunks)[:, 2]), [0.0001, 0.0011])


def test_budget_ladder_and_rejection(tmp_path):
    rep = merge_stages([_returns([0, 0.0018])], ["ground:a"], tmp_path, max_points=1)
    assert rep["voxel_m"] == 0.002
    with pytest.raises(ValueError, match="budget exceeded"):
        merge_stages([_returns([-0.0001, 0.0001])], ["ground:a"], tmp_path / "fail", max_points=1)
    assert not list((tmp_path / "fail").iterdir())


def test_sigma_and_multiplicity_cap(tmp_path):
    from hangar.artifacts.scans import TlsSpec
    from hangar.catalog import load_sensors
    from hangar.system.fusion import read_cloud
    from hangar.system.fusion.tiles import drone_sigma, ground_sigma

    spec = TlsSpec.from_catalog(load_sensors()["leica-rtc700"])
    r = np.array([2.0, 4.0])
    np.testing.assert_allclose(ground_sigma(spec, r, 2) ** 2, spec.point_sigma_m(r) ** 2 + 1e-6)
    np.testing.assert_allclose(
        drone_sigma(r, 0.001, 2, 0.0001, np.array([0.0, np.nan])) ** 2,
        [1e-6 + 4e-8 + 2.5e-7, 16e-6 + 16e-8 + 9e-6],
    )
    merge_stages([_returns(np.zeros(300))], ["ground:a"], tmp_path)
    v = read_cloud(tmp_path / "cloud.ply")
    assert len(v) == 1 and v["n"][0] == 255
    assert v["sigma_mm"][0] == pytest.approx(1 / np.sqrt(300))


def test_opposed_pair_away_from_best(tmp_path):
    from hangar.system.fusion import read_cloud

    batch = _returns([0.0001, 0.0002, 0.0003])
    batch.normals[:] = [[1, 0, 0], [0, 1, 0], [0, -1, 0]]
    merge_stages([batch], ["ground:a"], tmp_path)
    v = read_cloud(tmp_path / "cloud.ply")
    assert len(v) == 2 and sorted(v["n"]) == [1, 2]


def test_four_mm_limit_still_preserves_thin_edges(tmp_path):
    rep = merge_stages([_returns([0, 0.0035])], ["a"], tmp_path, max_points=1)
    assert rep["voxel_m"] == 0.004 and rep["points"] == 1
    with pytest.raises(ValueError, match="budget exceeded"):
        merge_stages(
            [_returns([0]), _returns([0.0035], sign=-1)], ["a"], tmp_path / "opposed", max_points=1
        )


def test_ladder_skips_voxels_whose_key_count_already_overflows(tmp_path, monkeypatch):
    import hangar.system.fusion.tiles as tiles

    tried = []
    attempt = tiles._attempt
    monkeypatch.setattr(tiles, "_attempt", lambda t, v, n: tried.append(v) or attempt(t, v, n))
    z = np.arange(5) * 0.0024  # four or five cells up to 3 mm, three at 4 mm
    rep = merge_stages([_returns(z)], ["ground:a"], tmp_path, max_points=3)
    assert rep["voxel_m"] == 0.004 and tried == [0.004]
    # Opposed faces still fail at a voxel whose key count fits: the full merge decides.
    rep = merge_stages(
        [_returns([0, 0.0035]), _returns([0.0001], sign=-1)], ["a"], tmp_path / "o", max_points=2
    )
    assert rep["points"] <= 2
