"""Illustrative large shop fabrications, metres, Z up. Source and assumptions beside each STL."""

import math
import sys
from collections.abc import Callable

import manifold3d as md
import numpy as np
import trimesh
from workpieces import CS, ROOT, M, box, drill, rounded, save, unite


def vessel() -> M:
    """Horizontal vessel with dished heads, four nozzles, two saddles and stiffener rings."""
    a = np.linspace(0, math.pi / 2, 65)
    cap = [(6 * math.cos(t), 21 + 3 * math.sin(t)) for t in a[:-1]]
    profile = [(0, -24), *((r, -x) for r, x in reversed(cap)), *cap, (0, 24)]
    body = M.revolve(CS([profile]), 384).rotate((0, 90, 0)).translate((0, 0, 7.8))
    pieces = [body]
    for x in (-17, -8, 0, 8, 17):
        pieces.append(drill(6.12, 0.18, (0, 0, 0)).rotate((0, 90, 0)).translate((x, 0, 7.8)))
    holes = []
    for x in (-12, 12):
        pieces.append(box((2.2, 11.8, 0.25), (x, 0, 0.125)))
        cradle = box((1.6, 10, 3.95), (x, 0, 2.05))
        pieces.append(cradle)
        for y in (-3.2, 0, 3.2):
            holes.append(drill(0.49, 2, (0, 0, 0)).rotate((0, 90, 0)).translate((x, y, 1.08)))
    for x in (-18, -6, 6, 18):
        pieces.extend([drill(0.64, 1.5, (x, 0, 14.25)), drill(0.92, 0.14, (x, 0, 15))])
        holes.append(drill(0.54, 1.74, (x, 0, 14.45)))
        for t in np.arange(24) * math.pi / 12:
            holes.append(drill(0.042, 0.36, (x + 0.8 * math.cos(t), 0.8 * math.sin(t), 15)))
    return unite(pieces) - unite(holes)


def bridge() -> M:
    """Eight 7 m bays, rolled chords, diagonal braces, cross frames and gusset plates."""
    parts = [box((56, 13.6, 0.18), (0, 0, 1.41))]
    holes = []
    slope = math.degrees(math.atan2(9, 7))
    for y in (-6.8, 6.8):
        for z in (1.2, 10.2):
            parts.append(box((56.6, 0.36, 0.88), (0, y, z)))
            for dz in (-0.43, 0.43):
                parts.append(box((56.6, 0.74, 0.08), (0, y, z + dz)))
        for x in (-26.8, 26.8):
            parts.extend([box((1.6, 1.6, 0.28), (x, y, 0.14)), drill(0.53, 0.64, (x, y, 0.5))])
        for i, x in enumerate(range(-28, 28, 7)):
            parts.append(
                box((11.45, 0.4, 0.48), (0, 0, 0))
                .rotate((0, slope * (-1) ** i, 0))
                .translate((x + 3.5, y, 5.7))
            )
        for x in range(-28, 29, 7):
            parts.append(box((0.46, 0.42, 9), (x, y, 5.7)))
            for z in (1.28, 10.12):
                parts.append(box((1.62, 0.54, 1.18), (x, y, z)))
                for dx in (-0.60, 0.60):
                    for dz in (-0.27, 0, 0.27):
                        holes.append(
                            M.cylinder(1, 0.054, quality=24, center=True)
                            .rotate((90, 0, 0))
                            .translate((x + dx, y, z + dz))
                        )
    return unite([*parts, cross_frames()]) - unite(holes)


def cross_frames() -> M:
    parts = []
    for x in range(-28, 29, 7):
        parts.extend([box((0.4, 13.6, 0.53), (x, 0, 1.13)), box((0.31, 13.6, 0.4), (x, 0, 10.2))])
    for x in (-5, -2.5, 0, 2.5, 5):
        parts.append(box((56, 0.18, 0.52), (0, x, 1.1)))
    for x in np.arange(-24.5, 28, 7):
        for angle in (-62.76, 62.76):
            parts.append(
                box((15.30, 0.18, 0.2), (0, 0, 0)).rotate((0, 0, angle)).translate((x, 0, 10.2))
            )
    return unite(parts)


