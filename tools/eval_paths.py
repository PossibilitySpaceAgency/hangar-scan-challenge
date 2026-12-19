"""Grade the robot paths of scan runs (Evaluation side: reads truth, D25).

    tools/eval_paths.py runs/scan/X [runs/scan/Y ...] [--samples N] [--out report.md]

Each run folder needs motion.json and summary.json (object + placement); with public/result/
cloud.ply present it also scores each platform's marginal 3 mm gain. A committed summary folder
(agents/research/joint-runs/<case>) works too, with --object for the STL and no cloud. Writes
path_eval.json into each run folder and prints a markdown report (or writes it to --out).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import trimesh

from hangar.judge.cloud import read_ply
from hangar.judge.paths import Limits, evaluate, markdown
from hangar.sim.cameras.capture import Placement, place_object

ROOT = Path(__file__).resolve().parents[1]


def _object(run: Path, override: str | None) -> trimesh.Trimesh:
    summary = json.loads((run / "summary.json").read_text())
    rel = override or summary["object"]
    path = Path(rel)
    if not path.is_file():
        path = ROOT / ".local/objects" / rel
    pl = summary["placement"]
    v, t = place_object(path, Placement(pl["x_m"], pl["y_m"], pl["yaw_deg"], pl.get("z_m", 0.0)))
    return trimesh.Trimesh(v, t, process=False)


def _cloud(run: Path) -> tuple[np.ndarray, np.ndarray] | None:
    ply = run / "public/result/cloud.ply"
    if not ply.is_file():
        return None
    c = read_ply(ply)
    if "platform" not in c.extra:
        return None
    return c.xyz, np.asarray(c.extra["platform"], np.int64)


def main() -> None:
    ap = argparse.ArgumentParser(description="Grade the robot paths of scan runs")
    ap.add_argument("runs", nargs="+", type=Path)
    ap.add_argument("--object", help="object STL (default: summary.json's object)")
    ap.add_argument("--samples", type=int, default=20_000)
    ap.add_argument("--standoff", type=float, default=1.252, help="drone nominal standoff, m")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    parts = []
    for run in a.runs:
        motion = json.loads((run / "motion.json").read_text())
        lim = Limits(samples=a.samples, drone_standoff_m=a.standoff)
        r = evaluate(motion, _object(run, a.object), _cloud(run), lim)
        (run / "path_eval.json").write_text(json.dumps(r, indent=1) + "\n")
        parts.append(markdown(r, str(run)))
    text = "\n".join(parts)
    if a.out:
        a.out.write_text(text)
    print(text)


if __name__ == "__main__":
    main()
