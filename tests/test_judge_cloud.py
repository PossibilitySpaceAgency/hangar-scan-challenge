"""Hand-computed cases for the final-cloud Judge."""

from pathlib import Path

import numpy as np
import pytest
import trimesh

from hangar.judge.cloud import PlyError, iter_ply_xyz, read_ply, score_cloud, score_files


def _grid_on_top(size: float, z: float, step: float = 0.001) -> np.ndarray:
    a = np.arange(-size / 2, size / 2 + 1e-9, step)
    x, y = np.meshgrid(a, a)
    return np.column_stack([x.ravel(), y.ravel(), np.full(x.size, z)])


def test_top_face_of_unit_cube_is_one_sixth():
    cube = trimesh.creation.box((1, 1, 1))
    result = score_cloud(cube, _grid_on_top(1.0, 0.5, 0.002), samples=60_000)
    # 2 mm grid: every top-face sample is within 1.5 mm of a point.
    assert result["coverage_3mm"] == pytest.approx(1 / 6, abs=0.01)
    assert result["rms_mm"] == pytest.approx(0.0, abs=1e-3)
    assert result["points"]["beyond_100mm"] == 0


def test_offset_cloud_covers_only_at_100mm_and_sets_rms():
    cube = trimesh.creation.box((1, 1, 1))
    result = score_cloud(cube, _grid_on_top(1.0, 0.55, 0.005), samples=60_000)
    assert result["coverage_3mm"] == 0.0
    # Top face plus a 50 mm band of the four sides near the top edge.
    assert result["coverage_100mm"] == pytest.approx((1 + 4 * 0.05) / 6, abs=0.015)
    assert result["rms_mm"] == pytest.approx(50.0, abs=0.5)


def test_points_beyond_100mm_are_excluded():
    cube = trimesh.creation.box((1, 1, 1))
    result = score_cloud(cube, _grid_on_top(1.0, 0.7, 0.01), samples=10_000)
    assert result["coverage_100mm"] == 0.0
    assert result["rms_mm"] is None
    assert result["points"]["beyond_100mm_share"] == 1.0


def test_lost_component_is_reported():
    a = trimesh.creation.box((1, 1, 1))
    b = trimesh.creation.box((0.2, 0.2, 0.2))
    b.apply_translation((3, 0, 0))
    both = trimesh.Trimesh(
        np.vstack([a.vertices, b.vertices]), np.vstack([a.faces, b.faces + len(a.vertices)])
    )
    cloud = trimesh.sample.sample_surface(a, 300_000, seed=1)[0]
    result = score_cloud(both, cloud, samples=40_000)
    comps = result["components"]
    assert comps["count"] == 2
    assert comps["with_no_coverage"] == 1
    small = min(comps["largest"], key=lambda c: c["area_m2"])
    assert small["coverage_100mm"] == 0.0
    assert result["coverage_100mm"] == pytest.approx(6 / 6.24, abs=0.01)
    # U7: each reported part says where it is, inside its own bounds
    assert small["centroid_m"] == pytest.approx([3.0, 0.0, 0.0], abs=1e-6)
    lo, hi = np.array(small["bbox_m"])
    assert np.allclose(lo, [2.9, -0.1, -0.1]) and np.allclose(hi, [3.1, 0.1, 0.1])


def test_empty_cloud_scores_zero():
    result = score_cloud(trimesh.creation.box((1, 1, 1)), np.empty((0, 3)), samples=1000)
    assert result["coverage_3mm"] == 0.0 and result["rms_mm"] is None


def _write_ply(path: Path, xyz: np.ndarray, binary: bool) -> None:
    head = ["ply", f"format {'binary_little_endian' if binary else 'ascii'} 1.0"]
    head += [f"element vertex {len(xyz)}", "property float x", "property float y"]
    head += ["property float z", "property uchar sensor", "end_header"]
    with path.open("wb") as f:
        f.write(("\n".join(head) + "\n").encode())
        if binary:
            v = np.empty(len(xyz), dtype=[("xyz", "<f4", 3), ("sensor", "u1")])
            v["xyz"], v["sensor"] = xyz, 3
            v.tofile(f)
        else:
            for p in xyz:
                f.write(f"{p[0]} {p[1]} {p[2]} 3\n".encode())


@pytest.mark.parametrize("binary", [True, False])
def test_ply_reader_keeps_provenance(tmp_path, binary):
    xyz = np.array([[0, 0, 0.5], [0.1, 0.2, 0.5]], dtype=np.float32)
    path = tmp_path / "c.ply"
    _write_ply(path, xyz, binary)
    cloud = read_ply(path)
    assert np.allclose(cloud.xyz, xyz)
    assert cloud.fields == ("x", "y", "z", "sensor")
    assert (cloud.extra["sensor"] == 3).all()
    mesh_path = tmp_path / "cube.stl"
    trimesh.creation.box((1, 1, 1)).export(mesh_path)
    # Loaded with process=False, so every face has its own vertices: still one component.
    result = score_files(mesh_path, path, samples=1000)
    assert result["ply"]["provenance_fields"] == ["sensor"]
    assert result["components"]["count"] == 1


