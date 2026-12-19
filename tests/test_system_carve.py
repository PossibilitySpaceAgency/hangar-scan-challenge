"""Envelope carve on the analytic hall: retention, thin parts, separate parts, E1, E2."""

import ast
import pathlib
from dataclasses import replace

import numpy as np
import pytest

from hangar.artifacts import (
    CANDIDATE,
    EXCLUDED,
    NO_DATA,
    RULED_OUT,
    UNRESOLVED,
    Envelope,
    GridSpec,
    Installation,
    InstalledCamera,
)
from hangar.kernel.camera import Intrinsics, Pose
from hangar.kernel.coverage import hall_mesh
from hangar.kernel.raycast import box_mesh
from hangar.sim.cameras import Faults, capture
from hangar.site import HALL, HangarMap
from hangar.system.envelope import CarveParams, carve
from hangar.system.envelope.carve import components

INTR = Intrinsics(1600, 1200, 6e-6, 6e-3)  # ~77 deg HFOV, small for speed
PARAMS = CarveParams(pitch_m=1.0, structure_margin_m=0.05, exclude_inside=False)


def _hall() -> HangarMap:
    v, t = hall_mesh(HALL)
    n = len(t)
    return HangarMap(v, t, np.zeros(n, np.int64), np.zeros(n, bool), 0.0, "analytic hall")


def _installation() -> Installation:
    cams = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            cams.append(
                InstalledCamera(
                    f"low{sx:+d}{sy:+d}",
                    "assumed:test",
                    INTR,
                    Pose.look_at([sx * 39.0, sy * 35.0, 2.5], [0, 0, 8]),
                )  # fmt: skip
            )
            cams.append(
                InstalledCamera(
                    f"roof{sx:+d}{sy:+d}",
                    "assumed:test",
                    INTR,
                    Pose.look_at([sx * 16.0, sy * 14.0, 28.0], [sx * 16.0, sy * 14.0, 0]),
                )  # fmt: skip
            )
    return Installation("analytic8", tuple(cams))


def _merge(*meshes):
    vs, ts, off = [], [], 0
    for v, t in meshes:
        vs.append(v)
        ts.append(t + off)
        off += len(v)
    return np.concatenate(vs), np.concatenate(ts)


def _cell_class(env: Envelope, p) -> int:
    g = env.grid
    idx = np.rint((np.asarray(p) - np.asarray(g.origin_m)) / g.pitch_m).astype(int)
    return int(env.cls[np.ravel_multi_index(tuple(idx), g.shape)])


@pytest.fixture(scope="module")
def scene():
    return _hall(), _installation()


def _run(scene, obj, faults=None):
    hangar, inst = scene
    meas = capture(inst, hangar, obj, downsample=4, faults=faults)
    return meas, carve(hangar, inst, meas, PARAMS)


def test_empty_hall_has_no_candidates(scene):
    _, env = _run(scene, None)
    assert (env.cls == CANDIDATE).sum() == 0
    assert env.recovery_reason is not None and "no candidate" in env.recovery_reason
    assert (env.cls == RULED_OUT).sum() > 0.9 * (env.cls != EXCLUDED).sum()  # weak test layout


def test_box_cells_retained_and_far_space_ruled_out(scene):
    box = box_mesh([-3.0, -2.0, 0.0], [3.0, 2.0, 3.0])
    _, env = _run(scene, box)
    for p in [(-2.5, -1.5, 0.5), (0.5, 0.5, 1.5), (2.5, 1.5, 2.5)]:
        assert _cell_class(env, p) == CANDIDATE, p
    assert _cell_class(env, (20.5, 20.5, 5.5)) == RULED_OUT
    assert len(env.regions) >= 1
    assert env.regions[0].volume_m3 < 6 * 4 * 3 * 8  # a loose 8-view hull, not the hall


def test_thin_pole_and_separate_parts_survive(scene):
    pole = box_mesh([10.0, 0.0, 0.0], [10.25, 0.25, 8.0])  # 0.25 m, a quarter of a cell
    a = box_mesh([-15.0, -10.0, 0.0], [-13.0, -8.0, 2.0])
    b = box_mesh([15.0, 10.0, 0.0], [17.0, 12.0, 2.0])
    _, env = _run(scene, _merge(pole, a, b))
    for z in (0.5, 3.5, 7.5):
        assert _cell_class(env, (10.5, 0.5, z)) != RULED_OUT, z
    assert len(env.regions) >= 3
    centroids = np.array([r.centroid_m for r in env.regions])
    assert (np.linalg.norm(centroids[:, :2] - [-14, -9], axis=1) < 3).any()
    assert (np.linalg.norm(centroids[:, :2] - [16, 11], axis=1) < 3).any()


