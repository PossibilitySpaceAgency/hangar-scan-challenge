"""Drone-scan experiment: Sim keeps truth to itself; System registers captures from evidence."""

import math

import numpy as np

from hangar.kernel.coverage import hall_mesh
from hangar.kernel.raycast import MeshScene, box_mesh
from hangar.sim.experiments.drone import DroneSim, Leg
from hangar.site import HALL
from hangar.system.experiments.aerial import (
    Airframe,
    Box,
    Keepout,
    PointIndex,
    RegParams,
    capture_legs,
    coarse_map,
    fuse,
    register,
    surface_targets,
    survey_legs,
    to_world,
    write_ply,
)

LO, HI = np.array([-1.0, -1.0, 0.0]), np.array([1.0, 1.0, 1.5])


def _world():
    hv, ht = hall_mesh(HALL)
    ov, ot = box_mesh(LO, HI)
    hangar = MeshScene()
    hangar.add_mesh(hv, ht, "hangar")
    return hv, ht, ov, ot, hangar


def _legs(d):
    return [Leg(x["path"], x["action"], x["look"]) for x in d]


def _mission():
    hv, ht, ov, ot, hangar = _world()
    sim = DroneSim(hv, ht, ov, ot, seed=3, dock_m=(-6.0, -6.0, 0.0))
    box, air = Box(LO - 0.25, HI + 0.25), Airframe()
    survey = sim.run(_legs(survey_legs(box, hangar, air)))
    pts, org = coarse_map(survey.observations, hangar, box)
    surface = surface_targets(pts, org, 0.3)
    plan, _ = capture_legs(surface, Keepout(PointIndex(pts), hangar, air))
    return sim.run(_legs(plan)), hangar, box


def test_observations_carry_no_truth_and_flight_is_clean():
    detail, _, _ = _mission()
    assert len(detail.observations) >= 20
    for o in detail.observations:
        assert set(o) == {"kind", "sensor", "points_local", "R_est", "c_est", "fixes", "t_s"}
    assert detail.private["collisions"] == []
    assert len(detail.private["truth"]) == len(detail.observations)


def test_tracker_and_overlap_beat_onboard_odometry():
    detail, hangar, box = _mission()
    obs = [o for o in detail.observations if len(o["points_local"]) >= 500]
    truth = [t for o, t in zip(detail.observations, detail.private["truth"], strict=True)
             if len(o["points_local"]) >= 500]  # fmt: skip
    err = {}
    for name, p in {"onboard": RegParams(fixes=None, icp=False),
                    "ts+icp": RegParams(fixes="ts", icp=True)}.items():  # fmt: skip
        rot, cen, _ = register(obs, p)
        f = np.array([0.0, 0.0, 0.653])
        e = [np.linalg.norm((r @ f + c) - (np.array(t["R"]) @ f + np.array(t["c"])))
             for r, c, t in zip(rot, cen, truth, strict=True)]  # fmt: skip
        err[name] = float(np.sqrt(np.mean(np.square(e))))
    assert err["ts+icp"] < 0.004
    assert err["ts+icp"] < err["onboard"] / 2


def _rot_err_deg(rot, truth):
    out = []
    for r, t in zip(rot, truth, strict=True):
        d = r @ np.array(t["R"]).T
        out.append(math.degrees(math.acos(max(-1.0, min(1.0, (np.trace(d) - 1) / 2)))))
    return float(np.sqrt(np.mean(np.square(out))))


def test_navcam_attitude_fix_improves_registration():
    """AC-3: the nav camera's resection reports attitude and register uses it."""
    detail, _, _ = _mission()
    keep = [i for i, o in enumerate(detail.observations) if len(o["points_local"]) >= 500]
    obs = [detail.observations[i] for i in keep]
    truth = [detail.private["truth"][i] for i in keep]
    assert all("navcam_R" in o["fixes"] for o in obs if "navcam" in o["fixes"])
    base = RegParams(fixes="navcam", icp=True)
    no_att, _, _ = register(obs, RegParams(fixes="navcam", icp=True, attitude=False))
    rot, _, rep = register(obs, base)
    assert rep["attitude_fixed"] == sum("navcam_R" in o["fixes"] for o in obs) > 0
    assert _rot_err_deg(rot, truth) < _rot_err_deg(no_att, truth)


