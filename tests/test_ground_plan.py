"""Ground planner v2: scanner time models, the time box and the return-home leg."""

import math

import numpy as np
import pytest

from hangar.artifacts.envelope import CANDIDATE, RULED_OUT, Envelope, GridSpec
from hangar.site import load_map, map_available
from hangar.system.ground import PLATFORMS, VZ600I_3MM, X9_DOME_3MM, PlanParams, plan
from hangar.system.ground.plan import HOME_XY

BOX = (np.array([-1.0, -1.0, 0.0]), np.array([1.0, 1.0, 1.5]))


def _envelope() -> Envelope:
    g = GridSpec((-39.75, -35.75, 0.25), 0.5, (160, 144, 62))
    c = g.centres()
    cls = np.full(len(c), RULED_OUT, np.int8)
    inside = np.all((c > BOX[0] - 0.25) & (c < BOX[1] + 0.25), axis=1)
    cls[inside] = CANDIDATE
    z = np.zeros(len(c), np.uint8)
    return Envelope(g, cls, z, z, z, (), "test")


def test_line_scanner_time_scales_with_width_only() -> None:
    narrow = VZ600I_3MM.window_s((0.0, 60.0, -10.0, 10.0))
    tall = VZ600I_3MM.window_s((0.0, 60.0, -40.0, 65.0))
    assert math.isclose(narrow, tall)
    assert math.isclose(narrow, 20.0 + VZ600I_3MM.window_overhead_s)
    assert math.isclose(
        VZ600I_3MM.window_s((-180.0, 180.0, 0.0, 1.0)), 120.0 + VZ600I_3MM.window_overhead_s
    )


def test_dome_only_scanner_costs_a_full_dome() -> None:
    assert math.isclose(X9_DOME_3MM.window_s((0.0, 5.0, 0.0, 5.0)), 368.0)


def test_home_is_the_se_corner() -> None:
    assert HOME_XY[0] > 0 > HOME_XY[1]  # +x east, +y north (UI axes)


@pytest.mark.skipif(not map_available(), reason="hangar map not present")
def test_time_box_holds_with_return_home() -> None:
    hmap, env, plat = load_map(), _envelope(), PLATFORMS["G1"]
    free = plan(hmap, env, plat, X9_DOME_3MM, PlanParams(access="ground"))
    box = 20 * 60.0
    boxed = plan(hmap, env, plat, X9_DOME_3MM, PlanParams(access="ground", budget_s=box))
    assert boxed.return_m > 0 and boxed.return_path
    assert 0 < len(boxed.stations) <= len(free.stations)
    assert boxed.est_s <= box
    assert free.est_s > boxed.est_s


@pytest.mark.skipif(not map_available(), reason="hangar map not present")
def test_elevation_limit_hides_faces_overhead() -> None:
    hmap, env, plat = load_map(), _envelope(), PLATFORMS["G1"]
    sp = plan(hmap, env, plat, VZ600I_3MM, PlanParams(access="ground"))
    for st in sp.stations:
        assert st.window_deg[2] >= VZ600I_3MM.el_min_deg - 3.5
        assert st.window_deg[3] <= VZ600I_3MM.el_max_deg + 3.5
