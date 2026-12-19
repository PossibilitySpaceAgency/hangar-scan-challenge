"""Write the multi-view, painted-surface and occlusion files for one installation.

    runs/design/<layout>/multiview.{json,npz}   hsc.multiview/1   oriented probe counts per cell
    runs/design/<layout>/painted.{json,npz}     hsc.painted/1     map surface samples + camera bits
    runs/design/<layout>/occlusion.json         hsc.occlusion/1   hangar occlusion, whole volume

Arrays in multiview.npz are full-grid (same order and shape as coverage.npz), -1 or 0 outside
the search volume. Bitmasks are uint32 with bit k = installation camera k (installation order).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from hangar.artifacts import Installation
from hangar.design.exposure import CELL_CLASS, occlusion, painted_surfaces
from hangar.design.multiview import CLASS, NORMAL_NAMES, NORMALS, multiview
from hangar.kernel.coverage.oriented import MAX_INCIDENCE_DEG, NORMAL_CLASS
from hangar.site import PARTS, HangarMap


def _full(n: int, idx: np.ndarray, values: np.ndarray, fill: int, dtype: Any) -> np.ndarray:
    out = np.full(values.shape[:-1] + (n,), fill, dtype)
    out[..., idx] = values
    return out


def write_reports(
    directory: str | Path, installation: Installation, hangar: HangarMap, pitch_m: float = 1.0
) -> dict[str, Any]:
    """Compute and save all three; returns their headline stats."""
    d = Path(directory)
    d.mkdir(parents=True, exist_ok=True)
    ids = [c.id for c in installation.cameras]
    mv = multiview(installation.kernel_cameras(), hangar.scene(), hangar.labels, pitch_m)
    occ, cls, main = occlusion(mv)
    n = int(np.prod(mv.grid["shape"]))
    idx = mv.node_index
    up = NORMAL_NAMES.index("up")
    common = {"installation": installation.name, "cameras": ids, "parts": list(PARTS)}
    (d / "multiview.json").write_text(json.dumps({
        "schema": "hsc.multiview/1", **common, "grid": mv.grid,
        "normals": NORMALS.round(4).tolist(), "normal_names": list(NORMAL_NAMES),
        "normal_class": [NORMAL_CLASS[int(c)] for c in CLASS], "max_incidence_deg": MAX_INCIDENCE_DEG,
        "cell_class": CELL_CLASS, "stats": mv.stats,
        "arrays": {
            "probe_views": "uint8 (14, nodes): cameras counting for each probe normal",
            "min_probe_views": "uint8 (nodes): worst normal; 0 outside the volume",
            "up_views": "uint8 (nodes): cameras counting for the up normal (top-down views)",
            "camera_mask": "uint32 (nodes): cameras that see the cell at all",
            "up_mask": "uint32 (nodes): cameras counting for the up normal",
            "cell_class": "int8 (nodes): 0 seen, 1 hidden by hangar, 2 out of frame, -1 outside",
            "lost_views": "uint8 (nodes): cameras with the cell in frame but blocked by the map",
            "main_blocker": "int8 (nodes): part index blocking the most cameras, -1 none",
        },
    }, indent=1) + "\n")  # fmt: skip
    np.savez_compressed(
        d / "multiview.npz",
        probe_views=_full(n, idx, mv.counts, 0, np.uint8),
        min_probe_views=_full(n, idx, mv.counts.min(0), 0, np.uint8),
        up_views=_full(n, idx, mv.counts[up], 0, np.uint8),
        camera_mask=_full(n, idx, _volume_mask(mv), 0, np.uint32),
        up_mask=_full(n, idx, mv.probe_mask[up], 0, np.uint32),
        cell_class=_full(n, idx, cls, -1, np.int8),
        lost_views=_full(n, idx, (mv.in_frame - mv.volume_views).astype(np.uint8), 0, np.uint8),
        main_blocker=_full(n, idx, main.astype(np.int8), -1, np.int8),
    )
    (d / "occlusion.json").write_text(
        json.dumps({"schema": "hsc.occlusion/1", **common, "whole_volume": occ}, indent=1) + "\n"
    )
    pt = painted_surfaces(installation, hangar)
    (d / "painted.json").write_text(json.dumps({
        "schema": "hsc.painted/1", **common, "stats": pt.stats,
        "arrays": {
            "points": "float32 (N, 3) m, interior map surface samples",
            "normals": "float32 (N, 3) face normal (winding unreliable; samples are two-sided)",
            "part": "int8 (N) index into parts", "area_m2": "float32 (N) area each sample stands for",
            "mask": "uint32 (N) bit k = camera k paints it", "views": "uint8 (N) popcount of mask",
        },
    }, indent=1) + "\n")  # fmt: skip
    np.savez_compressed(
        d / "painted.npz", points=pt.points, normals=pt.normals, part=pt.part,
        area_m2=pt.area_m2, mask=pt.mask, views=pt.views,
    )  # fmt: skip
    return {"multiview": mv.stats, "occlusion": occ, "painted": pt.stats}


def _volume_mask(mv: Any) -> np.ndarray:
    """Cameras that see the cell: the 14 probe normals are at most ~35 deg from any direction,
    inside the 75 deg limit, so the union of the probe masks is exactly the seen set."""
    return np.bitwise_or.reduce(mv.probe_mask, axis=0).astype(np.uint32)
