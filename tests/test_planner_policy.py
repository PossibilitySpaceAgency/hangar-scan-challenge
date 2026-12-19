"""Synthetic two-strip scheduling checks. No simulator truth is needed."""

import numpy as np

from hangar.system.acquire.coordinated import SystemStage, closest
from hangar.system.acquire.deconflict import Track
from hangar.system.experiments.aerial import Airframe


def test_between_samples_and_parked_endpoints():
    a = Track([0.0, 0.2], [np.array([x, 0.0, 0.0]) for x in (-1.0, 1.0)])
    b = Track([0.0, 0.2], [np.array([0.0, y, 0.0]) for y in (-1.0, 1.0)])
    assert closest(a, b) == 0
    stationary = Track([3.0], [np.array([1.0, 0.0, 0.0])])
    assert closest(a, stationary) == 0


def test_stagger_preserves_stops_and_avoids_climb():
    stage = object.__new__(SystemStage)
    stage.n = 2
    stage.rth_z = 10.0
    stage.homes = [np.array([x, -10.0, 0.0]) for x in (-6.0, 6.0)]
    air = Airframe(transit_z_m=10.0)
    survey = [dict(drone=k, c_est=[x, 0.0, 2.0]) for k, x in enumerate((-5.0, 5.0))]

    def run():
        fleet = [
            [dict(path=[[x, 0.0, 2.0]], look=[0, 0, -1], action="scan") for x in xs]
            for xs in ((4.0, -1.0), (-3.0, 1.0))
        ]
        return stage._separate(fleet, survey, [0.0, 0.0], [None, None], air)  # pyright: ignore[reportPrivateUsage]

    stage.cfg = {}
    _, base = run()
    assert base["climbs"] == [0, 1]
    stage.cfg = {"stagger_strips": True, "reserve": 0.2, "endurance_s": 2280}
    legs, alt = run()
    assert alt["climbs"] == alt["dropped"] == alt["unresolved"] == [0, 0]
    assert alt["min_gap_m"] >= alt["sep_m"]
    assert max(alt["end_s"]) < max(base["end_s"])
    assert sum(alt["end_s"]) < sum(base["end_s"])
    assert [[leg["path"][0][0] for leg in strip] for strip in legs] == [[4.0, -1.0], [-3.0, 1.0]]
    assert legs[0][0]["not_before_s"] == legs[0][0]["wait_s"] == alt["stagger_s"] > 0


def test_joint_adapter_preserves_drone_progress(tmp_path, monkeypatch):
    from importlib import import_module

    from hangar.pipeline.stages import STAGES

    runner = import_module("hangar.pipeline.run")
    events = []
    monkeypatch.setattr(runner, "progress", events.append)
    monkeypatch.setattr(runner, "_system", lambda *args: None)
    runner._acquire(None, tmp_path, runner.RunConfig(), {}, STAGES["ground-drone"])
    assert events == ["drone round 0 plan"]


def test_priority_swap_preserves_pad_strip_and_clock_identity():
    from hangar.system.acquire.coordinated import priority_swap
    from hangar.system.acquire.deconflict import Fleet

    air = Airframe(transit_z_m=10.0)
    homes = [np.array([x, -10.0, 0.0]) for x in (-6.0, 6.0)]
    fleet = Fleet(air, homes, 10.0)
    legs = [[dict(path=[[x, 0.0, 2.0]], look=[0, 0, -1], action="scan")] for x in (-4.0, 4.0)]
    starts = [(i * 5.0, np.array([x, 0.0, 2.0])) for i, x in enumerate((-5.0, 5.0))]
    base = dict(climbs=[0, 1], end_s=[100.0, 100.0], unresolved=[0, 0])
    result = priority_swap(legs, starts, [None, None], fleet, base)
    assert result is not None
    scheduled, report, exits = result
    assert [strip[0]["path"][0][0] for strip in scheduled] == [-4.0, 4.0]
    assert [strip[0]["not_before_s"] for strip in scheduled] == [0.0, 5.0]
    assert np.isclose(np.diff(report["end_s"])[0], 5.0)
    assert exits == [None, None]
    assert priority_swap(legs, starts, exits, fleet, dict(base, end_s=[20.0, 20.0])) is None


