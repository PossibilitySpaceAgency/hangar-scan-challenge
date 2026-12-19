"""Path planning fixes (path-eval thread): fleet choice per volume, ground time-box fill,
drone work height and tour order, and the Evaluation-side path evaluator."""

from dataclasses import replace

import numpy as np
import pytest
import trimesh

from hangar.artifacts.envelope import CANDIDATE, RULED_OUT, Envelope, GridSpec
from hangar.judge.paths import Limits, evaluate
from hangar.site import load_map, map_available
from hangar.system.acquire.deconflict import Fleet, deconflict
from hangar.system.acquire.fleet import FleetRule, choose
from hangar.system.experiments.aerial import Airframe, Box, local_transit
from hangar.system.experiments.aerial.plan import _greedy_order, two_opt
from hangar.system.ground import PLATFORMS, VZ600I_3MM, PlanParams, plan

needs_map = pytest.mark.skipif(not map_available(), reason="hangar map not present")


def _envelope(lo: tuple[float, ...], hi: tuple[float, ...]) -> Envelope:
    g = GridSpec((-39.75, -35.75, 0.25), 0.5, (160, 144, 62))
    c = g.centres()
    cls = np.full(len(c), RULED_OUT, np.int8)
    inside = np.all((c > np.array(lo) - 0.25) & (c < np.array(hi) + 0.25), axis=1)
    cls[inside] = CANDIDATE
    z = np.zeros(len(c), np.uint8)
    return Envelope(g, cls, z, z, z, (), "test")


def _fleet(lo: tuple[float, ...], hi: tuple[float, ...]) -> dict:
    params = PlanParams(access="ground", budget_s=1800.0)
    return choose(load_map(), _envelope(lo, hi), (PLATFORMS["G1"], VZ600I_3MM, params), 2)


@needs_map
def test_small_object_leaves_the_drones_home() -> None:
    f = _fleet((-0.5, -0.5, 0.0), (0.5, 0.5, 1.0))
    assert f["drones"] == 0 and f["ground"] and f["ground_access"] == "all"


@needs_map
def test_drone_floor_flies_one_over_spots_solo_plan() -> None:
    params = PlanParams(access="ground", budget_s=1800.0)
    env = _envelope((-0.5, -0.5, 0.0), (0.5, 0.5, 1.0))
    rule = FleetRule.from_cfg({"auto": True, "min_drones": 1})
    f = choose(load_map(), env, (PLATFORMS["G1"], VZ600I_3MM, params), 2, rule)
    assert f["drones"] == 1 and f["ground_solo"] and f["ground_access"] == "all"
    assert f["rule"]["min_drones"] == 1


@needs_map
def test_object_with_tops_above_the_scanner_keeps_both() -> None:
    f = _fleet((-2.0, -2.0, 0.0), (2.0, 2.0, 3.0))
    assert f["drones"] == 2 and f["ground"] and f["ground_access"] == "ground"


@needs_map
def test_fill_spends_the_box_on_closer_views() -> None:
    hmap, env, plat = load_map(), _envelope((-1.0, -1.0, 0.0), (1.0, 1.0, 1.5)), PLATFORMS["G1"]
    base = PlanParams(access="all", budget_s=1800.0)
    a = plan(hmap, env, plat, VZ600I_3MM, base)
    b = plan(hmap, env, plat, VZ600I_3MM, replace(base, fill=True))
    assert b.est_s <= 1800.0 and len(b.stations) >= len(a.stations)

    def dist(sp: object) -> float:
        return float(np.median([np.hypot(*s.xyz[:2]) for s in sp.stations]))  # type: ignore[attr-defined]

    assert dist(b) <= dist(a)


@needs_map
def test_work_height_sits_over_the_object_not_at_return_height() -> None:
    air = Airframe(radius_m=0.4, transit_z_m=18.5)
    z = local_transit(Box(np.array([-1.0, -1.0, 0.0]), np.array([1.0, 1.0, 1.5])),
                      load_map().scene(), air)  # fmt: skip
    assert 1.5 + 2.0 <= z <= 1.5 + 2.0 + air.radius_m + 1e-9