def test_lost_camera_is_no_evidence(scene):
    box = box_mesh([-3.0, -2.0, 0.0], [3.0, 2.0, 3.0])
    meas, env = _run(scene, box, Faults(lost=("roof+1+1",)))
    assert (meas.masks["roof+1+1"] == NO_DATA).all()
    assert _cell_class(env, (0.5, 0.5, 1.5)) == CANDIDATE


def test_e1_replay_is_identical(scene, tmp_path):
    hangar, inst = scene
    meas, env = _run(scene, box_mesh([-3.0, -2.0, 0.0], [3.0, 2.0, 3.0]))
    meas.save(tmp_path / "m")
    inst.save(tmp_path / "i.json")
    from hangar.artifacts import Measurements

    again = carve(
        hangar, Installation.load(tmp_path / "i.json"), Measurements.load(tmp_path / "m"), PARAMS
    )
    env.save(tmp_path / "a")
    again.save(tmp_path / "b")
    assert (tmp_path / "a/envelope.npz").read_bytes() == (tmp_path / "b/envelope.npz").read_bytes()
    assert (tmp_path / "a/envelope.json").read_text() == (tmp_path / "b/envelope.json").read_text()


def test_components_26_connected():
    occ = np.zeros((5, 5, 5), bool)
    occ[0, 0, 0] = occ[1, 1, 1] = True  # corner-touching: one component
    occ[4, 4, 4] = True
    lab = components(occ)
    assert lab[0, 0, 0] == lab[1, 1, 1] != lab[4, 4, 4]
    assert (lab[~occ] == -1).all()


def test_system_imports_no_truth():
    root = pathlib.Path(__file__).resolve().parents[1] / "src/hangar/system"
    for f in root.rglob("*.py"):
        for node in ast.walk(ast.parse(f.read_text())):
            names = []
            if isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            elif isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            for n in names:
                assert not n.startswith(("hangar.sim", "hangar.judge", "hangar.evaluation")), (f, n)


def test_gridspec_matches_volume(scene):
    _, env = _run(scene, None)
    assert isinstance(env.grid, GridSpec)
    assert env.cls.size == np.prod(env.grid.shape)


def test_moved_crane_is_masked_not_carved_as_object():
    hv, ht = hall_mesh(HALL)
    cv, ct = box_mesh([-12.5, -35.0, 20.0], [-11.5, 35.0, 21.0])  # a bridge across the hall
    v, t = _merge((hv, ht), (cv, ct))
    crane = np.zeros(len(t), bool)
    crane[len(ht) :] = True
    hangar = HangarMap(v, t, np.zeros(len(t), np.int64), crane, -12.0, "hall + crane")
    inst = _installation()
    box = box_mesh([-3.0, -2.0, 0.0], [3.0, 2.0, 3.0])
    meas = capture(inst, hangar, box, downsample=4, faults=Faults(crane_capture_x_m=6.0))
    env = carve(hangar, inst, meas, PARAMS)
    assert env.method["crane_masked"]
    assert _cell_class(env, (0.5, 0.5, 1.5)) == CANDIDATE
    for r in env.regions:  # no candidate region up at the crane's old or new position
        assert r.bbox_min_m[2] < 15.0, r


def test_capture_drift_changes_empty_reference_only_between_frames(scene):
    from hangar.artifacts import CHANGE

    hangar, inst = scene
    camera = "low+1+1"
    yaw = {camera: (1.0, 0.0)}
    both = capture(inst, hangar, None, downsample=4, faults=Faults(drift_deg=yaw))
    fault = Faults(capture_drift_deg=yaw)
    between = capture(inst, hangar, None, downsample=4, faults=fault)
    assert not (both.masks[camera] == CHANGE).any()
    assert (between.masks[camera] == CHANGE).any()
    assert between.meta == both.meta
    for key in between.masks.keys() - {camera}:
        np.testing.assert_array_equal(between.masks[key], both.masks[key])
    assert fault.to_dict()["capture_drift_deg"][camera] == [1.0, 0.0]


