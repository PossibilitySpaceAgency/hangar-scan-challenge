"""Per-point truth residuals vs reported sigma on fresh runs (Evaluation side, D25).

Checks calibrate.py's fitted SCALES on placements the fit never saw.

For each scan run folder: subsample the fused cloud, measure each point's distance to the true
surface (placed mesh, the Judge's object), and compare it with the fuser's predicted sigma per
platform. Robust scale is median(|e| / sigma) / 0.6745; within_3mm is the true share of points within 3 mm.

    uv run --locked python agents/research/run-report/residuals.py runs/cal/<id>[=cloud.ply] [...] > cal.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import open3d as o3d

from hangar.artifacts.run_report import load_cloud
from hangar.sim.cameras import Placement, place_object

ROOT = Path(__file__).resolve().parents[3]
SAMPLE = 1_000_000
GAUSS_MAD = 0.6745  # median |e| / sigma for a normal error


def truth_distance(run: Path, xyz: np.ndarray) -> np.ndarray:
    private = json.loads((run / "private/private.json").read_text())
    summary = json.loads((run / "summary.json").read_text())
    mesh = ROOT / ".local/objects" / summary["object"]
    p = private["placement"]
    verts, faces = place_object(mesh, Placement(**p))
    scene = o3d.t.geometry.RaycastingScene()
    tensor: Any = o3d.core.Tensor  # open3d stubs reject ndarray arguments
    scene.add_triangles(tensor(verts.astype(np.float32)), tensor(faces.astype(np.uint32)))
    return scene.compute_distance(tensor(xyz.astype(np.float32))).numpy() * 1000.0


def calibrate(run: Path, cloud_path: Path | None = None) -> dict:
    cloud = load_cloud(cloud_path or run / "public/result/cloud.ply")
    rng = np.random.default_rng(7)
    idx = np.sort(rng.choice(len(cloud), min(SAMPLE, len(cloud)), replace=False))
    pts = np.asarray(cloud[idx])
    xyz = np.stack([pts["x"], pts["y"], pts["z"]], 1)
    err = truth_distance(run, xyz)
    keep = err < 100.0  # the Judge's RMS also drops points beyond 100 mm
    out = {"run": run.name, "points": int(len(cloud)), "sampled": int(len(idx))}
    for k, name in ((0, "ground"), (1, "drone")):
        m = keep & (pts["platform"] == k)
        if m.sum() < 1000:
            continue
        e, s = err[m], pts["sigma_mm"][m].astype(np.float64)
        out[name] = {
            "n": int(m.sum()),
            "scale": round(float(np.median(e / s) / GAUSS_MAD), 4),
            "rms_err_mm": round(float(np.sqrt((e**2).mean())), 3),
            "rms_sigma_mm": round(float(np.sqrt((s**2).mean())), 3),
            "within_3mm": round(float((e <= 3).mean()), 4),
            "sigma_le_3mm": round(float((s <= 3).mean()), 4),
        }
    score = json.loads((run / "score.json").read_text())
    out["judge"] = {k: score.get(k) for k in ("coverage_3mm", "coverage_100mm", "rms_mm")}
    return out


if __name__ == "__main__":
    # RUN[=CLOUD]: a cloud kept outside runs/ (retention keeps one PLY under runs/)
    rows = [
        calibrate(Path(a.split("=")[0]), Path(a.split("=")[1]) if "=" in a else None)
        for a in sys.argv[1:]
    ]
    sys.stdout.write(json.dumps(rows, indent=1) + "\n")
