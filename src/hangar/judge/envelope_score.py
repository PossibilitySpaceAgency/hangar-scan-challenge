"""Envelope scores (E2, E3, E5) from the true object surface. Offline truth only."""

from __future__ import annotations

from itertools import product
from pathlib import Path
from typing import Any

import numpy as np
import trimesh
from numpy.typing import NDArray

from hangar.artifacts import CANDIDATE, EXCLUDED, RULED_OUT, UNRESOLVED, Envelope
from hangar.judge.cloud.score import face_components

SURFACE_SAMPLES = 50_000
RETAIN_TARGET = 0.999
"""E3/E5: share of true surface that must stay candidate or unresolved."""
USEFUL_OPEN_FRACTION = 0.5
USEFUL_CANDIDATE_SHARE = 0.5
"""E5: at least this share of true surface must sit in CANDIDATE (not only UNRESOLVED) cells."""
"""E5: candidate + unresolved must cover less than this share of the search volume."""


def _cell_index(env: Envelope, p: NDArray[np.float64]) -> NDArray[np.int64]:
    g = env.grid
    # Cell k spans origin + pitch * (k - 1/2) .. origin + pitch * (k + 1/2); floor, not rint,
    # so a sample at z = -0.0 on the floor lands in the bottom cell.
    ijk = np.floor((p - np.asarray(g.origin_m)) / g.pitch_m + 0.5).astype(np.int64)
    ijk[:, 2] = np.maximum(ijk[:, 2], np.where(p[:, 2] > -1e-6, 0, -1))
    ok = ((ijk >= 0) & (ijk < np.asarray(g.shape))).all(1)
    flat = np.full(len(p), -1, np.int64)
    flat[ok] = np.ravel_multi_index(tuple(ijk[ok].T), g.shape)
    return flat


def score_envelope(
    env: Envelope,
    obj: tuple[NDArray[np.float64], NDArray[np.int64]] | None,
    *,
    samples_path: Path | None = None,
    seed: int = 0,
    thin_features: dict[str, list[int]] | None = None,
) -> dict[str, Any]:
    """Scores for one case. obj is the placed object mesh in world metres, or None when empty."""
    vols = env.volumes_m3()
    search = vols["ruled_out"] + vols["candidate"] + vols["unresolved"]
    open_frac = (vols["candidate"] + vols["unresolved"]) / search if search else 1.0
    out: dict[str, Any] = {
        "schema": "hsc.envelope_score/2",
        "metric_version": "envelope/2",
        "threshold_version": "envelope/1",
        "thresholds": dict(
            retain_min=RETAIN_TARGET,
            open_max_exclusive=USEFUL_OPEN_FRACTION,
            candidate_min=USEFUL_CANDIDATE_SHARE,
        ),
        "volumes_m3": vols,
        "search_volume_m3": search,
        "open_fraction": open_frac,
        "regions": len(env.regions),
        "recovery_reason": env.recovery_reason,
    }
    if obj is None:
        if samples_path is not None:
            np.savez(samples_path, points=np.empty((0, 3)), **{"class": np.empty(0, np.int8)})  # pyright: ignore[reportArgumentType]
        fp = vols["candidate"]
        out.update(
            {
                "false_positive_m3": fp,
                "checks": {"E5_empty_no_candidates": fp == 0.0},
            }
        )
        return out

    mesh = trimesh.Trimesh(obj[0], obj[1], process=False)
    if mesh.is_empty or not np.isfinite(mesh.area) or mesh.area <= 0:
        raise ValueError("expected finite positive mesh area")
    sampled = trimesh.sample.sample_surface(mesh, SURFACE_SAMPLES, seed=seed)
    pts = np.asarray(sampled[0], dtype=np.float64)
    below = pts[:, 2] < -1e-6
    # Surface under the floor plane cannot be observed or searched; report it, don't score it.
    idx = _cell_index(env, pts[~below])
    cls = np.where(idx >= 0, env.cls[np.maximum(idx, 0)], -1)
    if not len(cls):
        raise ValueError("no sampled surface above floor")
    if samples_path is not None:
        np.savez(samples_path, points=pts[~below], **{"class": cls})  # pyright: ignore[reportArgumentType]
    share = {
        "candidate": float((cls == CANDIDATE).mean()),
        "unresolved": float((cls == UNRESOLVED).mean()),
        "ruled_out": float((cls == RULED_OUT).mean()),
        "excluded": float((cls == EXCLUDED).mean()),
        "outside_grid": float((cls == -1).mean()),
    }
    retained = share["candidate"] + share["unresolved"]
    true_cells = np.unique(idx[idx >= 0])
    cand_cells = int((env.cls == CANDIDATE).sum())
    hit_cells = int((env.cls[true_cells] == CANDIDATE).sum())
    region_of_cell = _region_hits(env, true_cells)
    components = _component_checks(env, mesh, sampled[1][~below], cls, seed)
    features = _feature_checks(env, mesh, thin_features or {}, seed)
    groups_ok = all(g["pass"] for g in components + list(features.values()))
    out.update(
        {
            "sampling": dict(samples=SURFACE_SAMPLES, seed=seed),
            "components": components,
            "thin_features": features,
            "surface_share": share,
            "surface_below_floor": float(below.mean()),
            "surface_retained": retained,
            "true_cells": int(len(true_cells)),
            "candidate_precision": hit_cells / cand_cells if cand_cells else 0.0,
            "candidate_to_surface_cells": cand_cells / len(true_cells) if len(true_cells) else None,
            "regions_touching_object": region_of_cell,
            "checks": {
                "E3_surface_retained": retained >= RETAIN_TARGET and groups_ok,
                "E5_useful": retained >= RETAIN_TARGET
                and open_frac < USEFUL_OPEN_FRACTION
                and share["candidate"] >= USEFUL_CANDIDATE_SHARE,
            },
        }
    )
    return out


