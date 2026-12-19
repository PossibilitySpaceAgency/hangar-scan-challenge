"""Estimate azimuth time saved at fixed stops by retaining the best two views per hull face.

Run with the scan folders as arguments. Only reads public plans, envelope and map.
No route, station, quality score or residual is modified.
"""

import json
import sys
from pathlib import Path

import numpy as np

from hangar.artifacts import Envelope
from hangar.kernel.raycast import MeshScene
from hangar.site import load_map
from hangar.system.ground import VZ600I_3MM, PlanParams
from hangar.system.ground.plan import (
    exposed_faces,
    ground_owned,
    occupied_surface,
    quality,
    scan_window,
    search_mask,
)


def measure(run: Path) -> None:
    public = run / "public/ground"
    env = Envelope.load(public)
    meta = json.loads((public / "plan-0.json").read_text())["meta"]
    fleet = json.loads((public / "fleet.json").read_text())
    stations = meta["stations"]
    xyz = np.array([stop["xyz"] for stop in stations])
    params = PlanParams(access=fleet["ground_access"])
    occ = search_mask(env)
    centres, normals = exposed_faces(env, occ)
    if params.access == "ground":
        keep = ground_owned(centres, normals, params.ground_reach_m)
        centres, normals = centres[keep], normals[keep]
    if len(centres) > params.target_samples:
        pick = np.random.default_rng(params.seed).choice(
            len(centres), params.target_samples, replace=False
        )
        centres, normals = centres[pick], normals[pick]
    scene = MeshScene()
    hangar = load_map(Path(".local/site/assets/Hangar_model.stl"))
    scene.add_mesh(hangar.vertices, hangar.triangles, "map")
    scene.add_mesh(*occupied_surface(env, occ), "search")
    q = quality(scene, xyz, (centres, normals), VZ600I_3MM, params)
    best = np.argsort(-q, axis=0, kind="stable")[:2]
    saved = []
    for i, stop in enumerate(stations):
        use = (best == i).any(axis=0) & (q[i] > 0)
        win = stop["window_deg"]
        # A stop with no assignment retains its full window. Never credit deleting a stop.
        if use.any():
            narrow = scan_window(xyz[i], centres[use], params.window_margin_deg)
            saved.append(max(0.0, VZ600I_3MM.window_s(win) - VZ600I_3MM.window_s(narrow)))
        else:
            saved.append(0.0)
    times = np.round([np.mean(saved), np.max(saved), sum(saved)], 2)
    sys.stdout.write(f"{run.name} {len(saved)} {times}\n")


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        measure(Path(arg))
