"""Final-cloud scores against the true object surface. Offline truth only.

Implements the challenge's stated coverage rule (`.local/site/challenge-digest.md`, Brief):
a surface point is covered when a cloud point lies within 3 mm of it; points more than
100 mm from the true surface are not used; points 3–100 mm away count only in the RMS.
The results page reports coverage at 100 mm instead, so both are reported, never one alone.

Independent of the acquisition pipeline and of `hangar.kernel`: distances come from
Open3D's point-to-mesh query and a nearest-neighbour search over the cloud, not from the
raycaster the Sim and System share.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import numpy as np
import open3d as o3d
import trimesh
from numpy.typing import NDArray

from hangar.judge.cloud.ply import iter_ply_xyz

SCHEMA = "hsc.cloud_score/1"
COVER_M = 0.003
"""Brief: a surface point is covered within 3 mm."""
USE_M = 0.100
"""Brief: points beyond 100 mm from the true surface are not used. Results page: coverage."""
SAMPLES = 200_000
"""Area-weighted surface samples. 95 % CI half-width ≤ 0.22 percentage points."""
SEED = 20261218
"""Fixed and unrelated to any Sim seed, so Judge sampling never correlates with Sim noise."""
HANGAR_INTERIOR = ((-40.0, -36.0, -0.05), (40.0, 36.0, 31.6))
"""Published interior with a small tolerance (digest, Environment). Points outside are flagged."""
_BATCH = 250_000


def _ci95(p: float, n: int) -> tuple[float, float]:
    """Wilson interval for a sampled share."""
    if n == 0:
        return (0.0, 1.0)
    z = 1.959964
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, centre - half), min(1.0, centre + half))


def face_components(mesh: trimesh.Trimesh) -> NDArray[np.int64]:
    """Connected component label per face. Vertices are merged at 1 µm first, because an STL
    loaded with process=False repeats every vertex per face. Union-find; no scipy needed."""
    _, vid = np.unique(np.round(np.asarray(mesh.vertices) * 1e6), axis=0, return_inverse=True)
    faces = vid.reshape(-1)[np.asarray(mesh.faces)]
    parent = list(range(int(vid.max()) + 1 if len(vid) else 0))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for a, b, c in faces.tolist():
        for u, v in ((a, b), (a, c)):
            ru, rv = find(u), find(v)
            if ru != rv:
                parent[max(ru, rv)] = min(ru, rv)
    roots = np.fromiter((find(f[0]) for f in faces.tolist()), np.int64, len(faces))
    return np.unique(roots, return_inverse=True)[1].astype(np.int64).reshape(-1)


class _Accumulator:
    """Streams cloud chunks against the surface samples; holds O(samples) state only."""

    def __init__(self, mesh: trimesh.Trimesh, surface: NDArray[np.float64]) -> None:
        self.surface = np.ascontiguousarray(surface, dtype=np.float64)
        self.closest_sq = np.full(len(surface), np.inf)
        self.scene = o3d.t.geometry.RaycastingScene()
        self.scene.add_triangles(
            o3d.core.Tensor.from_numpy(np.asarray(mesh.vertices, dtype=np.float32)),
            o3d.core.Tensor.from_numpy(np.asarray(mesh.faces, dtype=np.uint32)),
        )
        self.total = self.nonfinite = self.used = self.within_cover = self.outside = 0
        self.squared_error = 0.0

    def add(self, chunk: NDArray[np.floating]) -> None:
        self.total += len(chunk)
        finite = np.isfinite(chunk).all(axis=1)
        self.nonfinite += int((~finite).sum())
        xyz = np.require(chunk[finite], dtype=np.float32, requirements=["C", "A"])
        lo, hi = HANGAR_INTERIOR
        self.outside += int((~((xyz >= lo) & (xyz <= hi)).all(axis=1)).sum())
        errors = self.scene.compute_distance(o3d.core.Tensor.from_numpy(xyz)).numpy()
        keep = errors <= np.float32(USE_M)
        if not keep.any():
            return
        self.used += int(keep.sum())
        self.within_cover += int((errors <= np.float32(COVER_M)).sum())
        self.squared_error += float(np.square(errors[keep], dtype=np.float64).sum())
        # Only samples not yet covered at 3 mm can change either coverage answer.
        open_ = np.flatnonzero(self.closest_sq > COVER_M**2)
        if not len(open_):
            return
        near = np.ascontiguousarray(xyz[keep], dtype=np.float64)
        index = o3d.core.nns.NearestNeighborSearch(o3d.core.Tensor.from_numpy(near))
        index.knn_index()
        query = o3d.core.Tensor.from_numpy(np.ascontiguousarray(self.surface[open_]))
        _, distances_sq = index.knn_search(query, 1)
        self.closest_sq[open_] = np.minimum(self.closest_sq[open_], distances_sq.numpy().ravel())


def score_cloud(
    mesh: trimesh.Trimesh,
    points: NDArray[np.floating] | Iterable[NDArray[np.floating]],
    *,
    samples: int = SAMPLES,
    seed: int = SEED,
    max_components: int = 50,
) -> dict[str, Any]:
    """Score the cloud using the same draw as the per-surface diagnostic."""
    return score_with_distances(
        mesh, points, samples=samples, seed=seed, max_components=max_components
    )[0]


def score_with_distances(
    mesh: trimesh.Trimesh,
    points: NDArray[np.floating] | Iterable[NDArray[np.floating]],
    *,
    samples: int = SAMPLES,
    seed: int = SEED,
    max_components: int = 50,
) -> tuple[dict[str, Any], NDArray[np.float64]]:
    """Score world-frame points in metres against the placed object mesh.

    `points` is one (n, 3) array (memory-mapped is fine; it is read in slices, never
    copied whole) or an iterable of (k, 3) chunks, so clouds larger than memory stream.
    """
    if samples < 1 or mesh.is_empty or not np.isfinite(mesh.area) or mesh.area <= 0:
        raise ValueError("expected a positive sample count and a finite, positive surface area")
    if isinstance(points, np.ndarray):
        if points.ndim != 2 or points.shape[1] != 3:
            raise ValueError("expected (n, 3) XYZ")
        array = points
        points = (array[i : i + _BATCH] for i in range(0, len(array), _BATCH))
    sampled = trimesh.sample.sample_surface(mesh, samples, seed=seed)
    surface, face = sampled[0], sampled[1]
    acc = _Accumulator(mesh, surface)
    for chunk in points:
        if chunk.ndim != 2 or chunk.shape[1] != 3:
            raise ValueError("expected (k, 3) XYZ chunks")
        acc.add(chunk)
    closest_sq = acc.closest_sq
    covered_3 = closest_sq <= COVER_M**2
    covered_100 = closest_sq <= USE_M**2

    comp_of_face = face_components(mesh)
    comp = comp_of_face[face]
    n_comp = int(comp_of_face.max()) + 1 if len(comp_of_face) else 0
    face_area = mesh.area_faces
    comp_area = np.bincount(comp_of_face, weights=face_area, minlength=n_comp)
    order = np.argsort(-comp_area)
    n_samples = np.bincount(comp, minlength=n_comp)
    hit_3 = np.bincount(comp, weights=covered_3, minlength=n_comp)
    hit_100 = np.bincount(comp, weights=covered_100, minlength=n_comp)
    # Where each part is (truth side, Judge only): area-weighted centroid and the bbox of its
    # faces, so a viewer can point at the worst-covered parts.
    centre = mesh.triangles_center
    cen = np.stack([np.bincount(comp_of_face, weights=face_area * centre[:, i], minlength=n_comp)
                    for i in range(3)], axis=1) / np.maximum(comp_area, 1e-12)[:, None]  # fmt: skip
    tri = mesh.triangles

    def bbox(c: int) -> list[list[float]]:
        v = tri[comp_of_face == c].reshape(-1, 3)
        return [v.min(axis=0).round(4).tolist(), v.max(axis=0).round(4).tolist()]

    components = [
        dict(
            component=int(c),
            centroid_m=cen[c].round(4).tolist(),
            bbox_m=bbox(int(c)),
            area_m2=float(comp_area[c]),
            samples=int(n_samples[c]),
            coverage_3mm=float(hit_3[c] / n_samples[c]) if n_samples[c] else None,
            coverage_100mm=float(hit_100[c] / n_samples[c]) if n_samples[c] else None,
        )
        for c in order[:max_components]
    ]
    # Over every component, not only the reported ones: a lost small part must count.
    lost = int(((n_samples > 0) & (hit_100 == 0)).sum())
    unsampled = int((n_samples == 0).sum())

    c3 = float(covered_3.mean())
    c100 = float(covered_100.mean())
    rms_mm = 1000 * (acc.squared_error / acc.used) ** 0.5 if acc.used else None
    result = dict(
        schema=SCHEMA,
        metric_version="cloud/1",
        threshold_version="cloud/1",
        rule=dict(
            cover_m=COVER_M,
            use_m=USE_M,
            source="challenge brief (3 mm) and results page (100 mm); both reported",
        ),
        sampling=dict(samples=samples, seed=seed, area_m2=float(mesh.area)),
        coverage_3mm=c3,
        coverage_3mm_ci95=_ci95(c3, samples),
        coverage_100mm=c100,
        coverage_100mm_ci95=_ci95(c100, samples),
        rms_mm=rms_mm,
        coverage_per_rms_pct_per_mm=(100 * c100 / rms_mm) if rms_mm else None,
        points=dict(
            total=acc.total,
            nonfinite=acc.nonfinite,
            used=acc.used,
            within_3mm=acc.within_cover,
            beyond_100mm=acc.total - acc.nonfinite - acc.used,
            beyond_100mm_share=(
                (acc.total - acc.nonfinite - acc.used) / (acc.total - acc.nonfinite)
                if acc.total > acc.nonfinite
                else None
            ),
            outside_hangar_interior=acc.outside,
        ),
        components=dict(
            count=n_comp,
            reported=len(components),
            with_no_coverage=lost,
            unsampled=unsampled,
            largest=components,
        ),
    )
    # Distances are sufficient for both thresholds. Once within 3 mm, later
    # chunks can only decrease the distance, so those values are upper bounds.
    return result, np.sqrt(closest_sq)


def score_files(object_stl: Path, cloud_ply: Path, **kwargs: Any) -> dict[str, Any]:
    """Score a PLY file against an object STL (both world frame, metres)."""
    return score_files_with_distances(object_stl, cloud_ply, **kwargs)[0]


def score_files_with_distances(
    object_stl: Path, cloud_ply: Path, **kwargs: Any
) -> tuple[dict[str, Any], NDArray[np.float64], trimesh.Trimesh]:
    """score_files plus each surface sample's distance to the cloud and the mesh (for the map)."""
    mesh = trimesh.load_mesh(object_stl, process=False)
    if not isinstance(mesh, trimesh.Trimesh):
        raise ValueError("expected a single triangle mesh")
    fmt, fields, chunks = iter_ply_xyz(cloud_ply, _BATCH)
    result, dist = score_with_distances(mesh, chunks, **kwargs)
    result["ply"] = dict(
        format=fmt,
        fields=list(fields),
        provenance_fields=[f for f in fields if f not in ("x", "y", "z")],
        bytes=cloud_ply.stat().st_size,
    )
    return result, dist, mesh
