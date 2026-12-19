"""Run Sim -> System -> Judge for test cases (pass 1: fixed cameras -> envelope).

    uv run --locked python tools/run_case.py --all
    uv run --locked python tools/run_case.py --case b787 --placement a

Writes <case>/<placement>/ evidence and summary.json in a unique run directory. Firewall: System gets only the map, the installation and the
measurements; the object and private.json go to Sim and Judge only (E1).
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
import tomllib
from pathlib import Path
from typing import Any

from hangar.artifacts import Installation
from hangar.judge import score_envelope
from hangar.judge.exposure import model_coverage, save_exposure
from hangar.pipeline.managed import execute
from hangar.pipeline.run import _system, derived_seed
from hangar.pipeline.stages import ROOT
from hangar.runs import DEFAULT_SPACING_MM
from hangar.sim.cameras import Faults, Placement, capture, place_object
from hangar.site import load_map
from hangar.system.envelope import CarveParams

CASES = ROOT / "config/cases.toml"
DEFAULT_INSTALLATION = ROOT / "config/layouts/recommended.installation.json"


def _resolve(ref: str, inst: Installation) -> str:
    return inst.cameras[int(ref[1:])].id if ref.startswith("@") else ref


def _faults(spec: dict[str, Any], inst: Installation) -> Faults:
    return Faults(
        lost=tuple(_resolve(r, inst) for r in spec.get("lost", [])),
        drift_deg={_resolve(k, inst): (v[0], v[1]) for k, v in spec.get("drift_deg", {}).items()},
        capture_drift_deg={
            _resolve(k, inst): (v[0], v[1]) for k, v in spec.get("capture_drift_deg", {}).items()
        },
        missing_crane_telemetry=spec.get("missing_crane_telemetry", False),
        flip_rate=spec.get("flip_rate", 0.0),
        crane_capture_x_m=spec.get("crane_capture_x_m"),
    )


def run_one(
    case: dict[str, Any], placement: dict[str, Any], out: Path,
    faults: dict[str, Any], args: argparse.Namespace,
) -> dict[str, Any]:  # fmt: skip
    t0 = time.time()
    inst = Installation.load(args.installation)
    hangar = load_map()
    obj = None
    if case["mesh"]:
        p = Placement(placement.get("x", 0.0), placement.get("y", 0.0), placement.get("yaw", 0.0))
        obj = place_object(ROOT / case["mesh"], p)
    fl = _faults(faults, inst)
    meas = capture(
        inst,
        hangar,
        obj,
        downsample=args.downsample,
        faults=fl,
        seed=derived_seed(args.seed, "camera"),
    )
    with tempfile.TemporaryDirectory() as tmp:
        pub = Path(tmp)
        meas.save(pub)
        inst.save(pub / "installation.json")
        t1 = time.time()
        _system("envelope", pub, "unused", args.method)
        t2 = time.time()
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.exists():
            raise FileExistsError(out)
        shutil.move(str(pub), out)
    private = {
        "note": "Sim and Judge only. System never reads this file (E1).",
        "case": case["id"],
        "mesh": case["mesh"],
        "placement": placement,
        "faults": fl.to_dict(),
        "seed": args.seed,
        "downsample": args.downsample,
    }
    (out / "private.json").write_text(json.dumps(private, indent=1) + "\n")
    from hangar.artifacts import Envelope

    # Expand compact fixture annotations only after System has finished.
    labels = dict(case.get("thin_features", {}))
    for name, (first, stop) in case.get("thin_feature_ranges", {}).items():
        if obj is None or not 0 <= first < stop <= len(obj[1]) or name in labels:
            raise ValueError(f"invalid thin feature range for {name}")
        labels[name] = list(range(first, stop))
    score = score_envelope(
        Envelope.load(out),
        obj,
        seed=derived_seed(args.seed, "judge"),
        thin_features=labels,
        samples_path=out / "score.npz",
    )
    score["timing_s"] = {"sim": round(t1 - t0, 1), "system": round(t2 - t1, 1)}
    (out / "score.json").write_text(json.dumps(score, indent=1) + "\n")
    if obj is not None:  # model coverage by the cameras: truth, evaluation only
        save_exposure(out, *model_coverage(inst, hangar, obj))
    return score


def main() -> None:
    ap = argparse.ArgumentParser(description="Run Sim, System and Judge for test cases.")
    ap.add_argument("--case")
    ap.add_argument("--placement")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--faults", action="store_true", help="also run the [[fault]] entries")
    ap.add_argument("--installation", type=Path, default=DEFAULT_INSTALLATION)
    ap.add_argument("--downsample", type=int, default=8)
    ap.add_argument("--pitch", type=float, default=0.5)
    ap.add_argument("--min-support", type=int, default=CarveParams.min_support)
    ap.add_argument(
        "--min-contradictions", type=int, choices=(1, 2), default=CarveParams.min_contradictions
    )
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--held-out", action="store_true")
    args = ap.parse_args()
    args.stage = "fixed-tls"
    args.stage_config = None
    args.spacing_mm = DEFAULT_SPACING_MM
    args.method = {
        "carve": {
            "pitch_m": args.pitch,
            "min_support": args.min_support,
            "min_contradictions": args.min_contradictions,
        }
    }
    execute(args, _run)


def selected_jobs(args: argparse.Namespace) -> list[tuple[str, dict, dict, dict]]:
    if not args.installation.is_file():
        raise SystemExit(f"no installation at {args.installation}; run the design study first")
    spec = tomllib.loads(CASES.read_text())
    jobs = []
    for case in spec["case"]:
        if case["mesh"] and not (ROOT / case["mesh"]).is_file():
            sys.stderr.write(f"skip {case['id']}: missing mesh\n")
            continue
        if not args.all and case["id"] != args.case:
            continue
        for pl in case["placements"]:
            if pl.get("held_out") and not args.held_out:
                continue
            if args.placement and pl["name"] != args.placement:
                continue
            jobs.append((f"{case['id']}/{pl['name']}", case, pl, {}))
    if args.faults:
        by_id = {c["id"]: c for c in spec["case"]}
        for f in spec.get("fault", []):
            if "ts_offset_mm" in f:
                continue  # Acquisition fault, not a camera fault.
            case = by_id[f["case"]]
            pl = next(p for p in case["placements"] if p["name"] == f["placement"])
            if pl.get("held_out") and not args.held_out:
                continue
            jobs.append((f"fault-{f['id']}/{pl['name']}", case, pl, f))
    return jobs


def _run(args: argparse.Namespace) -> None:
    jobs = selected_jobs(args)
    if not jobs:
        raise SystemExit("no matching cases (held-out requires --held-out)")
    summary_path = args.out / "summary.json"
    summary = json.loads(summary_path.read_text()) if summary_path.is_file() else {}
    for key, case, pl, f in jobs:
        sys.stderr.write(f"run {key} ...\n")
        s = run_one(case, pl, args.out / key, f, args)
        summary[key] = {
            "held_out": pl.get("held_out", False),
            "installation": str(args.installation.relative_to(ROOT))
            if args.installation.is_relative_to(ROOT) else str(args.installation),
            "downsample": args.downsample,
            "pitch_m": args.pitch,
            "min_support": args.min_support,
            "min_contradictions": args.min_contradictions,
            **{k: s.get(k) for k in (
                "surface_retained", "candidate_precision", "candidate_to_surface_cells",
                "open_fraction", "regions", "regions_touching_object", "false_positive_m3",
                "checks", "timing_s", "recovery_reason",
            )},
            "volumes_m3": {k: round(v, 1) for k, v in s["volumes_m3"].items()},
        }  # fmt: skip
        sys.stdout.write(json.dumps(summary[key]) + "\n")
        args.out.mkdir(parents=True, exist_ok=True)
        summary_path.write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
