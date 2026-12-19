"""Multi-view coverage of oriented probes: the layout objective and its report (P3, P4).

Volume coverage asks "how many cameras see this cell". A surface needs more: k cameras on its
front side, within the grazing limit. Every search cell is tested against 14 probe normals
(6 axes, 8 diagonals); a probe counts camera j when j sees the cell and the angle between the
probe normal and the direction to j is at most MAX_INCIDENCE_DEG. Overlap is a virtue here:
two roof cameras over the same floor patch give its up-facing probes two views, which the
volume metric counted as one cell already seen.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray

from hangar.kernel.camera import Camera
from hangar.kernel.coverage import BLOCKED, IN_VOLUME, sample_volume
from hangar.kernel.coverage.oriented import (
    MAX_INCIDENCE_DEG,
    NORMAL_CLASS,
    bitmask,
    facing,
    normal_class,
    probe_normals,
    seen_with_directions,
)
from hangar.kernel.coverage.visibility import observe
from hangar.kernel.raycast import MeshScene
from hangar.site import HALL

WEIGHTS = {"k3": 1.0, "k2": 0.5, "k1": 0.25, "volume1": 0.25, "cavity3": 0.0}
"""Objective: mean over probes of these indicator terms, plus volume >= 1 view (S2 guard),
plus roof-cavity cells with >= 3 volume views when cavity3 > 0 (layout_search --cavity)."""
STRUCTURE_MARGIN_M = 0.3
OBJECT_ZONE_Z_M = 12.0
"""Report split: probes at or below this height, where most objects sit, and the rest."""

NORMALS, NORMAL_NAMES = probe_normals()
CLASS = normal_class(NORMALS)


def objective(
    counts: NDArray[np.integer],
    volume_views: NDArray[np.integer],
    cavity: NDArray[np.bool_] | None = None,
    weights: dict[str, float] | None = None,
) -> NDArray[np.float64]:
    """Score per layout. counts (..., D, N) oriented views; volume_views (..., N)."""
    w = weights or WEIGHTS
    out = (
        w["k3"] * (counts >= 3).mean((-2, -1))
        + w["k2"] * (counts >= 2).mean((-2, -1))
        + w["k1"] * (counts >= 1).mean((-2, -1))
        + w["volume1"] * (volume_views >= 1).mean(-1)
    )
    if cavity is not None and w.get("cavity3", 0.0) and cavity.any():
        out = out + w["cavity3"] * (volume_views[..., cavity] >= 3).mean(-1)
    return out


def cavity_mask(pts: NDArray[np.float64]) -> NDArray[np.bool_]:
    """Roof-cavity cells: above the eaves."""
    return pts[:, 2] > HALL.eave_z_m


def search_cells(
    scene: MeshScene, pitch_m: float
) -> tuple[NDArray[np.float64], NDArray[np.int64], Any]:
    """In-volume cell centres, their flat grid indices and the grid."""
    vol = sample_volume(HALL, pitch_m, structure=scene, structure_margin_m=STRUCTURE_MARGIN_M)
    idx = np.flatnonzero(vol.status == IN_VOLUME)
    return vol.points[idx], idx, vol


def probe_bits(cam: Camera, scene: MeshScene, pts: NDArray[np.float64]) -> NDArray[np.uint16]:
    """(N,) bit d set when this camera counts for probe normal d at the cell (14 bits)."""
    s = seen_with_directions([cam], scene, pts)
    f = facing(s.to_camera, NORMALS, MAX_INCIDENCE_DEG)[0]  # (D, N)
    w = (np.uint16(1) << np.arange(len(NORMALS), dtype=np.uint16))[:, None]
    return (f.astype(np.uint16) * w).sum(0, dtype=np.uint16) | np.where(
        s.seen[0], 1 << 15, 0
    ).astype(np.uint16)


def unpack(bits: NDArray[np.uint16]) -> tuple[NDArray[np.uint8], NDArray[np.uint8]]:
    """(..., N) bits to (..., D, N) probe indicators and (..., N) volume-seen indicator."""
    d = np.arange(len(NORMALS), dtype=np.uint16)
    probes = ((bits[..., None, :] >> d[:, None]) & 1).astype(np.uint8)
    return probes, ((bits >> 15) & 1).astype(np.uint8)


@dataclass(frozen=True)
class MultiView:
    """Oriented coverage of one installation on the search grid."""

    counts: NDArray[np.uint8]
    """(D, N) cameras counting for probe normal d at in-volume cell n."""
    probe_mask: NDArray[np.uint32]
    """(D, N) bitmask of those cameras (bit k = installation camera k)."""
    volume_views: NDArray[np.uint8]
    """(N,) cameras that see the cell at all."""
    in_frame: NDArray[np.uint8]
    """(N,) cameras that have the cell in frame, seen or blocked."""
    blocker_part: NDArray[np.int64]
    """(C, N) map part index blocking camera c at cell n, or -1."""
    points: NDArray[np.float64]
    node_index: NDArray[np.int64]
    """Flat index of each in-volume cell in the full grid (x-major, then y, then z)."""
    grid: dict[str, Any]
    """origin_m, pitch_m, shape of the full grid, as in coverage.json."""
    stats: dict[str, Any]


def _pct(m: NDArray[np.bool_]) -> float:
    return round(100 * float(m.mean()), 2) if m.size else 0.0


def multiview(
    cameras: Sequence[Camera], scene: MeshScene, labels: NDArray[np.int64], pitch_m: float = 1.0
) -> MultiView:
    """Oriented probe counts plus volume views and blocking parts per camera."""
    pts, idx, vol = search_cells(scene, pitch_m)
    grid = {
        "origin_m": [float(a[0]) for a in vol.axes],
        "pitch_m": pitch_m,
        "shape": list(vol.shape),
    }
    s = seen_with_directions(cameras, scene, pts)
    f = facing(s.to_camera, NORMALS, MAX_INCIDENCE_DEG)  # (C, D, N)
    counts = f.sum(0).astype(np.uint8)
    blocker = np.full((len(cameras), len(pts)), -1, np.int64)
    in_frame = np.zeros(len(pts), np.uint8)
    for k, cam in enumerate(cameras):
        ob = observe(cam, scene, pts)
        b = ob.status == BLOCKED
        blocker[k, b] = labels[np.maximum(ob.blocker_primitive[b], 0)]
        in_frame += (b | s.seen[k]).astype(np.uint8)
    vv = s.seen.sum(0).astype(np.uint8)
    stats = report(counts, vv, pts)
    stats["objective"] = round(float(objective(counts, vv)), 5)
    return MultiView(counts, bitmask(f), vv, in_frame, blocker, pts, idx, grid, stats)


def report(
    counts: NDArray[np.uint8], vv: NDArray[np.uint8], pts: NDArray[np.float64]
) -> dict[str, Any]:
    """Shares of probes with >= k views, by normal class and height band."""
    low = pts[:, 2] <= OBJECT_ZONE_Z_M
    out: dict[str, Any] = {
        "denominator": "in-volume cells of the empty hangar x 14 probe normals",
        "max_incidence_deg": MAX_INCIDENCE_DEG,
        "cells": len(pts),
        "volume_ge1_pct": _pct(vv >= 1),
        "volume_ge3_pct": _pct(vv >= 3),
        "probe_ge1_pct": _pct(counts >= 1),
        "probe_ge2_pct": _pct(counts >= 2),
        "probe_ge3_pct": _pct(counts >= 3),
    }
    for c, name in NORMAL_CLASS.items():
        m = np.equal(CLASS, c)
        for k in (1, 2, 3):
            out[f"{name}_ge{k}_pct"] = _pct(counts[m] >= k)
            out[f"{name}_ge{k}_z_le_{OBJECT_ZONE_Z_M:g}m_pct"] = _pct(counts[m][:, low] >= k)
    return out