def test_two_opt_never_lengthens_and_keeps_the_start() -> None:
    p = np.random.default_rng(3).random((120, 3)) * [10.0, 10.0, 2.0]
    order = _greedy_order(p)

    def length(o: list[int]) -> float:
        return float(np.linalg.norm(np.diff(p[o], axis=0), axis=1).sum())

    nn = list(order)
    better = two_opt(p, nn)
    assert better[0] == nn[0] and sorted(better) == list(range(len(p)))
    assert length(better) <= length(nn) + 1e-9


def test_path_evaluator_flags_a_climbing_oversampling_drone() -> None:
    mesh = trimesh.creation.box(extents=(0.5, 0.5, 1.0))
    mesh.apply_translation([0.0, 0.0, 0.5])
    samples, caps, t = [], [], 0.0
    for k in range(150):  # up to 18.5 m and back down between every capture
        x = 0.8 * np.cos(k / 10)
        for z in (1.8, 18.5):
            samples.append({"t": t, "p": [x, 0.8, z], "phase": "scan"})
            t += 10.0
        caps.append({"p": [x, 0.8, 1.8]})
    motion = {"vehicles": [{"id": "drone-1", "kind": "drone", "samples": samples,
                            "captures": caps}]}  # fmt: skip
    r = evaluate(motion, mesh, None)
    v = r["vehicles"][0]
    assert v["climb_share"] > 0.9 and v["spikes"] >= 100
    assert any("oversampled" in f for f in r["flags"])
    assert any("climb-heavy" in f for f in r["flags"])


def test_path_evaluator_reports_each_platforms_marginal_gain() -> None:
    mesh = trimesh.creation.box(extents=(1.0, 1.0, 1.0))
    pts = np.asarray(trimesh.sample.sample_surface(mesh, 1_000_000, seed=1)[0])
    platform = (pts[:, 2] > 0.49).astype(np.int64)  # the drone saw only the top
    motion = {"vehicles": []}
    r = evaluate(motion, mesh, (pts, platform), Limits(samples=5000))
    g, d = r["coverage"]["platforms"]["ground"], r["coverage"]["platforms"]["drone"]
    assert r["coverage"]["union_3mm"] > 95
    assert d["gain_3mm_pp"] > 10 and g["gain_3mm_pp"] > 70


def test_blocked_exit_holds_at_return_height_not_beside_the_other_drone() -> None:
    """Drone 0 works low beside drone 2's last stop, drone 1 hovers on drone 2's way home:
    holding low can't clear (drone 0 keeps coming back), so drone 2 climbs, holds up high
    until drone 1 has gone, then flies home. No planned conflict is left."""
    air = Airframe(radius_m=0.4, speed_mps=1.0, accel_mps2=1.0, capture_s=1.5, transit_z_m=4.0)
    homes = [np.array([-30.0, 0, 0]), np.array([33.0, 0, 0]), np.array([30.0, 0, 0])]
    f = Fleet(air, homes, 18.5)
    a, b, h = [4.0, 0, 2], [1.2, 0, 2], [15.0, 0, 18.5]
    osc = [{"path": [a if i % 2 else b], "action": "scan", "look": [1, 0, 0]} for i in range(600)]
    hover = [{"path": [h], "action": "scan", "look": [1, 0, 0]} for _ in range(100)]
    starts = [(0.0, np.array(a)), (0.0, np.array(h)), (0.0, np.array([0.0, 0, 2.0]))]
    exits: list = [None, None, None]
    out, rep = deconflict([osc, hover, []], starts, exits, f)
    assert rep["unresolved"] == [0, 0, 0] and rep["min_gap_m"] >= 2.0
    assert out[2] and out[2][0]["path"][0][2] == 18.5 and rep["exit_wait_s"][2] > 0
