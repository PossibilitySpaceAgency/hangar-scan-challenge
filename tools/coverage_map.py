"""Where a scan missed the object: python tools/coverage_map.py RUN [RUN ...].

Evaluation side (D25): reads the run's private truth (placed object), draws the Judge's own
surface samples (same seed, so the numbers match score.json) and writes beside score.json:

- coverage-map.npz: xyz (float32, m) and dist_mm (float32) for a subsample of the Judge's
  surface samples, for the Score heatmap;
- coverage-map.json: totals and the 20 largest missed regions (cubic bins about a twelfth of
  the object's diagonal, of samples farther than 3 mm from any scan point) with centroid, bbox,
  area and which way the missed surface faces.

RUN is a scan run folder (runs/scan/NAME or runs/r/ID/scan). Takes about as long as the Judge.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import trimesh

from hangar.judge.cloud.coverage_map import write
from hangar.judge.cloud.score import SAMPLES
from hangar.pipeline.run import derived_seed
from hangar.sim.cameras import Placement, place_object


def run(folder: Path) -> dict[str, Any]:
    priv = json.loads((folder / "private/private.json").read_text())
    pl = priv["placement"]
    verts, faces = place_object(
        priv["object"], Placement(pl["x_m"], pl["y_m"], pl["yaw_deg"], pl["z_m"])
    )
    mesh = trimesh.Trimesh(verts, faces, process=False)
    seed = derived_seed(priv.get("seed", 7), "judge")
    score = folder / "score.json"
    samples = json.loads(score.read_text())["sampling"]["samples"] if score.is_file() else SAMPLES
    return write(folder, mesh, folder / "public/result/cloud.ply", seed, samples)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("runs", type=Path, nargs="+")
    for folder in ap.parse_args().runs:
        s = run(folder)
        sys.stdout.write(
            f"{folder}: {100 * s['coverage_3mm']:.1f} % within 3 mm, "
            f"{s['missed_m2']:.1f} m2 missed in {len(s['regions'])} regions\n"
        )


if __name__ == "__main__":
    main()
