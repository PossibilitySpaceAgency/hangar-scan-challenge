"""Kernel on the real hangar map. Skips when the private map (.local/site) is absent."""

from pathlib import Path

import numpy as np
import pytest

from hangar.kernel.camera import Camera, Pose
from hangar.kernel.coverage import BLOCKED, SEEN, observe
from hangar.kernel.raycast import MeshScene, load_stl
from tools.kernel_coverage import MAP_STL, PARTS, SENSOR, label_triangles

pytestmark = pytest.mark.skipif(not Path(MAP_STL).exists(), reason="private hangar map absent")


@pytest.fixture(scope="module")
def hangar() -> tuple[MeshScene, np.ndarray]:
    v, t = load_stl(MAP_STL)
    s = MeshScene()
    s.add_mesh(v, t, "hangar")
    return s, label_triangles(v, t)


def test_every_triangle_gets_a_named_part(hangar) -> None:
    _, labels = hangar
    assert (labels == PARTS.index("other")).sum() == 0
    for part in ("deck_6m", "guardrail_12m", "stairs", "runway_beams", "crane_bridge"):
        assert (labels == PARTS.index(part)).sum() > 0, part


def test_known_blockers(hangar) -> None:
    s, labels = hangar
    # A wall camera under the 6 m deck: straight up is the deck, out into the hall is clear.
    cam = (-20, -35.65, 2.5)
    up = observe(Camera("u", SENSOR, Pose.look_at(cam, (-20, -35.0, 9.0))), s, [[-20, -35.0, 9.0]])
    out = observe(Camera("o", SENSOR, Pose.look_at(cam, (-20, -20, 9.0))), s, [[-20, -20, 9.0]])
    assert up.status.tolist() == [BLOCKED] and out.status.tolist() == [SEEN]
    assert PARTS[labels[up.blocker_primitive[0]]] == "deck_6m"
    roof = Camera("r", SENSOR, Pose.look_at((-12, 6, 28), (-12, 6, 0)))
    ob = observe(roof, s, [[-12, 6, 10], [-12, 20, 10]])
    assert ob.status[0] == BLOCKED
    assert PARTS[labels[ob.blocker_primitive[0]]] in ("crane_bridge", "crane_hook_trolley")