def test_truncated_ply_is_rejected(tmp_path):
    path = tmp_path / "c.ply"
    _write_ply(path, np.zeros((10, 3), np.float32), True)
    path.write_bytes(path.read_bytes()[:-5])
    with pytest.raises(PlyError):
        read_ply(path)


def test_lost_components_beyond_the_reported_list_still_count():
    boxes = []
    for i in range(6):
        b = trimesh.creation.box((1, 1, 1) if i == 0 else (0.3, 0.3, 0.3))
        b.apply_translation((3 * i, 0, 0))
        boxes.append(b)
    v = np.vstack([b.vertices for b in boxes])
    f = np.vstack([b.faces + 8 * i for i, b in enumerate(boxes)])
    cloud = trimesh.sample.sample_surface(boxes[0], 300_000, seed=1)[0]
    result = score_cloud(trimesh.Trimesh(v, f), cloud, samples=40_000, max_components=2)
    assert result["components"]["reported"] == 2
    assert result["components"]["with_no_coverage"] == 5


def test_streamed_chunks_and_memory_mapped_file_match_the_array(tmp_path):
    cube = trimesh.creation.box((1, 1, 1))
    xyz = _grid_on_top(1.0, 0.5, 0.004).astype(np.float32)
    xyz[::7, 2] += 0.02  # some points 20 mm off, so RMS is non-trivial
    whole = score_cloud(cube, xyz, samples=20_000)
    chunked = score_cloud(cube, (xyz[i : i + 997] for i in range(0, len(xyz), 997)),
                          samples=20_000)  # fmt: skip
    path = tmp_path / "c.ply"
    _write_ply(path, xyz, binary=True)
    fmt, fields, chunks = iter_ply_xyz(path, 1000)
    streamed = score_cloud(cube, chunks, samples=20_000)
    assert fmt == "binary_little_endian" and fields[-1] == "sensor"
    for r in (chunked, streamed):
        assert r["coverage_3mm"] == whole["coverage_3mm"]
        assert r["coverage_100mm"] == whole["coverage_100mm"]
        assert r["rms_mm"] == pytest.approx(whole["rms_mm"], rel=1e-9)
        assert r["points"] == whole["points"]


def test_mixed_rms_exclusions_and_distances():
    from hangar.judge.cloud.score import score_with_distances

    mesh = trimesh.Trimesh([[0, 0, 0], [0.001, 0, 0], [0, 0.001, 0]], [[0, 1, 2]])
    pts = np.array([[0, 0, 0.001], [0, 0, 0.005], [0, 0, 0.101]])
    score, distances = score_with_distances(mesh, pts, samples=100)
    assert score["rms_mm"] == pytest.approx(np.sqrt(13))
    assert score["points"]["beyond_100mm"] == 1
    assert score["points"]["within_3mm"] == 1
    assert score["metric_version"] == score["threshold_version"] == "cloud/1"
    assert score["coverage_3mm"] == score["coverage_100mm"] == 1.0
    assert np.all(distances < 0.003)


def test_coverage_map_scores_the_ground_platform_alone(tmp_path):
    """Before/after: a fused cloud tagged by platform also gets the ground points' coverage."""
    import json

    from hangar.judge.cloud.coverage_map import write

    cube = trimesh.creation.box((1, 1, 1))
    top = _grid_on_top(1.0, 0.5, 0.002)
    bottom = _grid_on_top(1.0, -0.5, 0.002)
    xyz = np.vstack([bottom, top]).astype(np.float32)
    v = np.empty(len(xyz), dtype=[("xyz", "<f4", 3), ("mask", "u1")])
    v["xyz"], v["mask"] = xyz, 1
    v["mask"][len(bottom) :] = 2  # only the drone saw the top
    v["mask"][: len(bottom) // 2] = 3  # both saw half the bottom
    path = tmp_path / "cloud.ply"
    head = ["ply", "format binary_little_endian 1.0", f"element vertex {len(xyz)}",
            "property float x", "property float y", "property float z",
            "property uchar mask", "end_header"]  # fmt: skip
    with path.open("wb") as f:
        f.write(("\n".join(head) + "\n").encode())
        v.tofile(f)
    out = write(tmp_path, cube, path, seed=1, samples=12_000)
    assert out["coverage_3mm"] == pytest.approx(2 / 6, abs=0.02)
    assert out["ground_only"]["coverage_3mm"] == pytest.approx(1 / 6, abs=0.02)
    npz = np.load(tmp_path / "coverage-map.npz")
    assert npz["dist_ground_mm"].shape == npz["dist_mm"].shape
    assert (npz["dist_ground_mm"] >= npz["dist_mm"] - 1e-3).all()
    assert (
        json.loads((tmp_path / "coverage-map.json").read_text())["ground_only"]
        == out["ground_only"]
    )
