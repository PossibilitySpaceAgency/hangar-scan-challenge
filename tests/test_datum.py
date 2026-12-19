"""Common survey error belongs to Sim alone."""

import numpy as np
import pytest

from hangar.sim.platforms import datum_fixes


def test_common_station_datum():
    fixes = {"ts-a": [1.0, 2.0, 3.0], "ts-b": [4.0, 5.0, 6.0], "cameras": [1.0, 2.0, 3.0]}
    bias = [5, -4, 3]
    shifted = datum_fixes(fixes, bias)
    assert shifted.keys() == fixes.keys()
    assert shifted["ts-a"] == pytest.approx([1.005, 1.996, 3.003])
    assert shifted["ts-b"] == pytest.approx([4.005, 4.996, 6.003])
    assert shifted["cameras"] == fixes["cameras"]
    assert fixes["ts-a"] == [1.0, 2.0, 3.0]
    assert datum_fixes(fixes, [0, 0, 0]) == fixes
    assert datum_fixes({}, bias) == {}


@pytest.mark.parametrize("invalid", [[1, 2], [1, np.nan, 3], [1, 2, np.inf], 3.0])
def test_invalid_datum(invalid):
    with pytest.raises(ValueError, match="ts_offset_mm"):
        datum_fixes({}, invalid)
    with pytest.raises(ValueError, match="coordinates"):
        datum_fixes({"ts-a": invalid}, [0, 0, 0])