def test_missing_telemetry_preserves_capture_without_claiming_crane_mask(scene):
    hangar, inst = scene
    normal = capture(inst, hangar, None, downsample=4)
    missing = capture(inst, hangar, None, downsample=4, faults=Faults(missing_crane_telemetry=True))
    assert "crane_x_m" not in missing.meta
    for key in normal.masks:
        np.testing.assert_array_equal(normal.masks[key], missing.masks[key])
    env = carve(hangar, inst, missing, PARAMS)
    assert not env.method["crane_telemetry_available"]
    assert not env.method["crane_masked"]


def test_two_contradictions_protect_single_view_cells(scene):
    from dataclasses import replace

    hangar, inst = scene
    measurements, one = _run(scene, None)
    # Seen-empty clearing (E-7) is separate evidence; switch it off to isolate this rule.
    two = carve(
        hangar, inst, measurements, replace(PARAMS, min_contradictions=2, seen_empty_views=0)
    )
    np.testing.assert_array_equal(one.contradiction, two.contradiction)
    single = one.contradiction == 1
    assert single.any()
    assert (one.cls[single] == RULED_OUT).all()
    assert (two.cls[single] != RULED_OUT).all()
    assert (two.cls[two.contradiction >= 2] == RULED_OUT).all()


def test_box_explains_floor_ghost_but_not_detached_part():
    from hangar.system.envelope.carve.carve import explain_away

    grid = GridSpec((0.0, 0.0, 0.0), 1.0, (10, 10, 10))
    cls = np.full(grid.shape, RULED_OUT, np.int8)
    cls[2:5, 2:5, 3:6] = CANDIDATE
    cls[3, 3, 0] = CANDIDATE
    eyes = [np.array([3.0, y, 9.0]) for y in (2.0, 3.0, 4.0)]
    supporters = [(eye, cls.ravel() == CANDIDATE) for eye in eyes]
    down = explain_away(grid, cls.ravel(), supporters, 3, 1.0)
    assert down.tolist() == [np.ravel_multi_index((3, 3, 0), grid.shape)]
    kept = cls == CANDIDATE
    kept.ravel()[down] = False
    assert len(np.unique(components(kept)[kept])) == 1
    cls[9, 9, 0] = CANDIDATE
    supporters = [(eye, cls.ravel() == CANDIDATE) for eye in eyes]
    np.testing.assert_array_equal(explain_away(grid, cls.ravel(), supporters, 3, 1.0), down)


def test_capture_drift_is_estimated_and_quarantined(scene):
    from dataclasses import replace

    camera = "roof+1+1"
    fault = Faults(capture_drift_deg={camera: (1.0, 0.0)})
    box = box_mesh([-3.0, -2.0, 0.0], [3.0, 2.0, 3.0])
    measurements, env = _run(scene, box, fault)
    fit = env.method["calibration"][camera]
    assert abs(fit["motion_deg"] - 1) < 0.05
    assert fit["status"] == "quarantined"
    # No vote from the moved camera, even when its raw mask is full of changes.
    without = replace(
        measurements, masks={k: v for k, v in measurements.masks.items() if k != camera}
    )
    replay = carve(scene[0], scene[1], without, PARAMS)
    np.testing.assert_array_equal(env.cls, replay.cls)
    np.testing.assert_array_equal(env.contradiction, replay.contradiction)
    np.testing.assert_array_equal(env.support, replay.support)


def test_persistent_drift_registers_instead_of_reusing_mount(scene):
    camera = "roof+1+1"
    _, env = _run(scene, None, Faults(drift_deg={camera: (1.0, 0.0)}))
    fit = env.method["calibration"][camera]
    assert fit["status"] == "registered"
    nominal = next(c for c in scene[1].kernel_cameras() if c.name == camera)
    delta = nominal.pose.rotation.T @ np.array(fit["background"]["rotation"])
    assert abs(np.degrees(np.arccos((np.trace(delta) - 1) / 2)) - 1) < 0.1


