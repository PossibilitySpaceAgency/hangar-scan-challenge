"""Synthetic fixtures for UI development: schema-correct, not a design or a measurement.

Coverage here is a crude cone test with no occlusion. It exists to exercise the UI only.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from hangar.lab.demo_bom import write_bom

PITCH = 2.0
ORIGIN = (-39.0, -35.0, 1.0)
SHAPE = (40, 36, 16)
INTR = {
    "width_px": 2448,
    "height_px": 2048,
    "pixel_pitch_m": 3.45e-6,
    "focal_m": 6e-3,
    "cx_px": 1224.0,
    "cy_px": 1024.0,
}


def _pose(p: np.ndarray, target: np.ndarray) -> dict[str, Any]:
    f = target - p
    f /= np.linalg.norm(f)
    right = np.cross(f, [0, 0, 1.0])
    right /= np.linalg.norm(right)
    down = np.cross(f, right)
    r = np.stack([right, down, f], axis=1)
    return {"position": p.tolist(), "rotation": r.tolist()}


def _layouts() -> dict[str, list[tuple[np.ndarray, np.ndarray]]]:
    low = [
        (np.array([sx * 38.0, sy * 35.0, 2.5]), np.array([0.0, 0.0, 8.0]))
        for sx in (-1, 1)
        for sy in (-1, 1)
    ]
    roof = [
        (np.array([sx * 20.0, sy * 20.0, 26.7]), np.array([sx * 6.0, sy * 6.0, 0.0]))
        for sx in (-1, 1)
        for sy in (-1, 1)
    ]
    return {"demo-8": low + roof, "demo-4": low}


def _grid_centres() -> np.ndarray:
    ax = [ORIGIN[a] + PITCH * np.arange(SHAPE[a]) for a in range(3)]
    return np.stack(np.meshgrid(*ax, indexing="ij"), -1).reshape(-1, 3)


def _installation(name: str, cams: list[tuple[np.ndarray, np.ndarray]]) -> dict[str, Any]:
    return {
        "schema": "hsc.installation/1",
        "name": name,
        "cameras": [
            {
                "id": f"c{i + 1}",
                "product_id": "assumed:demo",
                "intrinsics": INTR,
                "pose": _pose(p, t),
                "mount": {"kind": "demo"},
            }
            for i, (p, t) in enumerate(cams)
        ],
        "crane_x_m": -12.0,
        "site_modifications": [],
        "bom": [],
        "provenance": {"note": "synthetic UI fixture"},
    }


def _coverage(inst: dict[str, Any]) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    c = _grid_centres()
    n = len(c)
    roof_z = 24.0 + 7.0 * (1 - np.abs(c[:, 1]) / 36.0)
    status = np.zeros(n, np.int8)
    status[c[:, 2] > roof_z] = 1
    status[(np.abs(c[:, 0] + 12) < 1.2) & (np.abs(c[:, 2] - 20.6) < 1.2)] = 2
    views = np.zeros(n, np.uint8)
    gsd = np.full(n, np.nan, np.float32)
    rays = []
    half = np.arctan(INTR["width_px"] * INTR["pixel_pitch_m"] / 2 / INTR["focal_m"])
    per = []
    for cam in inst["cameras"]:
        p = np.array(cam["pose"]["position"])
        fwd = np.array(cam["pose"]["rotation"])[:, 2]
        d = c - p
        dist = np.linalg.norm(d, axis=1)
        seen = (d @ fwd / dist > np.cos(half)) & (dist < 110) & (status == 0)
        views += seen
        g = dist * INTR["pixel_pitch_m"] / INTR["focal_m"] * 1000
        gsd = np.fmin(gsd, np.where(seen, g, np.nan).astype(np.float32))
        rays.append(np.where(seen[:, None], d / dist[:, None], 0))
        per.append({"id": cam["id"], "cells_seen": int(seen.sum())})
    ok = status == 0
    sep = np.zeros(n, bool)
    for a in range(len(rays)):
        for b in range(a + 1, len(rays)):
            both = (np.abs(rays[a]).sum(1) > 0) & (np.abs(rays[b]).sum(1) > 0)
            ang = np.degrees(np.arccos(np.clip((rays[a] * rays[b]).sum(1), -1, 1)))
            sep |= both & (ang >= 60)
    den = int(ok.sum())
    st = {f"frac_ge{k}": float((views[ok] >= k).sum() / den) for k in (1, 2, 3)}
    st.update(
        blind_cells=int((views[ok] == 0).sum()),
        gsd_median_mm=float(np.nanmedian(gsd[ok & (views > 0)])),
        sep60_frac=float(sep[ok].sum() / den),
    )
    meta = {
        "schema": "hsc.coverage/1",
        "installation": inst["name"],
        "synthetic": True,
        "grid": {"origin_m": list(ORIGIN), "pitch_m": PITCH, "shape": list(SHAPE)},
        "crane_x_m": -12.0,
        "denominator_cells": den,
        "min_views_required": 2,
        "stats": st,
        "per_camera": per,
        "blockers": [{"part": "crane_bridge", "cells": int((status == 2).sum())}],
    }
    return meta, {"status": status, "views": views, "gsd_mm": gsd, "sep60": sep}


def _envelope(cov_views: np.ndarray, status: np.ndarray, name: str) -> tuple[dict, dict]:
    c = _grid_centres()
    cls = np.where(status == 0, 1, 0).astype(np.int8)
    box = (np.abs(c[:, 0] + 5) < 14) & (np.abs(c[:, 1]) < 10) & (c[:, 2] < 8)
    cls[(status == 0) & box] = 2
    cls[(status == 0) & (cov_views < 2) & ~box] = 3
    cell = PITCH**3
    vol = {
        k: float((cls == i).sum()) * cell
        for i, k in enumerate(["excluded", "ruled_out", "candidate", "unresolved"])
    }
    meta = {
        "schema": "hsc.envelope/1",
        "installation": name,
        "synthetic": True,
        "grid": {"origin_m": list(ORIGIN), "pitch_m": PITCH, "shape": list(SHAPE)},
        "classes": {"0": "excluded", "1": "ruled_out", "2": "candidate", "3": "unresolved"},
        "volumes_m3": vol,
        "regions": [
            {
                "id": 1,
                "cells": int((cls == 2).sum()),
                "volume_m3": vol["candidate"],
                "bbox_min_m": [-19, -10, 0],
                "bbox_max_m": [9, 10, 8],
                "centroid_m": [-5, 0, 4],
                "mean_support": 3.2,
            }
        ],
        "method": {"name": "demo"},
        "recovery_reason": None,
    }
    arrs = {
        "cls": cls,
        "support": np.where(cls == 2, 3, 0).astype(np.uint8),
        "contradiction": np.where(cls == 1, 2, 0).astype(np.uint8),
        "views": cov_views,
    }
    return meta, arrs


def write_demo(root: Path) -> Path:
    """Write demo layouts and one case under root. Returns root."""
    root = Path(root)
    summary = {}
    first: tuple[str, np.ndarray, np.ndarray] | None = None
    for name, cams in _layouts().items():
        d = root / "design" / name
        d.mkdir(parents=True, exist_ok=True)
        inst = _installation(name, cams)
        (d / "installation.json").write_text(json.dumps(inst, indent=1))
        meta, arrs = _coverage(inst)
        (d / "coverage.json").write_text(json.dumps(meta, indent=1))
        np.savez_compressed(d / "coverage.npz", **arrs)  # pyright: ignore[reportArgumentType]
        summary[name] = {"frac_ge2": meta["stats"]["frac_ge2"], "cameras": len(cams)}
        if first is None:
            first = (name, arrs["views"], arrs["status"])
    (root / "design" / "summary.json").write_text(json.dumps(summary, indent=1))
    assert first is not None
    p = root / "cases" / "demo-787" / "A"
    p.mkdir(parents=True, exist_ok=True)
    meta, arrs = _envelope(first[1], first[2], first[0])
    (p / "envelope.json").write_text(json.dumps(meta, indent=1))
    np.savez_compressed(p / "envelope.npz", **arrs)  # pyright: ignore[reportArgumentType]
    rng = np.random.default_rng(0)
    masks = {f"c{i + 1}": (rng.random((48, 64)) < 0.05).astype(np.uint8) for i in range(8)}
    (p / "measurements.json").write_text(
        json.dumps(
            {
                "schema": "hsc.measurements/1",
                "installation": first[0],
                "downsample": 38,
                "cameras": sorted(masks),
                "meta": {},
            }
        )
    )
    np.savez_compressed(p / "measurements.npz", **masks)  # pyright: ignore[reportArgumentType]
    (p / "score.json").write_text(
        json.dumps(
            {
                "synthetic": True,
                "checks": {"S1": "pass", "E3": "fail", "E5": "pending"},
                "candidate_volume_m3": meta["volumes_m3"]["candidate"],
            }
        )
    )
    (root / "cases" / "summary.json").write_text(json.dumps({"demo-787/A": {"checks_failed": 1}}))
    write_bom(root / "bom")
    return root


if __name__ == "__main__":
    import sys

    print(write_demo(Path(sys.argv[1] if len(sys.argv) > 1 else "runs/ui-demo")))