def hull_shell() -> M:
    """Loft a transom, flared bow and hard chines, then fit a deckhouse and keel blocks."""
    # Cross sections around the keel, right chine, sheer, deck, and left side.
    rings = []
    for x in np.linspace(-25, 25, 161):
        taper = max((x - 1) / 24, 0)
        rise = max((x - 12) / 13, 0) ** 2
        width = 6 * (1 - 0.14 * max(-x / 25, 0) ** 3 - 0.985 * taper**2.4)
        side = [
            (0.15 * width, 1.1 + 4.1 * rise),
            (0.74 * width, 2.25 + 3.35 * rise),
            (0.94 * width, 3.58 + 2.58 * rise),
            (width, 6.38 + 1.42 * rise),
        ]
        rings.append([(x, y, z) for y, z in side] + [(x, -y, z) for y, z in reversed(side)])
    faces = []
    for i in range(len(rings) - 1):
        for j in range(8):
            k, m = i * 8 + j, i * 8 + (j + 1) % 8
            faces.extend([(k, m, k + 8), (m, m + 8, k + 8)])
    end = (len(rings) - 1) * 8
    for j in range(1, 7):
        faces.extend([(0, j + 1, j), (end, end + j, end + j + 1)])
    surface = M(md.Mesh(np.asarray(rings, np.float32).reshape(-1, 3), np.asarray(faces, np.uint32)))
    if surface.is_empty() or surface.volume() < 0:
        raise ValueError("Check hull section winding")
    return surface


def hull() -> M:
    pieces = [hull_shell()]
    holes = []
    for x in range(-22, 12, 4):
        pieces.append(box((1.15, 2.4, 1.11), (x, 0, 0.555)))
    for x, length, width, z in [(-1, 17, 8.2, 7.84), (2, 9.4, 7.4, 10.88)]:
        pieces.extend(
            [
                rounded(length, width, 3.12, 0.42).translate((x, 0, z)),
                rounded(length + 1.0, width + 1.05, 0.14, 0.68).translate((x, 0, z + 1.57)),
            ]
        )
        for sign in (-1, 1):
            for loc in np.arange(x - length / 2 + 1.45, x + length / 2 - 0.8, 1.68):
                holes.append(
                    rounded(1.12, 0.88, 0.44, 0.13)
                    .rotate((90, 0, 0))
                    .translate((loc, sign * width / 2, z + 0.25))
                )
    for x in (-19, -13, 10):
        pieces.append(rounded(3.7, 4.8, 0.45, 0.3).translate((x, 0, 6.55)))
    for x in (-5.9, -4.5):
        pieces.append(drill(0.57, 3.4, (x, 0, 10.99)))
        holes.append(drill(0.46, 3.4, (x, 0, 11.4)))
    for x in np.linspace(-22, 8, 12):
        for y in (-5.96, 5.96):
            holes.append(drill(0.21, 2.7, (0, 0, 0)).rotate((90, 0, 0)).translate((x, y, 5.19)))
    return unite(pieces) - unite(holes)


if __name__ == "__main__":
    models: dict[str, Callable[[], M]] = {
        "process-vessel": vessel,
        "truss-bridge": bridge,
        "patrol-vessel": hull,
    }
    for name in sys.argv[1:] or models:
        solid = models[name]()
        data = solid.to_mesh()
        mesh = trimesh.Trimesh(data.vert_properties[:, :3], data.tri_verts)
        if not mesh.is_volume or len(solid.decompose()) != 1:
            raise ValueError(
                f"{name} is not a single closed solid: {len(solid.decompose())}, {mesh.is_volume}"
            )
        save(name, mesh)
        if not trimesh.load_mesh(ROOT / name / "model.stl").is_volume:
            raise ValueError(f"{name} lost solid topology on STL export")
