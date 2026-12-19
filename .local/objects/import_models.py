"""Prepare downloaded workpieces from raw files. See INDEX.md for sources and conversions.

Run .venv/bin/python .local/objects/import_models.py from the repository root.
Downloads are data only. Use --fetch to populate ignored raw folders from pinned sources.
"""

import argparse
import hashlib
import math
import subprocess
from pathlib import Path

import numpy as np
import trimesh

import prepare

ROOT = Path(__file__).resolve().parent
ABB = "https://raw.githubusercontent.com/ros-industrial/abb/45f4769d826cf3ac62a65495f2db67b78b0c81df/abb_irb6700_support/meshes"
NASA = "https://raw.githubusercontent.com/nasa/NASA-3D-Resources/11ebb4ee043715aefbba6aeec8a61746fad67fa7/3D%20Models"
PH = "https://dl.polyhaven.org/file/ph-assets/Models/gltf"
COMP = "old_military_compressor"
# ROS-Industrial irb6700_200_260_macro.xacro, zero joint angles. xyz offsets from parent.
LINKS = {
    "base_link": (0, 0, 0),
    "link_1": (0, 0, 0.78),
    "link_2": (0.32, 0, 0),
    "link_3": (0, 0, 1.125),
    "link_4": (0, 0, 0.2),
    "link_5": (1.1425, 0, 0),
    "link_6": (0.2, 0, 0),
}


def robot(folder):
    parts = []
    offset = np.zeros(3)
    for link, xyz in LINKS.items():
        offset += xyz
        parts.append(trimesh.load_mesh(folder / f"{link}.stl").apply_translation(offset))
    pivot = np.array(LINKS["link_1"]) + [-0.349, -0.194, -0.142]
    parts.append(trimesh.load_mesh(folder / "cylinder.stl").apply_translation(pivot))
    piston = trimesh.load_mesh(folder / "piston.stl")
    piston.apply_transform(trimesh.transformations.euler_matrix(0.20897, 0, -math.pi / 2))
    parts.append(piston.apply_translation(pivot))
    return trimesh.util.concatenate(parts)


def compressor(folder):
    m = prepare.load_scene(folder / f"{COMP}.gltf", True)
    # Seat both wheels and the front foot. The glTF has a 3.4 mm gap under the foot.
    prepare.place(m)
    v = m.vertices
    foot = v[v[:, 1] > 0]
    wheel = v[v[:, 1] < 0]
    a, b = foot[foot[:, 2].argmin()], wheel[wheel[:, 2].argmin()]
    angle = math.atan2(b[2] - a[2], a[1] - b[1])
    return m.apply_transform(trimesh.transformations.rotation_matrix(angle, [1, 0, 0]))


def aircraft(folder):
    m = prepare.load_scene(folder / "hawk.glb", True)
    return m.apply_scale(35.4 / m.extents[0])


def save(name, mesh):
    path = ROOT / name
    path.mkdir(exist_ok=True)
    if name != "b787":
        mesh, _ = prepare.clean(mesh)
    mesh = prepare.place(mesh)
    mesh.export(path / "model.stl")
    check = trimesh.load_mesh(path / "model.stl")
    print(name, len(check.faces), check.extents.round(4), round(check.area, 3))
    prepare.preview(check, path / "preview.png")


def sources():
    yield "global-hawk", "hawk.glb", f"{NASA}/Global%20Hawk/Global%20Hawk.glb"
    yield "air-compressor", f"{COMP}.gltf", f"{PH}/1k/{COMP}/{COMP}_1k.gltf"
    yield "air-compressor", f"{COMP}.bin", f"{PH}/8k/{COMP}/{COMP}.bin"
    for link in [*LINKS, "cylinder", "piston"]:
        variant = "irb6700_200_260" if link in {"link_2", "link_3", "link_4"} else "irb6700"
        yield "industrial-arm", f"{link}.stl", f"{ABB}/{variant}/visual/{link}.stl"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    hashes = dict(line.split() for line in (ROOT / "sources.sha256").read_text().splitlines())
    for name, file, url in sources():
        target = ROOT / name / "raw" / file
        target.parent.mkdir(exist_ok=True, parents=True)
        if args.fetch:
            subprocess.run(["curl", "-fsSL", url, "-o", target], check=True)
        if hashes.get(hashlib.sha256(target.read_bytes()).hexdigest()) != file:
            raise ValueError(f"Unrecognized source for {file}")
    save("industrial-arm", robot(ROOT / "industrial-arm/raw"))
    save("air-compressor", compressor(ROOT / "air-compressor/raw"))
    save("global-hawk", aircraft(ROOT / "global-hawk/raw"))
    save("b787", trimesh.load_mesh(ROOT.parent / "site/assets/b787_10.stl", process=False))
