"""Design coverage and mount check on the analytic hall."""

import numpy as np

from hangar.artifacts import CoverageMap, Installation, InstalledCamera
from hangar.design import coverage_map, mount_check
from hangar.kernel.camera import Camera, Intrinsics, Pose
from hangar.kernel.coverage import hall_mesh
from hangar.site import HALL, HangarMap


def _hall() -> HangarMap:
    v, t = hall_mesh(HALL)
    t = t[:-4]  # drop the roof: an open shell, like the real map, so no node is "inside"
    return HangarMap(v, t, np.zeros(len(t), np.int64), np.zeros(len(t), bool), 0.0, "hall")


def test_coverage_map_round_trip_and_mounts(tmp_path):
    k = Intrinsics(400, 300, 2e-5, 4e-3)
    cams = (
        InstalledCamera("a", "assumed:t", k, Pose.look_at([39.7, 35.7, 3], [0, 0, 8])),
        InstalledCamera("b", "assumed:t", k, Pose.look_at([0, 0, 15], [0, 0, 0])),  # mid-air
    )
    inst = Installation("t2", cams)
    cov = coverage_map(inst, _hall(), pitch_m=4.0)
    assert cov.stats["cells"] == cov.denominator_cells > 0
    assert 0 < cov.stats["views_ge1_pct"] <= 100
    cov.save(tmp_path)
    back = CoverageMap.load(tmp_path)
    np.testing.assert_array_equal(back.views, cov.views)
    rows = {r["camera"]: r for r in mount_check(inst, _hall())}
    # Open3D's inside test is ray parity, unreliable on this open shell, so check the gap flags.
    assert rows["a"]["distance_to_structure_m"] == 0.3
    assert not any(f.startswith("no_structure") for f in rows["a"]["flags"])
    assert "no_structure_within_0.6m" in rows["b"]["flags"] and not rows["b"]["ok"]


def test_multiview_rewards_cameras_above_and_reports_occlusion():
    from hangar.design.exposure import CELL_SEEN, occlusion
    from hangar.design.multiview import multiview

    hall = _hall()
    k = Intrinsics(400, 300, 2e-5, 4e-3)
    low = Camera("low", k, Pose.look_at([39.7, 35.7, 3], [0, 0, 8]))
    roof = Camera("roof", k, Pose.look_at([0, 0, 29], [0, 0, 0]))
    a = multiview([low], hall.scene(), hall.labels, pitch_m=4.0)
    b = multiview([low, roof], hall.scene(), hall.labels, pitch_m=4.0)
    assert b.stats["up_ge1_pct"] > a.stats["up_ge1_pct"]
    assert b.stats["objective"] > a.stats["objective"]
    rep, cls, _ = occlusion(b, ([-4, -4, 0], [4, 4, 8]))
    assert rep["cells"] > 0 and (cls == CELL_SEEN).any()
    assert rep["seen_pct"] + rep["hidden_by_hangar_pct"] + rep["out_of_frame_pct"] == 100


def test_painted_surfaces_floor_overlap(tmp_path):
    from hangar.design.exposure import painted_surfaces
    from hangar.design.reports import write_reports

    k = Intrinsics(400, 300, 2e-5, 4e-3)
    cams = tuple(
        InstalledCamera(f"roof{i}", "assumed:t", k, Pose.look_at([x, 0, 30], [x, 0, 0]))
        for i, x in enumerate((-5.0, 5.0))
    )
    inst = Installation("roof2", cams)
    p = painted_surfaces(inst, _hall(), spacing_m=2.0)
    assert p.stats["floor_roof_views_ge2_pct"] > 0
    assert set(p.stats["per_camera_m2"]) == {"roof0", "roof1"}
    out = write_reports(tmp_path, inst, _hall(), pitch_m=4.0)
    assert (tmp_path / "multiview.npz").is_file() and (tmp_path / "painted.npz").is_file()
    assert out["multiview"]["cells"] > 0