def _region_hits(env: Envelope, true_cells: NDArray[np.int64]) -> int:
    """Flood 26-connected candidate cells seeded only from sampled surface hits."""
    if not env.regions or not len(true_cells):
        return 0
    mask = np.pad((env.cls == CANDIDATE).reshape(env.grid.shape), 1)
    sx, sy, sz = (k // mask.itemsize for k in mask.strides)
    offsets = [x * sx + y * sy + z * sz for x, y, z in product((-1, 0, 1), repeat=3) if x or y or z]
    start = np.ravel_multi_index(
        tuple(np.array(np.unravel_index(true_cells, env.grid.shape)) + 1), mask.shape
    )
    remaining = mask.ravel()
    hits = 0
    for i in np.asarray(start).ravel().tolist():
        if not remaining[i]:
            continue
        hits += 1
        remaining[i] = False
        stack = [i]
        while stack:
            cell = stack.pop()
            for delta in offsets:
                if remaining[cell + delta]:
                    remaining[cell + delta] = False
                    stack.append(cell + delta)
    return hits


def _check(total: int, retained: int) -> dict[str, Any]:
    return {
        "samples": total,
        "retained": retained / total if total else None,
        "pass": bool(total and retained / total >= RETAIN_TARGET),
    }


def _probe(
    env: Envelope, mesh: trimesh.Trimesh, faces: NDArray[np.int64], seed: int
) -> dict[str, Any]:
    """Targeted area draw for small or explicitly annotated groups only."""
    vertices, inverse = np.unique(mesh.faces[faces], return_inverse=True)
    group = trimesh.Trimesh(mesh.vertices[vertices], inverse.reshape(-1, 3), process=False)
    if group.area <= 0:
        return _check(0, 0)
    pts = trimesh.sample.sample_surface(group, 2048, seed=seed)[0]
    idx = _cell_index(env, pts[pts[:, 2] >= -1e-6])
    kept = np.isin(env.cls[idx[idx >= 0]], [CANDIDATE, UNRESOLVED])
    return _check(len(idx), int(kept.sum()))


def _component_checks(
    env: Envelope, mesh: trimesh.Trimesh, faces: NDArray[np.int64], cls: NDArray[np.int8], seed: int
) -> list[dict[str, Any]]:
    labels = face_components(mesh)
    count = int(labels.max()) + 1
    total = np.bincount(labels[faces], minlength=count)
    kept = np.bincount(labels[faces[np.isin(cls, [CANDIDATE, UNRESOLVED])]], minlength=count)
    order = np.argsort(labels)
    groups = np.split(order, np.cumsum(np.bincount(labels))[:-1])
    result = []
    for k, group in enumerate(groups):
        row = _check(int(total[k]), int(kept[k]))
        if total[k] < 1024:
            row = _probe(env, mesh, group, seed + k)
        result.append(dict(component=k, **row))
    return result


def _feature_checks(
    env: Envelope, mesh: trimesh.Trimesh, features: dict[str, list[int]], seed: int
) -> dict[str, Any]:
    out = {}
    for label, faces in features.items():
        indices = np.asarray(faces)
        if (
            not label
            or indices.ndim != 1
            or not indices.size
            or indices.dtype.kind not in "iu"
            or indices.min() < 0
            or indices.max() >= len(mesh.faces)
        ):
            raise ValueError("expected a label and valid face indices")
        out[label] = _probe(env, mesh, np.unique(indices).astype(np.int64), seed)
    return out
