"""Where a scan missed the object: the Judge's own surface samples with their distance to the
cloud, and the largest missed regions (evaluation side, D25).

``write(folder, mesh, cloud, seed, samples)`` writes beside score.json:

- coverage-map.npz: xyz (float32, m) and dist_mm (float32) for a subsample of the Judge's
  surface samples, for the Score heatmap; when the cloud tags points by platform (the
  ground + drone fuse's ``mask``: bit 1 ground, bit 2 drone) also dist_ground_mm, the same samples against the
  ground robot's points alone, for the before/after view;
- coverage-map.json: totals and the 20 largest missed regions (cubic bins about a twelfth of
  the object's diagonal, of samples farther than 3 mm from any scan point) with centroid, bbox,
  area and which way the missed surface faces; with a platform tag also ``ground_only``
  (3 mm and 100 mm coverage of the ground points alone).

Same seed and sample count as the Judge, so the numbers match score.json. The pipeline calls it
after every judged run; ``tools/coverage_map.py`` re-draws it for an existing run.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import trimesh
from numpy.typing import NDArray

from hangar.judge.cloud.ply import iter_ply_xyz
from hangar.judge.cloud.score import COVER_M, score_with_distances

KEEP = 60_000  # samples sent to the viewer


FACING = ((2, -1, "underside"), (2, 1, "top"), (0, 1, "east face"), (0, -1, "west face"),
          (1, 1, "north face"), (1, -1, "south face"))  # fmt: skip


def facing(n: NDArray[np.float64]) -> str:
    """Name the dominant direction of a mean outward normal."""
    a = int(np.argmax(np.abs(n)))
    return next(name for axis, sign, name in FACING if axis == a and sign == np.sign(n[a]))


def regions(
    xyz: NDArray[np.float64], nrm: NDArray[np.float64], miss: NDArray[np.bool_],
    area_each: float, bin_m: float,
) -> list[dict]:  # fmt: skip
    """Missed samples in cubic bins sized to the object, largest missed area first."""
    if not miss.any():
        return []
    cells = np.floor(xyz[miss] / bin_m).astype(np.int64)
    _, inv = np.unique(cells, axis=0, return_inverse=True)
    inv = inv.ravel()
    pts, nn = xyz[miss], nrm[miss]
    out = []
    for r in np.argsort(-np.bincount(inv))[:20]:
        p, n = pts[inv == r], nn[inv == r].mean(0)
        out.append(
            dict(
                centroid_m=p.mean(0).round(3).tolist(),
                bbox_m=[p.min(0).round(3).tolist(), p.max(0).round(3).tolist()],
                area_m2=round(float(len(p) * area_each), 3),
                facing=facing(n),
                samples=len(p),
            )
        )
    return out


def write(
    folder: Path, mesh: trimesh.Trimesh, cloud: Path, seed: int, samples: int
) -> dict[str, Any]:
    """Score the cloud with distances and write coverage-map.{npz,json} into folder."""
    _, _, chunks = iter_ply_xyz(cloud, 2_000_000)
    score, dist = score_with_distances(mesh, chunks, samples=samples, seed=seed)
    summary = write_scored(folder, mesh, score, dist, seed)
    return add_ground_only(folder, mesh, cloud, seed) or summary


def write_scored(
    folder: Path, mesh: trimesh.Trimesh, score: dict[str, Any], dist: NDArray[np.float64],
    seed: int,
) -> dict[str, Any]:  # fmt: skip
    """Write the map from a score already computed with distances (no second Judge pass)."""
    samples = len(dist)
    xyz, face = trimesh.sample.sample_surface(mesh, samples, seed=seed)[:2]
    nrm = mesh.face_normals[face]
    bin_m = float(np.clip(np.linalg.norm(mesh.extents) / 12, 0.25, 2.0))
    miss = dist > COVER_M
    area_each = float(mesh.area) / samples
    pick = np.random.default_rng(0).permutation(samples)[:KEEP]
    arrays = {
        "xyz": xyz[pick].astype(np.float32),
        "dist_mm": (1000 * dist[pick]).astype(np.float32),
    }
    np.savez_compressed(folder / "coverage-map.npz", **arrays)
    summary = dict(
        schema="hsc.coverage-map/1",
        coverage_3mm=score["coverage_3mm"],
        samples=samples,
        shown=int(min(KEEP, samples)),
        area_m2=float(mesh.area),
        missed_m2=round(float(miss.sum() * area_each), 3),
        bin_m=round(bin_m, 3),
        regions=regions(xyz, nrm, miss, area_each, bin_m),
    )
    (folder / "coverage-map.json").write_text(json.dumps(summary, indent=1) + "\n")
    return summary


def add_ground_only(folder: Path, mesh: trimesh.Trimesh, cloud: Path, seed: int) -> dict | None:
    """Before/after: if the cloud tags which platforms made each point (ground + drone fuse:
    ``mask`` bit 1 = ground, bit 2 = drone), score the points the ground robot contributed to
    on the same samples, and add dist_ground_mm to the npz and ``ground_only`` to the json.
    Approximate where both saw a voxel: the fused point averages the two by sigma.
    Returns the updated summary, or None for an untagged cloud."""
    if "mask" not in iter_ply_xyz(cloud, 1)[1]:
        return None
    summary = json.loads((folder / "coverage-map.json").read_text())
    samples = int(summary["samples"])
    _, _, alone = iter_ply_xyz(cloud, 2_000_000, where=("mask", 1))
    score, dist = score_with_distances(mesh, alone, samples=samples, seed=seed)
    pick = np.random.default_rng(0).permutation(samples)[:KEEP]  # same subsample as write_scored
    with np.load(folder / "coverage-map.npz") as old:
        arrays = {k: old[k] for k in old.files}
    arrays["dist_ground_mm"] = (1000 * dist[pick]).astype(np.float32)
    np.savez_compressed(folder / "coverage-map.npz", **arrays)
    summary["ground_only"] = dict(
        coverage_3mm=score["coverage_3mm"],
        coverage_100mm=score["coverage_100mm"],
        missed_m2=round(float((dist > COVER_M).sum() * float(mesh.area) / samples), 3),
    )
    (folder / "coverage-map.json").write_text(json.dumps(summary, indent=1) + "\n")
    return summary
