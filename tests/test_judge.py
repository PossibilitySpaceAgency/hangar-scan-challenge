"""Judge scores on a hand-built envelope."""

import numpy as np

from hangar.artifacts import CANDIDATE, RULED_OUT, Envelope, GridSpec
from hangar.judge import score_envelope
from hangar.kernel.raycast import box_mesh


def _env(cls_value: int) -> Envelope:
    g = GridSpec((0.5, 0.5, 0.5), 1.0, (4, 4, 4))
    cls = np.full(64, RULED_OUT, np.int8)
    ijk = np.stack(np.meshgrid(*[np.arange(4)] * 3, indexing="ij"), -1).reshape(-1, 3)
    inner = (ijk < 2).all(1)
    cls[inner] = cls_value
    z = np.zeros(64, np.uint8)
    return Envelope(g, cls, z, z, z, (), "t")


def test_retained_box_and_lost_box():
    box = box_mesh([0.1, 0.1, -0.01], [1.9, 1.9, 1.9])  # dips 1 cm below the floor like the 787
    good = score_envelope(_env(CANDIDATE), box)
    assert good["surface_retained"] == 1.0
    assert 0.1 < good["surface_below_floor"] < 0.25  # the bottom face
    assert good["checks"]["E3_surface_retained"]
    bad = score_envelope(_env(RULED_OUT), box)
    assert bad["surface_retained"] == 0.0
    assert not bad["checks"]["E5_useful"]


def test_empty_counts_false_positives():
    s = score_envelope(_env(CANDIDATE), None)
    assert s["false_positive_m3"] == 8.0
    assert not s["checks"]["E5_empty_no_candidates"]


def test_model_coverage_box_seen_from_above(tmp_path):
    from hangar.artifacts import Installation, InstalledCamera
    from hangar.judge.exposure import model_coverage, save_exposure
    from hangar.kernel.camera import Intrinsics, Pose
    from hangar.kernel.coverage import hall_mesh
    from hangar.kernel.raycast import box_mesh
    from hangar.site import HALL, HangarMap

    v, t = hall_mesh(HALL)
    t = t[:-4]
    hm = HangarMap(v, t, np.zeros(len(t), np.int64), np.zeros(len(t), bool), 0.0, "hall")
    k = Intrinsics(400, 300, 2e-5, 4e-3)
    cams = (InstalledCamera("top", "assumed:t", k, Pose.look_at([0, 0, 28], [0, 0, 0])),)
    stats, arrays = model_coverage(Installation("one", cams), hm, box_mesh([-1, -1, 0], [1, 1, 2]))
    assert stats["up_facing_views_ge2_pct"] == 0 and stats["views_ge1_pct"] > 0
    assert stats["per_camera_m2"]["top"] >= 3.5  # the 4 m2 top, give or take sampling
    save_exposure(tmp_path, stats, arrays)
    assert (tmp_path / "exposure.npz").is_file()


def test_small_detached_component_is_lost_despite_aggregate_retention():
    body, faces = box_mesh([0.1] * 3, [0.9] * 3)
    part, tris = box_mesh([2.1] * 3, [2.1001] * 3)
    mesh = (np.vstack((body, part)), np.vstack((faces, tris + len(body))))
    score = score_envelope(_env(CANDIDATE), mesh)
    assert score["surface_retained"] == 1
    assert [c["retained"] for c in score["components"]] == [1, 0]
    assert not score["checks"]["E3_surface_retained"]


def test_lost_labelled_wire_on_connected_mesh():
    body, faces = box_mesh([0.1] * 3, [0.9] * 3)
    mesh = (
        np.vstack((body, [[3, 0.1, 0.1], [3, 0.100002, 0.1]])),
        np.vstack((faces, [0, len(body), len(body) + 1])),
    )
    score = score_envelope(_env(CANDIDATE), mesh, thin_features={"wire": [len(faces)]})
    assert score["surface_retained"] >= 0.999
    assert len(score["components"]) == 1 and score["components"][0]["pass"]
    assert not score["thin_features"]["wire"]["pass"]
    assert not score["checks"]["E3_surface_retained"]


def test_region_credit_requires_actual_membership():
    from dataclasses import replace

    from hangar.artifacts.envelope import Region

    env = _env(RULED_OUT)
    # A U-shaped region around the object, inside the bbox but off the surface.
    grid = env.cls.reshape(env.grid.shape)
    grid[0, :3, 0] = grid[2, :3, 0] = grid[:3, 0, 0] = CANDIDATE
    region = Region(1, 7, 7.0, (0.0, 0.0, 0.0), (3.0, 3.0, 1.0), (1.5, 1.0, 0.5), 3.0)
    env = replace(env, regions=(region,))
    missed = score_envelope(env, box_mesh([1.1, 1.1, 0.1], [1.9, 1.9, 0.9]))
    assert missed["regions_touching_object"] == 0
    hit = score_envelope(env, box_mesh([0.1, 0.1, 0.1], [0.9, 0.9, 0.9]))
    assert hit["regions_touching_object"] == 1
    assert hit["candidate_to_surface_cells"] == 7
    assert hit["candidate_precision"] == 1 / 7
    assert hit["open_fraction"] == 7 / 64
    assert hit["checks"]["E5_useful"]
    assert hit["metric_version"] == "envelope/2" and hit["threshold_version"] == "envelope/1"


def test_score_samples_match_judge(tmp_path):
    path = tmp_path / "score.npz"
    box = box_mesh([0.1, 0.1, -0.1], [3.0, 3.0, 3.0])
    score = score_envelope(_env(CANDIDATE), box, samples_path=path)
    with np.load(path) as data:
        assert (data["points"][:, 2] >= 0).all()
        assert len(data["points"]) == len(data["class"])
        assert (data["class"] == CANDIDATE).mean() == score["surface_retained"]