def test_fuse_drops_floor_and_writes_ply(tmp_path):
    _, _, _, _, hangar = _world()
    pts = np.array([[0.0, 0.0, 0.001], [0.0, 0.0, 0.5], [9.0, 9.0, 0.5]])
    p, s = fuse(iter([pts[:2], pts[2:]]), hangar, Box(LO, HI))
    assert p.tolist() == [[0.0, 0.0, 0.5]]
    write_ply(tmp_path / "x.ply", p, s)
    raw = (tmp_path / "x.ply").read_bytes()
    assert raw.startswith(b"ply\n") and raw.endswith(np.float32(0.5).tobytes() + b"\x01")
    assert to_world([{"points_local": pts}], [np.eye(3)], [np.zeros(3)]).shape == (3, 3)


def test_overhead_role_scans_only_from_above_the_object():
    """Ground + drone split: the drone takes up-facing targets and never hovers below them."""
    hv, ht, ov, ot, hangar = _world()
    sim = DroneSim(hv, ht, ov, ot, seed=3, dock_m=(-6.0, -6.0, 0.0))
    box = Box(LO - 0.25, HI + 0.25)
    survey = sim.run(_legs(survey_legs(box, hangar, Airframe())))
    pts, org = coarse_map(survey.observations, hangar, box)
    surface = surface_targets(pts, org, 0.3)
    keep = Keepout(PointIndex(pts), hangar, Airframe(role="overhead"))
    plan, _ = capture_legs(surface, keep)
    every, _ = capture_legs(surface, Keepout(PointIndex(pts), hangar, Airframe()))
    assert 0 < len(plan) < len(every)
    # Every capture looks down onto its target, so the drone is above what it scans.
    assert all(leg["look"][2] < 0 for leg in plan)
    assert sum(leg["path"][-1][2] > HI[2] for leg in plan) > 0.5 * len(plan)


def test_reusable_drone_config_resolves_for_fleet_sims():
    from hangar.sim.experiments.drone import load_config

    cfg = load_config("m400-motioncam-l")
    hv, ht, ov, ot, _ = _world()
    options, planner = cfg["sim"], cfg["planner"]
    assert isinstance(options, dict) and isinstance(planner, dict)
    sim = DroneSim(hv, ht, ov, ot, seed=1, **options)
    assert sim.drone.radius_m == planner["radius_m"] == 0.85
    assert sim.scanner.range_opt_m == planner["standoff_m"]


def test_body_fixed_scanner_aims_by_yaw_only():
    """Spirit with no gimbal: every look keeps the mount's fixed elevation; only heading varies."""
    hv, ht, ov, ot, hangar = _world()
    sim = DroneSim(hv, ht, ov, ot, seed=3, dock_m=(-6.0, -6.0, 0.0))
    box = Box(LO - 0.25, HI + 0.25)
    survey = sim.run(_legs(survey_legs(box, hangar, Airframe())))
    pts, org = coarse_map(survey.observations, hangar, box)
    surface = surface_targets(pts, org, 0.3)
    air = Airframe(role="overhead", radius_m=0.4, boom_m=0.3, mount_down_deg=60.0)
    plan, _ = capture_legs(surface, Keepout(PointIndex(pts), hangar, air))
    assert plan
    assert all(abs(leg["look"][2] + math.sin(math.radians(60))) < 1e-9 for leg in plan)