def test_single_contradiction_with_independent_support_is_unresolved(scene):
    from hangar.artifacts import UNRESOLVED

    hangar, inst = scene
    obj = box_mesh([-3.0, -2.0, 0.0], [3.0, 2.0, 3.0])
    measurements = capture(inst, hangar, obj, downsample=4)
    measurements.masks["roof+1+1"].fill(0)
    env = carve(hangar, inst, measurements, PARAMS)
    conflicts = (env.support >= PARAMS.min_support) & (env.contradiction == 1)
    assert env.method["single_view_conflicts"] == conflicts.sum() > 0
    assert (env.cls[conflicts] == UNRESOLVED).all()


def test_seen_empty_rules_out_only_unchanged_multiview_cells(scene):
    """E-7: an unresolved cell that two cameras view with no change in its window is empty."""
    hangar, inst = scene
    box = box_mesh([-3.0, -2.0, 0.0], [3.0, 2.0, 3.0])
    meas = capture(inst, hangar, box, downsample=4)
    off = carve(hangar, inst, meas, replace(PARAMS, seen_empty_views=0))
    on = carve(hangar, inst, meas, PARAMS)
    changed = np.flatnonzero(off.cls != on.cls)
    assert on.method["seen_empty_cells"] == len(changed) > 0
    assert (off.cls[changed] == UNRESOLVED).all() and (on.cls[changed] == RULED_OUT).all()
    assert (on.views[changed] >= 2).all() and (on.support[changed] == 0).all()
    for p in [(-2.5, -1.5, 0.5), (0.5, 0.5, 1.5), (2.5, 1.5, 2.5)]:
        assert _cell_class(on, p) == CANDIDATE, p


def test_independent_envelope_layers_round_trip(tmp_path):
    from hangar.system.acquire.fixed_tls import open_cells
    from hangar.system.ground.plan import collision_mask, search_mask

    grid = GridSpec((0.25, 0.25, 0.25), 0.5, (3, 1, 1))
    raw = np.zeros(3, np.uint8)
    estimate = np.array([CANDIDATE, RULED_OUT, UNRESOLVED], np.int8)
    survey = np.array([RULED_OUT, CANDIDATE, RULED_OUT], np.int8)
    clearance = np.array([RULED_OUT, RULED_OUT, CANDIDATE], np.int8)
    env = Envelope(
        grid,
        estimate,
        raw,
        raw,
        raw,
        (),
        "test",
        survey_cls=survey,
        survey_regions=(),
        clearance_cls=clearance,
    )
    env.save(tmp_path)
    loaded = Envelope.load(tmp_path)
    assert np.array_equal(loaded.cls, estimate)
    assert search_mask(loaded).ravel().tolist() == [False, True, False]
    assert open_cells(loaded, 2)[1].tolist() == [False, True, False]
    assert collision_mask(loaded).ravel().tolist() == [False, False, True]


def test_floor_review_requires_two_clean_views_through_cube():
    from hangar.kernel.camera import Camera
    from hangar.system.envelope.carve.carve import _floor_review
    from hangar.system.envelope.carve.floor import FloorView

    grid = GridSpec((0.0, 0.0, 0.25), 0.5, (1, 1, 1))
    cells = np.array([CANDIDATE], np.int8)
    cam = Camera("test", Intrinsics(64, 64, 1e-5, 0.0005), Pose.look_at([0, 0, 5], [0, 0, 0]))
    mask = np.zeros((64, 64), np.uint8)
    depth = np.full(mask.shape, 5.0, np.float32)
    depth[22, :] = 1.0  # Closer floor outside the projected cube cannot block this view.
    view = FloorView(cam, mask, depth, 1)
    other = replace(
        view, camera=replace(cam, name="other", pose=Pose.look_at([1, 0, 5], [0, 0, 0.25]))
    )
    assert not _floor_review(grid, cells, grid.centres(), [view]).size
    assert _floor_review(grid, cells, grid.centres(), [view, other]).tolist() == [0]
    for value in (1, NO_DATA):
        dirty = mask.copy()
        dirty[32, 36] = value  # Outside a crossing ray, within its three-pixel margin.
        assert not _floor_review(
            grid, cells, grid.centres(), [other, replace(view, mask=dirty)]
        ).size
    depth[32, 32] = 1.0
    assert not _floor_review(grid, cells, grid.centres(), [view, other]).size
