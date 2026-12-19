"""Model coverage: which cameras see each part of the true object surface (truth, evaluation).

Samples the placed object's surface and asks, per sample, which cameras see it from its front
side within the grazing limit, with the hangar and the object itself as occluders, and again
with the object alone. The difference is what the hangar hides. Also classes the search cells
inside the object's bounding box (empty hangar) as seen, hidden by the hangar or out of frame.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from hangar.artifacts import Installation
from hangar.kernel.coverage import POINT_BLOCKED, POINT_OUT_OF_VIEW, POINT_SEEN, coverage
from hangar.kernel.coverage.oriented import normal_class, popcount, sample_surface, surface_views
from hangar.kernel.raycast import MeshScene
from hangar.site import HangarMap

SPACING_M = 0.15
BOX_PITCH_M = 1.0


def _pct(area: NDArray[np.float64], m: NDArray[np.bool_]) -> float:
    total = float(area.sum())
    return round(100 * float(area[m].sum()) / total, 2) if total else 0.0


def _box_cells(
    lo: NDArray[np.float64], hi: NDArray[np.float64], pitch: float
) -> NDArray[np.float64]:
    axes = [
        np.arange(a + pitch / 2, max(b, a + pitch / 2) + 1e-9, pitch)
        for a, b in zip(lo, hi, strict=True)
    ]
    return np.stack(np.meshgrid(*axes, indexing="ij"), -1).reshape(-1, 3)


def box_occlusion(
    installation: Installation, hangar: HangarMap, lo: NDArray[np.float64], hi: NDArray[np.float64]
) -> dict[str, Any]:
    """Cells of the object's bounding box in the empty hangar: seen, hidden by it, out of frame."""
    pts = _box_cells(lo, hi, BOX_PITCH_M)
    scene = hangar.scene()
    pts = pts[scene.distance(pts) > 0.3]  # not structure
    cov = coverage(installation.kernel_cameras(), scene, pts)
    n = max(len(pts), 1)
    return {
        "box_m": [lo.round(2).tolist(), hi.round(2).tolist()],
        "cells": len(pts),
        "pitch_m": BOX_PITCH_M,
        "seen_pct": round(100 * float((cov.point_class == POINT_SEEN).sum()) / n, 2),
        "hidden_by_hangar_pct": round(100 * float((cov.point_class == POINT_BLOCKED).sum()) / n, 2),
        "out_of_frame_pct": round(100 * float((cov.point_class == POINT_OUT_OF_VIEW).sum()) / n, 2),
        "below_3_views_because_of_hangar_pct": round(
            100 * float(((cov.in_frame >= 3) & (cov.views < 3)).sum()) / n, 2
        ),
    }


def model_coverage(
    installation: Installation,
    hangar: HangarMap,
    obj: tuple[NDArray[np.float64], NDArray[np.int64]],
) -> tuple[dict[str, Any], dict[str, NDArray[Any]]]:
    """Stats and arrays (points, normals, area_m2, mask, views, mask_without_hangar)."""
    v, t = obj
    pts, nrm, _, area = sample_surface(v, t, SPACING_M)
    cams = installation.kernel_cameras()
    ids = [c.id for c in installation.cameras]
    alone, full = MeshScene(), hangar.scene()
    alone.add_mesh(v, t, "object")
    full.add_mesh(v, t, "object")
    sv_alone = surface_views(cams, alone, pts, nrm, two_sided=True)
    sv = surface_views(cams, full, pts, nrm, two_sided=True)
    up = normal_class(nrm) == 0
    stats = {
        "label": "truth (evaluation only; System never reads it)",
        "installation": installation.name,
        "denominator": "object surface area, two-sided samples every ~0.15 m",
        "area_m2": round(float(area.sum()), 1),
        **{f"views_ge{k}_pct": _pct(area, sv.views >= k) for k in (1, 2, 3)},
        "up_facing_views_ge2_pct": _pct(area[up], sv.views[up] >= 2) if up.any() else None,
        "unseen_pct": _pct(area, sv.views == 0),
        "unseen_because_of_hangar_pct": _pct(area, (sv.views == 0) & (sv_alone.views > 0)),
        "views_lost_to_hangar_area_m2": round(
            float((area * popcount(sv_alone.mask & ~sv.mask)).sum()), 1
        ),
        "per_camera_m2": {
            i: round(float(area[(sv.mask >> np.uint32(k)) & np.uint32(1) == 1].sum()), 1)
            for k, i in enumerate(ids)
        },
        "bounding_box_occlusion": box_occlusion(installation, hangar, v.min(0), v.max(0)),
    }
    arrays = {
        "points": pts.astype(np.float32), "normals": nrm.astype(np.float32),
        "area_m2": area.astype(np.float32), "mask": sv.mask, "views": sv.views,
        "mask_without_hangar": sv_alone.mask,
    }  # fmt: skip
    return stats, arrays


def save_exposure(directory: Any, stats: dict[str, Any], arrays: dict[str, NDArray[Any]]) -> None:
    """exposure.json (hsc.exposure/1) and exposure.npz in a case folder."""
    d = Path(directory)
    d.mkdir(parents=True, exist_ok=True)
    (d / "exposure.json").write_text(
        json.dumps(
            {"schema": "hsc.exposure/1", "cameras": list(stats["per_camera_m2"]), "stats": stats},
            indent=1,
        )
        + "\n"
    )
    np.savez_compressed(d / "exposure.npz", allow_pickle=False, **arrays)
