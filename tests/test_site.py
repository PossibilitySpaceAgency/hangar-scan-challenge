"""Site map: crane detection, crane translation and part labels."""

import numpy as np
import pytest

from hangar.kernel.coverage import hall_mesh
from hangar.kernel.raycast import box_mesh
from hangar.site import HALL, PART_ID, from_mesh, load_map, map_available


def _hall_with_crane(x: float):
    hv, ht = hall_mesh(HALL)
    bv, bt = box_mesh([x - 1.4, -35.3, 19.5], [x + 1.4, 35.3, 23.39])
    return np.concatenate([hv, bv]), np.concatenate([ht, bt + len(hv)])


def test_detects_and_moves_synthetic_crane():
    v, t = _hall_with_crane(-12.0)
    m = from_mesh(v, t, "synthetic")
    assert m.crane_x_m == pytest.approx(-12.0)
    assert m.crane.sum() == 12  # the box only; hall surfaces stay put
    moved = m.with_crane_at(20.0)
    xs = moved.vertices[moved.triangles[moved.crane]][:, :, 0]
    assert xs.min() == pytest.approx(18.6) and xs.max() == pytest.approx(21.4)
    fixed = moved.vertices[moved.triangles[~moved.crane]]
    assert np.allclose(fixed, v[t[~m.crane]])
    assert set(moved.labels[moved.crane]) <= {
        PART_ID["crane_bridge"],
        PART_ID["crane_hook_trolley"],
    }
    with pytest.raises(ValueError):
        m.with_crane_at(39.5)


@pytest.mark.skipif(not map_available(), reason="hangar map not present")
def test_real_map_crane_and_labels():
    m = load_map()
    assert m.crane_x_m == pytest.approx(-12.0, abs=0.01)
    counts = m.part_triangle_counts()
    assert counts["other"] == 0
    assert counts["crane_bridge"] > 0 and counts["crane_hook_trolley"] > 0
    m2 = load_map(crane_x_m=30.0)
    xs = m2.vertices[m2.triangles[m2.crane]][:, :, 0]
    assert xs.min() > 28.5 and xs.max() < 31.5
    # the rails stay where they are
    rails = m2.labels == PART_ID["runway_beams"]
    assert np.allclose(m2.vertices[m2.triangles[rails]], m.vertices[m.triangles[rails]])
