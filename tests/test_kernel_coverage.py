"""Coverage aggregation, the search-volume sampler and the analytic consistency check.

The consistency check ports the frustum oracle of the disposable sizing probe
(.local/claude-sizing.py, Claude, 2026-12-17) so it runs on a clean checkout. The oracle is
written independently of hangar.kernel: its own camera basis, projection and GSD.
"""

import numpy as np

from hangar.kernel.camera import Camera, Intrinsics, Pose
from hangar.kernel.coverage import (
    ABOVE_ROOF,
    IN_VOLUME,
    POINT_BLOCKED,
    POINT_OUT_OF_VIEW,
    POINT_SEEN,
    STRUCTURE,
    GableHall,
    coverage,
    hall_mesh,
    sample_volume,
)
from hangar.kernel.raycast import MeshScene, box_mesh

PX, NX, NY, F = 2.74e-6, 5328, 4608, 6e-3
HALL = GableHall(40, 36, 24, 7)
LENS = Intrinsics(NX, NY, PX, F)


# --- independent oracle, ported from .local/claude-sizing.py -------------------------------
def oracle_cam(pos, target):
    pos, target = np.array(pos, float), np.array(target, float)
    fwd = target - pos
    fwd /= np.linalg.norm(fwd)
    up = np.array([0, 0, 1.0]) if abs(fwd[2]) < 0.99 else np.array([1.0, 0, 0])
    right = np.cross(fwd, up)
    right /= np.linalg.norm(right)
    down = np.cross(fwd, right)
    return pos, fwd, right, down


def oracle_see(c, pts):
    pos, fwd, right, down = c
    d = pts - pos
    z = d @ fwd
    u = F * (d @ right) / np.maximum(z, 1e-9)
    v = F * (d @ down) / np.maximum(z, 1e-9)
    ok = (z > 0.5) & (np.abs(u) < PX * NX / 2) & (np.abs(v) < PX * NY / 2)
    edge_px = np.minimum(PX * NX / 2 - np.abs(u), PX * NY / 2 - np.abs(v)) / PX
    near_m = z - 0.5
    return ok, np.linalg.norm(d, axis=1) * PX / F, np.minimum(np.abs(edge_px), 1e3 * np.abs(near_m))


def l8_l12():
    """The probe's L8 (catwalk corners at 12 m aimed at z 12, roof +-16/+-14 straight down)
    and L12 (corner pairs at 17.5 / 2.5 aimed at z 4 / 8, roof +-20/+-18)."""

    def corners(z, tz, inset=0.5):
        return [
            ((sx * (40 - inset), sy * (36 - inset), z), (0, 0, tz))
            for sx in (-1, 1)
            for sy in (-1, 1)
        ]

    def roof(x, y):
        z = 24 + 7 * (1 - abs(y) / 36) - 0.8
        return [((sx * x, sy * y, z), (sx * x, sy * y, 0)) for sx in (-1, 1) for sy in (-1, 1)]

    return {
        "L8": corners(12, 12) + roof(16, 14),
        "L12": corners(17.5, 4) + corners(2.5, 8) + roof(20, 18),
    }


def test_sampler_matches_probe_volume_counts() -> None:
    g = sample_volume(HALL, 1.0, roof_clearance_m=0.3)
    pts = g.points[g.in_volume]
    assert len(pts) == 156_640  # the probe's reported cell count at 1 m
    assert int((pts[:, 2] > 24).sum()) == 18_400  # its roof-cavity count
    assert sum(g.counts().values()) == len(g.points)  # every node has a status (S2)


def test_consistency_with_analytic_oracle() -> None:
    g = sample_volume(HALL, 2.0, roof_clearance_m=0.3)
    pts = g.points[g.in_volume]
    scene = MeshScene()
    scene.add_mesh(*hall_mesh(HALL), name="hall")  # real raycasts through an empty hall
    for name, layout in l8_l12().items():
        cams = [Camera(f"{name}-{i}", LENS, Pose.look_at(p, t)) for i, (p, t) in enumerate(layout)]
        cov = coverage(cams, scene, pts, near_m=0.5)
        oc = [oracle_cam(p, t) for p, t in layout]
        res = [oracle_see(c, pts) for c in oc]
        views = sum(r[0].astype(int) for r in res)
        margin = np.min([r[2] for r in res], axis=0)
        differ = cov.views != views
        # Disagreements only where some camera's projection is within 1 px of the image edge.
        assert (margin[differ] < 1.0).all(), name
        assert differ.mean() < 0.002, (name, differ.mean())
        assert (cov.status == 3).sum() == 0, name  # nothing blocks inside a convex empty hall
        gsd = np.min([np.where(r[0], r[1], np.inf) for r in res], axis=0)
        same = ~differ & (views > 0)
        np.testing.assert_allclose(cov.min_gsd_m[same], gsd[same], rtol=1e-9)


