"""Original geometric test pieces, in metres. Rebuild with .venv/bin/python .local/objects/workpieces.py."""

import math

import manifold3d as md
import numpy as np
import trimesh

from import_models import ROOT, save

M = md.Manifold
CS = md.CrossSection


def box(size, position):
    return M.cube(size, center=True).translate(position)


def rounded(x, y, z, radius):
    base = CS.square((x - 2 * radius, y - 2 * radius), center=True)
    return base.offset(radius, quality=96).extrude(z).translate((0, 0, -z / 2))


def drill(r, h, xyz):
    return M.cylinder(h, r, quality=64, center=True).translate(xyz)


def unite(pieces):
    return M.batch_boolean(pieces, md.OpType.Add)


def tray():
    # Welded battery case, double fork pockets below the pan, drain holes in all six bays.
    walls = rounded(1.44, 0.91, 0.54, 0.04) + rounded(1.52, 0.99, 0.014, 0.08).translate(
        (0, 0, 0.263)
    )
    pieces = [walls - rounded(1.416, 0.886, 0.56, 0.028).translate((0, 0, 0.022))]
    pieces.append(box((1.43, 0.012, 0.42), (0, 0, -0.054)))
    cuts = []
    for sign in (-1, 1):
        pieces.append(box((0.012, 0.90, 0.42), (sign * 0.24, 0, -0.054)))
        pos = (sign * 0.36, 0, -0.332)
        pieces.append(box((0.25, 0.89, 0.13), pos))
        cuts.append(rounded(0.226, 0.107, 1.0, 0.012).rotate((90, 0, 0)).translate(pos))
        cuts.append(
            rounded(0.22, 0.055, 0.15, 0.026).rotate((90, 0, 90)).translate((sign * 0.72, 0, 0.2))
        )
        for x in np.linspace(-0.65, 0.65, 12):
            cuts.append(drill(0.009, 0.06, (x, sign * 0.474, 0.26)))
        for y in np.linspace(-0.38, 0.38, 8):
            cuts.append(drill(0.009, 0.06, (sign * 0.74, y, 0.26)))
        for x in (-0.61, 0, 0.61):
            cuts.append(drill(0.018, 0.06, (x, sign * 0.34, -0.27)))
    return unite(pieces) - unite(cuts)


def truck_cap():
    # Canted sides, radiused front and side openings, rear door cutout and roof stiffeners.
    def shell(width, height, length):
        profile = [
            (-width, 0),
            (width, 0),
            (width, 0.18),
            (width - 0.15, height),
            (-width + 0.15, height),
            (-width, 0.18),
        ]
        section = CS([profile]).offset(-0.06).offset(0.06, quality=128)
        return section.extrude(length).translate((0, 0, -length / 2)).rotate((90, 0, 0))

    skin = shell(0.96, 0.86, 2.45) - shell(0.948, 0.845, 2.426).translate((0, 0, 0.002))
    skin -= box((1.8, 2.39, 0.16), (0, 0, 0))
    pieces = [skin]
    cuts = [
        rounded(1.26, 0.48, 0.22, 0.085).rotate((90, 0, 0)).translate((0, 1.2, 0.46)),
        rounded(1.49, 0.82, 0.27, 0.085).rotate((90, 0, 0)).translate((0, -1.2, 0.34)),
    ]
    for sign in (-1, 1):
        pieces.append(box((0.10, 2.42, 0.022), (sign * 0.92, 0, 0.011)))
        for y in np.linspace(-1.1, 1.1, 9):
            cuts.append(drill(0.012, 0.08, (sign * 0.907, y, 0.012)))
        for x in (0.2, 0.53):
            pieces.append(rounded(0.075, 2.16, 0.03, 0.036).translate((sign * x, 0, 0.872)))
        cuts.append(
            rounded(0.90, 0.44, 2.18, 0.07).rotate((90, 0, 90)).translate((0, sign * 0.53, 0.48))
        )
    return unite(pieces) - unite(cuts)


def inlet():
    # The engine inlet rests flat on its aft flange. Rolled lip, throat, outer skin and bolt circle.
    angles = np.linspace(0, math.pi, 49)
    lip = [(1.48 + 0.18 * math.cos(a), 1.29 + 0.22 * math.sin(a)) for a in angles]
    profile = [
        (1.46, 0),
        (1.81, 0),
        (1.81, 0.054),
        (1.68, 0.054),
        (1.68, 0.24),
        (1.72, 0.24),
        (1.72, 0.274),
        (1.68, 0.274),
        (1.68, 0.97),
        *lip,
        (1.30, 1.23),
        (1.315, 1.08),
        (1.35, 0.83),
        (1.44, 0.22),
        (1.46, 0.15),
    ]
    ring = M.revolve(CS([profile]), 384)
    bolts = [
        drill(0.0175, 0.094, (1.752 * math.cos(a), 1.752 * math.sin(a), 0.027))
        for a in np.arange(72) * math.pi / 36
    ]
    return ring - unite(bolts)


def hull_block():
    # Open ship double-bottom block. Longitudinal girders and transverse webs share a bottom plate.
    pieces = [box((12.8, 6.4, 0.032), (0, 0, 0.016))]
    cuts = []
    for y in (-2.4, -0.8, 0.8, 2.4):
        pieces.extend(
            [box((12.8, 0.024, 2.12), (0, y, 1.08)), box((12.8, 0.18, 0.028), (0, y, 2.15))]
        )
        for x in (-4.8, -2.4, 0, 2.4, 4.8):
            cuts.append(rounded(1.16, 0.76, 0.20, 0.34).rotate((90, 0, 0)).translate((x, y, 1.15)))
    for x in (-6, -3.6, -1.2, 1.2, 3.6, 6):
        pieces.extend(
            [box((0.024, 6.4, 2.12), (x, 0, 1.08)), box((0.18, 6.4, 0.028), (x, 0, 2.15))]
        )
        for y in (-1.6, 0, 1.6):
            cuts.append(rounded(0.72, 1.17, 0.20, 0.32).rotate((90, 0, 90)).translate((x, y, 1.11)))
        for y in np.arange(-2.8, 3.0, 0.8):
            cuts.append(drill(0.11, 0.16, (0, 0, 0)).rotate((0, 90, 0)).translate((x, y, 0.22)))
    return unite(pieces) - unite(cuts)


if __name__ == "__main__":
    for name, build in [
        ("battery-tray", tray),
        ("truck-cap", truck_cap),
        ("nacelle-inlet", inlet),
        ("hull-block", hull_block),
    ]:
        solid = build()
        data = solid.to_mesh()
        mesh = trimesh.Trimesh(data.vert_properties[:, :3], data.tri_verts)
        if not mesh.is_volume or len(solid.decompose()) != 1:
            raise ValueError(f"{name} is not a single closed solid")
        save(name, mesh)
        if not trimesh.load_mesh(ROOT / name / "model.stl").is_volume:
            raise ValueError(f"{name} lost solid topology on STL export")
