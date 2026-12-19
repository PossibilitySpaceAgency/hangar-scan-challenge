"""Raycast coverage of the empty search volume for an installation (P1, P2, P3)."""

from __future__ import annotations

from typing import Any

import numpy as np

from hangar.artifacts import CoverageMap, GridSpec, Installation
from hangar.kernel.coverage import BLOCKED, IN_VOLUME, coverage, sample_volume
from hangar.site import HALL, PARTS, HangarMap

STRUCTURE_MARGIN_M = 0.3
"""Search cells closer than this to a map triangle are structure, as in the kernel study."""
MOUNT_MIN_CLEAR_M = 0.1
MOUNT_MAX_GAP_M = {"roof": 1.0}
DEFAULT_MAX_GAP_M = 0.6
"""A camera counts as attached to mapped structure within this distance of a surface (P1)."""


def mount_check(installation: Installation, hangar: HangarMap) -> list[dict[str, Any]]:
    """P1: every camera must sit on mapped structure without clipping it."""
    scene = hangar.scene()
    pos = np.array([c.pose.position for c in installation.cameras])
    dist = scene.distance(pos)
    inside = scene.inside(pos)
    _, prim = scene.closest(pos)
    rows = []
    for cam, d, ins, p in zip(installation.cameras, dist, inside, prim, strict=True):
        kind = "roof" if "roof" in str(cam.mount.get("kind", cam.id)) else "low"
        gap = MOUNT_MAX_GAP_M.get(kind, DEFAULT_MAX_GAP_M)
        flags = []
        if ins or d < MOUNT_MIN_CLEAR_M:
            flags.append("inside_or_clipping_structure")
        if d > gap:
            flags.append(f"no_structure_within_{gap}m")
        flags.append("clearance_and_service_access_unverified")
        rows.append(
            {
                "camera": cam.id,
                "distance_to_structure_m": round(float(d), 3),
                "nearest_part": PARTS[hangar.labels[p]] if p >= 0 else None,
                "ok": not (set(flags) - {"clearance_and_service_access_unverified"}),
                "flags": flags,
            }
        )
    return rows


def coverage_map(
    installation: Installation, hangar: HangarMap, pitch_m: float = 1.0
) -> CoverageMap:
    """Views, GSD and view separation per cell of the empty hangar, crane where hangar has it."""
    scene = hangar.scene()
    vol = sample_volume(HALL, pitch_m, structure=scene, structure_margin_m=STRUCTURE_MARGIN_M)
    idx = np.flatnonzero(vol.status == IN_VOLUME)
    pts = vol.points[idx]
    cams = installation.kernel_cameras()
    cov = coverage(cams, scene, pts)
    n = len(vol.points)
    views = np.zeros(n, np.uint8)
    views[idx] = np.minimum(cov.views, 255)
    gsd = np.full(n, np.nan, np.float32)
    gsd[idx] = 1e3 * cov.min_gsd_m
    sep = np.zeros(n, bool)
    sep[idx] = (cov.views >= 2) & (cov.max_separation_deg >= 60)

    cav = pts[:, 2] > HALL.eave_z_m
    seen = cov.views > 0

    def pct(m: np.ndarray) -> float:
        return round(100 * float(m.mean()), 3) if m.size else 0.0

    stats = {
        "denominator": "in-volume cells of the empty hangar (no object)",
        "pitch_m": pitch_m,
        "structure_margin_m": STRUCTURE_MARGIN_M,
        "cells": int(len(pts)),
        "cells_roof_cavity": int(cav.sum()),
        "views_ge1_pct": pct(cov.views >= 1),
        "views_ge2_pct": pct(cov.views >= 2),
        "views_ge3_pct": pct(cov.views >= 3),
        "cavity_views_ge3_pct": pct(cov.views[cav] >= 3),
        "sep60_pct": pct(sep[idx]),
        "gsd_p50_mm": round(float(np.percentile(gsd[idx][seen], 50)), 2) if seen.any() else None,
        "gsd_p95_mm": round(float(np.percentile(gsd[idx][seen], 95)), 2) if seen.any() else None,
        "gsd_max_mm": round(float(np.nanmax(gsd[idx])), 2) if seen.any() else None,
    }
    per_camera = tuple(
        {"id": c.name, "cells_seen": int((cov.status[k] == 0).sum())} for k, c in enumerate(cams)
    )
    blocked = cov.status == BLOCKED
    part = np.where(blocked, hangar.labels[np.maximum(cov.blocker_primitive, 0)], -1)
    blockers = tuple(
        sorted(
            (
                {"part": PARTS[i], "cells": int((part == i).any(0).sum())}
                for i in range(len(PARTS))
                if (part == i).any()
            ),
            key=lambda r: -r["cells"],
        )
    )
    xs, ys, zs = vol.axes
    grid = GridSpec((float(xs[0]), float(ys[0]), float(zs[0])), pitch_m, vol.shape)
    return CoverageMap(
        installation.name, grid, vol.status, views, gsd, sep, hangar.crane_x_m, 3, stats,
        per_camera, blockers,
    )  # fmt: skip