def test_point_classes_and_blockers() -> None:
    s = MeshScene()
    gid = s.add_mesh(*box_mesh((-1, -1, -1), (1, 1, 1)), name="box")
    cams = [
        Camera("a", LENS, Pose.look_at((-10, 0, 0), (0, 0, 0))),
        Camera("b", LENS, Pose.look_at((0, -10, 0), (0, 0, 0))),
    ]
    pts = np.array([[10, 0, 0], [3, 3, 0], [0, 10, 0], [-20, 0, 0], [0, 0, 0]])
    cov = coverage(cams, s, pts)
    # a blocked on axis, b sees it 45 deg off axis past the box corner.
    assert cov.views.tolist() == [1, 2, 1, 0, 0]
    assert cov.point_class.tolist() == [
        POINT_SEEN,
        POINT_SEEN,
        POINT_SEEN,
        POINT_OUT_OF_VIEW,
        POINT_BLOCKED,
    ]
    assert cov.blocker_geometry[0, 0] == gid and cov.blocker_geometry[1, 2] == gid
    assert cov.in_frame.tolist() == [2, 2, 2, 0, 2]
    # Directions (13, 3) and (3, 13): 90 - 2 * atan(3/13).
    np.testing.assert_allclose(cov.max_separation_deg[1], 90 - 2 * np.degrees(np.arctan(3 / 13)))
    assert cov.max_separation_deg[0] == 0
    assert np.isnan(cov.min_gsd_m[3]) and np.isnan(cov.min_gsd_m[4])


def test_sampler_structure_margin_and_occupancy() -> None:
    s = MeshScene()
    s.add_mesh(*box_mesh((-5, -5, 5.5), (5, 5, 6.5)), name="deck")  # 1 m slab
    g = sample_volume(HALL, 1.0, structure=s, structure_margin_m=0.25)
    at = {tuple(p): st for p, st in zip(g.points.tolist(), g.status.tolist(), strict=True)}
    assert at[(0.5, 0.5, 6.5)] == STRUCTURE  # on the top face
    assert at[(0.5, 0.5, 5.5)] == STRUCTURE  # on the bottom face
    assert at[(0.5, 0.5, 7.5)] == IN_VOLUME
    assert at[(0.5, 0.5, 30.5)] == IN_VOLUME  # roof at y = 0.5 is 30.90 m
    assert at[(0.5, 20.5, 30.5)] == ABOVE_ROOF  # roof at y = 20.5 is 27.01 m
    assert sum(g.counts().values()) == len(g.points)
    thick = MeshScene()
    thick.add_mesh(*box_mesh((-5, -5, 3), (5, 5, 9)), name="block")  # centre 3 m from faces
    g2 = sample_volume(HALL, 1.0, structure=thick, structure_margin_m=0.25)
    at2 = dict(zip(map(tuple, g2.points.tolist()), g2.status.tolist(), strict=True))
    assert at2[(0.5, 0.5, 6.5)] == STRUCTURE  # deep inside: caught by occupancy, not distance


def test_determinism() -> None:
    g = sample_volume(HALL, 3.0, roof_clearance_m=0.3)
    pts = g.points[g.in_volume]
    s = MeshScene()
    s.add_mesh(*box_mesh((-12.5, -36, 20), (-11.5, 36, 21.2)), name="bridge")
    s.add_mesh(*box_mesh((-40, -36, 11.85), (-38.5, 36, 12)), name="deck")
    cams = [Camera(f"c{i}", LENS, Pose.look_at(p, t)) for i, (p, t) in enumerate(l8_l12()["L12"])]
    a = coverage(cams, s, pts)
    b = coverage(cams, s, pts)
    for f in ("status", "blocker_geometry", "blocker_primitive", "views", "point_class"):
        assert np.array_equal(getattr(a, f), getattr(b, f)), f
    np.testing.assert_array_equal(a.max_separation_deg, b.max_separation_deg)
    assert (a.status == 3).any()  # the structure actually blocks something