def test_first_views_only_if_face_sampling_is_needed(monkeypatch):
    from hangar.artifacts.envelope import CANDIDATE, RULED_OUT, Envelope, GridSpec
    from hangar.system.acquire.coordinated import GroundStage
    from hangar.system.acquire.ground import SystemStage as GroundBase
    from hangar.system.ground import PLATFORMS, VZ600I_3MM, PlanParams

    grid = GridSpec((0.0, 0.0, 0.0), 0.5, (3, 3, 3))
    cls = np.full(27, RULED_OUT, np.int8)
    cls[13] = CANDIDATE
    z = np.zeros(27, np.uint8)
    stage = object.__new__(GroundStage)
    stage.env = Envelope(grid, cls, z, z, z, (), "test")
    monkeypatch.setattr(GroundBase, "_fleet", lambda self, plat, scanner, params, drones: params)

    def fill(n):
        p = PlanParams(fill=True, target_samples=n)
        selected = stage._fleet(PLATFORMS["G1"], VZ600I_3MM, p, 2)  # pyright: ignore[reportPrivateUsage]
        assert selected is not None
        return selected.fill

    stage.cfg = {}
    assert fill(5)
    stage.cfg = {"first_views_if_sampled": True}
    assert not fill(5)
    assert fill(6)


def test_extra_margin_only_for_sparse_upright_supports():
    from hangar.system.acquire.coordinated import sparse_margin

    mask = np.zeros((12, 12, 40), bool)
    assert sparse_margin(mask, 0.5, 0.5, 0.1) == 0.5
    mask[5, 5, :] = True
    mask[0, 0, 0] = mask[-1, -1, 0] = True
    assert sparse_margin(mask, 0.5, 0.5, 0.1) == 2.0
    assert sparse_margin(mask, 0.5, 3.0, 0.1) == 3.0
    assert sparse_margin(mask, 0.5, 0.5, 0.25) == 3.0
    assert sparse_margin(mask, 0.5, 3.2, 0.25) == 3.2
    assert sparse_margin(mask.T, 0.5, 0.5, 0.1) == 0.5
    assert sparse_margin(~mask, 0.5, 0.5, 0.1) == 0.5


def test_disk_excludes_floor_cells_without_changing_targets():
    from hangar.artifacts.envelope import RULED_OUT, Envelope, GridSpec
    from hangar.system.ground import PLATFORMS, PlanParams
    from hangar.system.ground.plan import floor_free

    grid = GridSpec((0.0, 0.0, 0.0), 0.5, (3, 3, 3))
    z = np.zeros(27, np.uint8)
    env = Envelope(grid, np.full(27, RULED_OUT, np.int8), z, z, z, (), "test")
    mask = np.zeros((3, 3, 3), bool)
    plat = PLATFORMS["G1"]
    params = PlanParams(exclusion_disk=(2.0, -4.0, 5.0))
    edge = 7 + plat.body_radius_m + params.clearance_m
    xy = np.array([[2.0, -4.0], [edge + 0.35, -4.0], [edge + 0.4, -4.0], [41.0, 0.0]])
    assert floor_free(env, mask, plat, PlanParams(), xy).tolist() == [True, True, True, False]
    assert floor_free(env, mask, plat, params, xy).tolist() == [False, False, True, False]
    assert not mask.any()


def test_clear_pad_approach_preserves_stops_and_uses_cheapest_reversal():
    from hangar.system.ground.plan import pad_approach

    nodes = np.array([[0.0, 0.0], [-1.0, 4.0], [-3.0, 8.0], [-8.0, 0.0]])
    dist = np.linalg.norm(nodes[:, None] - nodes[None], axis=2)
    pads = ((-3.0, 0.0),)
    route = [1, 2, 3]
    assert pad_approach(route, nodes, dist, (), 1.5) == route
    assert pad_approach(route, nodes, dist, pads, 1.5) == [3, 2, 1]
    assert pad_approach([3, 1, 2], nodes, dist, pads, 1.5) == [3, 1, 2]
    assert pad_approach([3], nodes, dist, pads, 1.5) == [3]


def test_support_views_preserve_deadline_and_pad_centres(monkeypatch):
    from types import SimpleNamespace

    from hangar.system.acquire import coordinated
    from hangar.system.acquire.ground import SystemStage as GroundBase
    from hangar.system.ground import PLATFORMS, VZ600I_3MM, PlanParams

    stage = object.__new__(coordinated.GroundStage)
    stage.env = SimpleNamespace(grid=SimpleNamespace(origin_m=(0, 0, 0), pitch_m=0.5))  # type: ignore[assignment]
    stage.drone = {"home_m": [36, -32, 0]}
    stage.cfg = dict(
        support_radius_fraction=0.45, support_extra_stations=12, reserve_pads=True, compact=True
    )
    mask = np.zeros((12, 12, 40), bool)
    mask[5, 5, :] = True
    mask[0, 0, 0] = mask[-1, -1, 0] = True
    monkeypatch.setattr(coordinated, "search_mask", lambda _: mask)
    monkeypatch.setattr(GroundBase, "_fleet", lambda self, plat, scanner, params, drones: params)
    params = PlanParams(max_stations=20, budget_s=1797.0)
    trial = stage._fleet(PLATFORMS["G1"], VZ600I_3MM, params, 2)  # pyright: ignore[reportPrivateUsage]
    assert trial is not None
    assert trial.fill and not trial.compact
    assert trial.exclusion_disk == (2.5, 2.5, 9.0)
    assert trial.landing_pads == ((33, -32), (30, -32))
    assert trial.max_stations == 32 and trial.budget_s == params.budget_s
    mask[:] = True
    tower = stage._fleet(PLATFORMS["G1"], VZ600I_3MM, params, 2)  # pyright: ignore[reportPrivateUsage]
    assert tower is not None and tower.fill and not tower.compact
    assert tower.exclusion_disk is None
    mask[:, :, 6:] = False
    ordinary = stage._fleet(PLATFORMS["G1"], VZ600I_3MM, params, 2)  # pyright: ignore[reportPrivateUsage]
    assert ordinary is not None and ordinary.compact
    assert ordinary.max_stations == 20 and ordinary.exclusion_disk is None


