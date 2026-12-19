"""Offline diagnostic for small mesh components missed by an area-weighted Judge draw.

Pass one or more completed suite scan folders. Print a JSON line per run. All
supplemental samples stay here in evaluation. No scan points or scores are changed.
"""

import json
import sys
import tomllib
from pathlib import Path

import numpy as np
import open3d as o3d
import trimesh

from hangar.judge.cloud import iter_ply_xyz
from hangar.judge.cloud.score import COVER_M, face_components
from hangar.sim.cameras import Placement, place_object

ROOT = Path(__file__).resolve().parents[2]
MINIMUM = 512


def detail_points(mesh, sampling):
    """Recreate the Judge draw and draw independently within each undersampled shell."""
    labels = face_components(mesh)
    seed = sampling["seed"]
    faces = trimesh.sample.sample_surface(mesh, sampling["samples"], seed=seed)[1]
    counts = np.bincount(labels[faces], minlength=int(labels.max()) + 1)
    ids = np.flatnonzero(counts < MINIMUM)
    groups = []
    for i in ids:
        piece = trimesh.Trimesh(mesh.vertices, mesh.faces[labels == i], process=False)
        groups.append(trimesh.sample.sample_surface(piece, MINIMUM, seed=seed + 1 + int(i))[0])
    return counts, ids, groups


def check(folder):
    summary = json.loads((folder / "summary.json").read_text())
    spec = tomllib.loads((ROOT / "config/cases.toml").read_text())
    case = next(
        c for c in spec["case"] if c["mesh"] and c["mesh"] == ".local/objects/" + summary["object"]
    )
    pose = Placement(**summary["placement"])
    mesh = trimesh.Trimesh(*place_object(ROOT / case["mesh"], pose), process=False)
    score = summary["score"]
    if not np.isclose(mesh.area, score["sampling"]["area_m2"], atol=1e-6, rtol=1e-8):
        raise ValueError("The suite mesh no longer matches the scored surface area")
    counts, ids, groups = detail_points(mesh, score["sampling"])
    missed = int((counts == 0).sum())
    if missed != score["components"]["unsampled"]:
        raise ValueError("The original sample draw could not be reproduced")
    result = dict(
        case=case["id"],
        stage=summary["stage"],
        components=len(counts),
        unsampled=missed,
        rechecked=len(ids),
        samples_per_recheck=MINIMUM,
    )
    if not groups:
        return result
    # These are proximity hits. A nearby surface within 3 mm can also supply the return.
    samples = np.concatenate(groups)
    hit = np.zeros(len(samples), dtype=bool)
    _, _, chunks = iter_ply_xyz(folder / "public/result/cloud.ply", 500_000)
    for xyz in chunks:
        if hit.all():
            break
        search = o3d.core.nns.NearestNeighborSearch(o3d.core.Tensor(np.ascontiguousarray(xyz)))
        search.knn_index()
        _, sq = search.knn_search(o3d.core.Tensor(samples[~hit]), 1)
        hit[~hit] = sq.numpy().ravel() <= COVER_M**2
    hits = hit.reshape(len(ids), MINIMUM).sum(axis=1)
    result["hits_3mm"] = {int(k): int(n) for k, n in zip(ids, hits, strict=True)}
    result["previously_unsampled_with_hits"] = int(((counts[ids] == 0) & (hits > 0)).sum())
    return result


if __name__ == "__main__":
    for path in sys.argv[1:]:
        print(json.dumps(check(Path(path))), flush=True)
