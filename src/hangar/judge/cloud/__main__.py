"""python -m hangar.judge.cloud OBJECT.stl CLOUD.ply [--out score.json]. Offline truth only."""

import argparse
import json
import sys
from pathlib import Path

from hangar.judge.cloud.coverage_map import add_ground_only, write_scored
from hangar.judge.cloud.score import SAMPLES, SEED, score_files_with_distances


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("object", type=Path, help="Placed object STL, world frame, metres")
    parser.add_argument("cloud", type=Path, help="Pipeline output PLY")
    parser.add_argument("--out", type=Path, help="Write score JSON here (default: stdout)")
    parser.add_argument("--samples", type=int, default=SAMPLES)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument(
        "--map", type=Path, help="Also write coverage-map.{npz,json} into this folder"
    )
    args = parser.parse_args(argv)
    result, dist, mesh = score_files_with_distances(
        args.object, args.cloud, samples=args.samples, seed=args.seed
    )
    if args.map:  # same draw as the score, so no second pass; a failed map never fails the score
        try:
            args.map.mkdir(parents=True, exist_ok=True)
            write_scored(args.map, mesh, result, dist, args.seed)
            add_ground_only(args.map, mesh, args.cloud, args.seed)
        except Exception as exc:  # noqa: BLE001 (the map is optional evidence)
            sys.stderr.write(f"coverage map not written: {exc!r}\n")
    text = json.dumps(result, indent=2) + "\n"
    if args.out:
        args.out.write_text(text)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
