"""What each camera paints on the hangar, and what the hangar hides from all of them.

Two design-time reports, map only:
- painted map surfaces: area samples of the hangar's interior surfaces with a camera bitmask
  each (bit k = installation camera k sees it, front side, within the grazing limit). The
  floor is the stand-in for an object's top: floor painted by two roof cameras is top-down
  overlap.
- hangar occlusion: for search cells inside any box (the whole search volume by default, or a
  box the caller passes), the share no camera sees because the map is in the way, the share
  no camera even has in frame, and the views lost to each map part.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray

from hangar.artifacts import Installation
from hangar.design.multiview import MultiView
from hangar.kernel.coverage.oriented import popcount, sample_surface, surface_views
from hangar.site import HALL, PARTS, HangarMap

SPACING_M = 0.5
"""One map surface sample per this many metres squared (about)."""
INTERIOR_TOL_M = 0.05

# Cell classes in the occlusion arrays.
CELL_SEEN = 0
CELL_HANGAR_HIDDEN = 1
"""In some camera's frame, but the map blocks every such camera."""
CELL_OUT_OF_FRAME = 2
CELL_CLASS = {
    CELL_SEEN: "seen",
    CELL_HANGAR_HIDDEN: "hidden_by_hangar",
    CELL_OUT_OF_FRAME: "out_of_frame",
}


@dataclass(frozen=True)
class Painted:
    points: NDArray[np.float32]
    normals: NDArray[np.float32]
    part: NDArray[np.int8]
    area_m2: NDArray[np.float32]
    mask: NDArray[np.uint32]
    views: NDArray[np.uint8]
    stats: dict[str, Any]


def _interior(p: NDArray[np.float64]) -> NDArray[np.bool_]:
    dw = np.minimum(HALL.half_x_m - np.abs(p[:, 0]), HALL.half_y_m - np.abs(p[:, 1]))
    z = p[:, 2]
    return (
        (dw >= -INTERIOR_TOL_M)
        & (z >= -INTERIOR_TOL_M)
        & (z <= HALL.roof_z(p[:, 1]) + INTERIOR_TOL_M)
    )


def painted_surfaces(
    installation: Installation, hangar: HangarMap, spacing_m: float = SPACING_M
) -> Painted:
    """Camera bitmask per interior map surface sample, and area totals per camera and part."""
    pts, nrm, tri, area = sample_surface(hangar.vertices, hangar.triangles, spacing_m)
    keep = _interior(pts)
    pts, nrm, tri, area = pts[keep], nrm[keep], tri[keep], area[keep]
    part = hangar.labels[tri]
    cams = installation.kernel_cameras()
    sv = surface_views(cams, hangar.scene(), pts, nrm, two_sided=True)
    stats = painted_stats([c.id for c in installation.cameras], part, area, sv.mask, sv.views)
    return Painted(
        pts.astype(np.float32), nrm.astype(np.float32), part.astype(np.int8),
        area.astype(np.float32), sv.mask, sv.views, stats,
    )  # fmt: skip


def painted_stats(
    ids: Sequence[str], part: NDArray[np.int64], area: NDArray[np.float64],
    mask: NDArray[np.uint32], views: NDArray[np.uint8],
) -> dict[str, Any]:  # fmt: skip
    """Area painted by each camera, overlap area histogram, per part; floor top-down overlap."""
    roof_bits = np.uint32(sum(1 << k for k, i in enumerate(ids) if "roof" in i))
    roof_views = popcount(mask & roof_bits)
    parts: dict[str, Any] = {}
    for i, name in enumerate(PARTS):
        m = part == i
        if not m.any():
            continue
        a = float(area[m].sum())
        parts[name] = {
            "area_m2": round(a, 1),
            **{
                f"ge{k}_pct": round(100 * float(area[m & (views >= k)].sum()) / a, 2)
                for k in (1, 2, 3)
            },
        }
    floor = part == PARTS.index("floor")
    fa = float(area[floor].sum()) or 1.0
    return {
        "denominator": "interior map surface area (m2), two-sided samples",
        "area_m2": round(float(area.sum()), 1),
        "per_camera_m2": {
            i: round(float(area[(mask >> np.uint32(k)) & np.uint32(1) == 1].sum()), 1)
            for k, i in enumerate(ids)
        },
        "overlap_area_m2": {
            str(k): round(float(area[views == k].sum()), 1) for k in range(int(views.max()) + 1)
        },
        "parts": parts,
        "floor_roof_views_ge1_pct": round(
            100 * float(area[floor & (roof_views >= 1)].sum()) / fa, 2
        ),
        "floor_roof_views_ge2_pct": round(
            100 * float(area[floor & (roof_views >= 2)].sum()) / fa, 2
        ),
    }


def occlusion(
    mv: MultiView, box: tuple[Sequence[float], Sequence[float]] | None = None
) -> tuple[dict[str, Any], NDArray[np.int8], NDArray[np.int64]]:
    """Hangar occlusion of the search cells inside `box` (lo, hi corners), or all of them.

    Returns the report, a class per in-volume cell (CELL_*) and the map part that blocks the
    most cameras at each cell (-1 if none).
    """
    vv = mv.volume_views.astype(np.int64)
    inf = mv.in_frame.astype(np.int64)
    cls = np.where(
        vv > 0, CELL_SEEN, np.where(inf > 0, CELL_HANGAR_HIDDEN, CELL_OUT_OF_FRAME)
    ).astype(np.int8)
    blocked = mv.blocker_part >= 0
    counts = np.stack([(mv.blocker_part == i).sum(0) for i in range(len(PARTS))])
    main = np.where(blocked.any(0), counts.argmax(0), -1)
    inside = np.ones(len(vv), bool)
    if box is not None:
        lo, hi = np.asarray(box[0], float), np.asarray(box[1], float)
        inside = np.all((mv.points >= lo) & (mv.points <= hi), axis=1)
    n = int(inside.sum())

    def pct(m: NDArray[np.bool_]) -> float:
        return round(100 * float((m & inside).sum()) / n, 2) if n else 0.0

    lost = inf - vv
    by_part = {
        PARTS[i]: {
            "cells_hidden": int(((main == i) & (cls == CELL_HANGAR_HIDDEN) & inside).sum()),
            "cells_below_3_views": int(((counts[i] > 0) & (inf >= 3) & (vv < 3) & inside).sum()),
        }
        for i in range(len(PARTS))
        if ((counts[i] > 0) & inside).any()
    }
    report = {
        "box_m": None if box is None else [list(map(float, box[0])), list(map(float, box[1]))],
        "cells": n,
        "pitch_note": "cells are the design search grid; class per cell, empty hangar",
        "seen_pct": pct(cls == CELL_SEEN),
        "hidden_by_hangar_pct": pct(cls == CELL_HANGAR_HIDDEN),
        "out_of_frame_pct": pct(cls == CELL_OUT_OF_FRAME),
        "below_3_views_because_of_hangar_pct": pct((inf >= 3) & (vv < 3)),
        "views_lost_to_hangar": int(lost[inside].sum()),
        "probes_with_no_view_pct": round(100 * float((mv.counts[:, inside] == 0).mean()), 2)
        if n
        else 0.0,
        "by_part": dict(sorted(by_part.items(), key=lambda kv: -kv[1]["cells_below_3_views"])),
    }
    return report, cls, main