def test_transit_rises_over_tall_regions_and_stays_in_the_hall():
    from hangar.site import load_map
    from hangar.system.experiments.aerial.plan import in_hall, transit_height

    hangar = load_map().scene()
    air = Airframe()
    tall = Box(np.array([-40.25, -2.75, -0.25]), np.array([-34.25, 2.75, 28.75]))
    z = transit_height(tall, hangar, air)
    assert 18.5 < z < 31.0
    assert transit_height(Box(np.zeros(3), np.ones(3)), hangar, air) == 18.5
    assert in_hall(hangar, np.array([0.0, 0.0, 10.0]))
    assert not in_hall(hangar, np.array([-43.0, 0.0, 10.0]))


def test_avoidance_holds_short_of_an_unplanned_obstacle():
    """D30: a leg planned straight through the object brakes and holds short of it, with no
    contact, skips its capture and reports the obstacle as a sensed point."""
    from hangar.sim.experiments.drone import SPIRIT

    hv, ht, ov, ot, _ = _world()
    sim = DroneSim(hv, ht, ov, ot, seed=3, drone=SPIRIT, dock_m=(-6.0, -6.0, 0.0))
    mid = (LO + HI) / 2
    start = np.array([LO[0] - 3.0, mid[1], mid[2]])
    through = np.array([HI[0] + 3.0, mid[1], mid[2]])
    m = sim.run([Leg(np.array([start]), None, np.array([1.0, 0.0, 0.0])),
                 Leg(np.array([through]), "scan", np.array([1.0, 0.0, 0.0]))])  # fmt: skip
    assert m.private["collisions"] == []
    assert len(m.private["avoided"]) == 1
    assert m.observations == []
    assert sim.pos[0] < LO[0] - SPIRIT.radius_m


def test_stance_column_must_clear_the_hangar_map():
    """A catwalk deck over a stance blocks the straight climb out (edge case: rover by a wall)."""
    from hangar.system.experiments.aerial.plan import _sky  # pyright: ignore[reportPrivateUsage]

    deck_v, deck_t = box_mesh(np.array([4.0, -2.0, 11.8]), np.array([6.0, 2.0, 12.0]))
    hangar = MeshScene()
    hangar.add_mesh(deck_v, deck_t, "deck")
    pts = np.array([[0.0, 0.0, 0.0]])
    keep = Keepout(PointIndex(pts), hangar, Airframe(role="overhead", transit_z_m=18.0))
    assert _sky(np.array([5.0, 0.0, 3.0]), keep) is False
    assert _sky(np.array([-5.0, 0.0, 3.0]), keep) is True


def test_motion_track_times_short_climb_and_long_crossing_separately():
    from hangar.sim.experiments.drone import SPIRIT
    from hangar.sim.platforms.drone import _Drone  # pyright: ignore[reportPrivateUsage]

    hv, ht, ov, ot, _ = _world()
    sim = DroneSim(hv, ht, ov, ot, seed=3, drone=SPIRIT, dock_m=(-6.0, -6.0, 0.0))
    vehicle = _Drone(0, sim)
    vehicle.leg(dict(path=[[-6.0, -6.0, 2.0], [3.0, -6.0, 2.0]], look=[1.0, 0.0, 0.0], action=None))
    assert vehicle.track[1]["t"] == 2.0
    assert vehicle.track[2]["t"] == 12.0


def test_capture_index_tracks_pose_updates_without_rebuilding():
    from hangar.system.experiments.aerial.register import Capture

    rng = np.random.default_rng(8)
    points = rng.normal(size=(100, 3))
    cap = Capture(points, np.zeros_like(points), np.eye(3), np.zeros(3), None, 0)
    queries = rng.normal(size=(25, 3))
    index = None
    for angle in (0.2, -0.45):
        c, s = math.cos(angle), math.sin(angle)
        rot = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
        cen = rng.normal(size=3)
        world = points @ rot.T + cen
        expected = np.sum((queries[:, None, :] - world) ** 2, axis=2)
        ids, d2 = cap.nearest(queries, rot, cen)
        np.testing.assert_array_equal(ids, expected.argmin(axis=1))
        np.testing.assert_allclose(d2, expected.min(axis=1))
        if index is None:
            index = cap._index
        assert cap._index is index
