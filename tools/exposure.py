"""Model coverage of a placed test object (truth, evaluation only); run_case.py writes the same.

    uv run --locked python tools/exposure.py --case b787 --placement a \\
        --installation config/layouts/recommended.installation.json --out runs/cases

Writes <out>/<case>/<placement>/exposure.{json,npz} (hsc.exposure/1); see hangar.judge.exposure.
"""

from __future__ import annotations

import argparse
import json
import tomllib
from pathlib import Path

from hangar.artifacts import Installation
from hangar.judge.exposure import model_coverage, save_exposure
from hangar.sim.cameras import Placement, place_object
from hangar.site import load_map

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--case", required=True)
    ap.add_argument("--placement", default="a")
    ap.add_argument(
        "--installation", type=Path, default=ROOT / "config/layouts/recommended.installation.json"
    )
    ap.add_argument("--out", type=Path, default=ROOT / "runs/cases")
    args = ap.parse_args()
    cases = tomllib.loads((ROOT / "config/cases.toml").read_text())["case"]
    case = next(c for c in cases if c["id"] == args.case)
    pl = next(p for p in case["placements"] if p["name"] == args.placement)
    p = Placement(pl.get("x", 0.0), pl.get("y", 0.0), pl.get("yaw", 0.0), pl.get("z", 0.0))
    obj = place_object(ROOT / case["mesh"], p)
    stats, arrays = model_coverage(Installation.load(args.installation), load_map(), obj)
    save_exposure(args.out / args.case / args.placement, stats, arrays)
    print(json.dumps({k: v for k, v in stats.items() if k != "per_camera_m2"}))


if __name__ == "__main__":
    main()
