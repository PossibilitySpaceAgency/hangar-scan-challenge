"""Build the OpenFOAM propeller workpiece. SPDX-License-Identifier: GPL-3.0-only."""

import gzip
import hashlib
import io
import subprocess
import sys
from pathlib import Path

import numpy as np
import trimesh

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
import prepare
from import_models import save

URL = "https://raw.githubusercontent.com/OpenFOAM/OpenFOAM-dev/2a85f4ea2a7cbc483af15f3b241efe8ee24c3350/tutorials/resources/geometry/propeller.obj.gz"
SHA = "55240fa82cb71f7a85d2284515a334af25792977cf7839aba2bbfd110017bf68"


def rotor(path):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != SHA:
        raise ValueError("Unexpected OpenFOAM geometry")
    m = trimesh.load_mesh(io.BytesIO(gzip.decompress(data)), file_type="obj")
    m.update_faces(m.triangles_center[:, 1] < 0.049)
    m.remove_unreferenced_vertices()
    if prepare.cap_open_loops(m) != 1 or not m.is_volume:
        raise ValueError("Expected one open shaft ring")
    m.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0]))
    return prepare.place(m.apply_scale(15)).apply_translation([0, 0, 0.29])


def mounting():
    flange = trimesh.creation.cylinder(0.62, 0.10, sections=256)
    neck = trimesh.creation.cylinder(0.38, 0.24, sections=256).apply_translation([0, 0, 0.15])
    bores = [
        trimesh.creation.cylinder(0.032, 0.3, sections=48).apply_translation(
            [0.51 * np.cos(a), 0.51 * np.sin(a), 0]
        )
        for a in np.arange(16) * np.pi / 8
    ]
    return flange.union(neck).difference(bores).apply_translation([0, 0, 0.05])


if __name__ == "__main__":
    file = ROOT / "raw/propeller.obj.gz"
    if "--fetch" in sys.argv:
        file.parent.mkdir(exist_ok=True)
        subprocess.run(["curl", "-fsSL", URL, "-o", file], check=True)
    part = rotor(file).union(mounting())
    if not part.is_volume:
        raise ValueError("Open blade or mounting")
    save(ROOT.name, part)