def test_shorter_walk_preserves_stations_and_counts_return():
    from hangar.system.ground.plan import shorten_loop

    pts = np.array([[0, 0], [2, 0], [0, 2], [2, 2]])
    d = np.linalg.norm(pts[:, None] - pts[None], axis=2)
    loop = [0, *shorten_loop([1, 2, 3], d), 0]
    assert sorted(loop) == [0, 0, 1, 2, 3]
    assert sum(d[a, b] for a, b in zip(loop, loop[1:], strict=False)) == 8


def test_pack_estimate_respects_zero_one_two_and_forced_counts():
    from hangar.system.acquire.coordinated import size_fleet
    from hangar.system.experiments.aerial import Box

    box = Box(np.zeros(3), np.array([6, 7, 2]))
    drone = dict(
        airframe={}, home_m=[36, -32, 0], target_spacing_m=0.5, endurance_s=2280, reserve=0.2
    )
    for count, area, forced, expected in [
        (0, 0, None, 0),
        (2, 3, None, 1),
        (2, 100, None, 2),
        (2, 3, 2, 2),
    ]:
        record = dict(
            reasons=[],
            drones=count,
            ground=True,
            shares=dict(drone_need_m2=area),
            rule=dict(force_drones=forced, force_ground=None),
        )
        size_fleet(record, drone, box)
        assert record["drones"] == expected


def test_low_crossing_requires_clearance_and_keeps_two_drone_hold_lane(monkeypatch):
    from types import SimpleNamespace

    from hangar.artifacts.envelope import RULED_OUT, UNRESOLVED, GridSpec
    from hangar.system.experiments.aerial import Box

    stage = object.__new__(SystemStage)
    grid = GridSpec((-10.0, -10.0, 0.0), 0.5, (41, 41, 41))
    cells = np.full(grid.shape, RULED_OUT)
    monkeypatch.setattr(stage, "env", SimpleNamespace(grid=grid, clearance=cells), raising=False)
    monkeypatch.setattr(
        stage, "scene", SimpleNamespace(distance=lambda p: np.full(len(p), 10.0)), raising=False
    )
    stage.cfg = dict(low_transit=True, rth_z_m=18.5, airframe={})
    stage.role = "overhead"
    box = Box(np.zeros(3), np.ones(3))
    monkeypatch.setattr("hangar.system.acquire.coordinated.local_transit", lambda *_: 4.0)
    for n, expected in [(1, 4.0), (2, 7.0)]:
        stage.n = n
        stage.homes = [np.array([8.0, -8.0, 0.0])] * n
        air = stage._air(box)  # pyright: ignore[reportPrivateUsage]
        assert air.transit_z_m == 4.0 and stage.rth_z == expected
    cells[30, 10, 8] = UNRESOLVED
    assert stage._air(box).transit_z_m == 18.5  # pyright: ignore[reportPrivateUsage]
    assert stage.rth_z == 18.5


def test_detail_and_empty_strip_return_wait_for_last_survey():
    stage = object.__new__(SystemStage)
    stage.n = 2
    stage.rth_z = 7.65
    stage.cfg = {}
    stage.homes = [np.array([x, -10.0, 0.0]) for x in (-6.0, 6.0)]
    survey = [dict(drone=k, c_est=[x, 0.0, 4.25]) for k, x in enumerate((-6.0, 6.0))]
    legs = [[dict(path=[[-6.0, 0.0, 3.0]], look=[0, 0, -1], action="scan")], []]
    held, report = stage._separate(  # pyright: ignore[reportPrivateUsage]
        legs, survey, [98.297, 109.512], [None, None], Airframe(transit_z_m=4.65)
    )
    assert held[0][0]["not_before_s"] == 109.52
    assert report["exit_not_before_s"][1] == 109.52
    assert min(report["end_s"]) > 109.52
