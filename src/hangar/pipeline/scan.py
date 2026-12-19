"""Run one end-to-end scan locally: object STL -> envelope -> acquisition -> PLY -> Judge.

    uv run --locked python tools/run_scan.py OBJECT.stl --x 5 --y 5 --out runs/scan/NAME
    uv run --locked python tools/run_scan.py --suite --out runs/scan/suite   # config/cases.toml

See src/hangar/pipeline/README.md. Writes public/, private/, sim-log.json and summary.json.
"""

from __future__ import annotations

import argparse
import json
import sys
import tomllib
from dataclasses import replace
from pathlib import Path
from typing import Any

from hangar.pipeline.admission import check_installation
from hangar.pipeline.managed import execute
from hangar.pipeline.run import (
    DEFAULT_INSTALLATION,
    RunConfig,
    coverage_map,
    judge,
    pose_errors,
    run,
)
from hangar.pipeline.stages import ROOT, STAGES
from hangar.runs import DEFAULT_SPACING_MM, retention
from hangar.sim.cameras import Placement, place_object


def _brief(s: dict[str, Any]) -> dict[str, Any]:
    sc = s.get("score", {})
    keep = ("coverage_3mm", "coverage_100mm", "rms_mm", "points_used", "points")
    return {
        "object": s["object"],
        "score_error": s.get("score_error"),
        "drone_footprint_rms_mm": s.get("drone_footprint_rms_mm"),
        "points": s["points"],
        **{k: sc[k] for k in keep if k in sc},
        "scan_time_s": s["scan_time_s"]["total"],
        "collisions": len(s["collisions"]) if s["collisions"] is not None else None,
        "wall_s": round(sum(s["wall_s"].values()), 1),
    }


@retention.exclusive()
def rejudge(out: Path, samples: int | None) -> dict[str, Any]:
    """Judge an existing run again from its private truth (e.g. after a Judge change)."""
    priv = json.loads((out / "private/private.json").read_text())
    pl = priv["placement"]
    obj = place_object(priv["object"], Placement(pl["x_m"], pl["y_m"], pl["yaw_deg"], pl["z_m"]))
    s = {"score": judge(obj, out / "public/result/cloud.ply", samples, priv.get("seed", 7))}
    coverage_map(obj, out, out / "public/result/cloud.ply", samples, priv.get("seed", 7))
    s["pose_error"] = pose_errors(priv, out / "public")
    (out / "rejudge.json").write_text(json.dumps(s, indent=1) + "\n")
    return s


def main() -> None:
    ap = argparse.ArgumentParser(description="One local end-to-end scan run")
    ap.add_argument("object", type=Path, nargs="?", help="object STL; omit for an empty hangar")
    ap.add_argument("--out", type=Path)
    ap.add_argument(
        "--faults",
        action="store_true",
        help="suite: compare drone datum faults with and without anchors",
    )
    ap.add_argument("--held-out", action="store_true")
    ap.add_argument("--no-judge", "--skip-judge", action="store_true")
    ap.add_argument("--suite", action="store_true", help="every non-held-out case placement")
    ap.add_argument("--x", type=float, default=0.0)
    ap.add_argument("--y", type=float, default=0.0)
    ap.add_argument("--yaw", type=float, default=0.0)
    ap.add_argument("--stage", default="ground-drone", choices=sorted(STAGES))
    ap.add_argument("--stage-config", type=Path)
    ap.add_argument("--installation", type=Path, default=DEFAULT_INSTALLATION)
    ap.add_argument("--downsample", type=int, default=8)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument(
        "--spacing-mm",
        type=float,
        default=DEFAULT_SPACING_MM,
        help="plan: largest grid spacing at range",
    )
    ap.add_argument("--samples", type=int, help="Judge surface samples (default: its own)")
    ap.add_argument("--skip", nargs="*", default=[], help="suite: case ids to skip")
    ap.add_argument("--rejudge", action="store_true", help="only re-run the Judge on --out")
    a = ap.parse_args()
    if a.rejudge:
        if not a.out:
            ap.error("--rejudge requires --out")
        sys.stdout.write(json.dumps(rejudge(a.out, a.samples), indent=1) + "\n")
        return
    if not a.spacing_mm > 0:
        ap.error("spacing must be positive")
    a.stage_config = a.stage_config or STAGES[a.stage].default_config
    if a.stage == "ground":
        data = json.loads(a.stage_config.read_text())
        cfg = data.get("ground", {})
        if (
            data.get("schema") != "hsc.platforms/1"
            or cfg.get("platform") != "G1"
            or data.get("stations") != [{"product": "trimble-x9-premium"}]
            or type(cfg.get("max_stations")) is not int
            or not 1 <= cfg["max_stations"] <= 20
            or cfg.get("step_mrad") != 0.3
        ):
            ap.error("expected G1 with one X9, 0.3 mrad, and 1 to 20 stops")
    check_installation(a.installation, a.stage_config)
    if a.faults and (not a.suite or not STAGES[a.stage].ground):
        ap.error("--faults requires a ground + drone suite")
    a.method = {"datum_suite": True} if a.faults else {}
    with retention.exclusive():
        execute(a, _run)


def _run(a: argparse.Namespace) -> None:
    opts: dict[str, Any] = {}
    if a.spacing_mm:
        opts["plan"] = {"target_spacing_m": a.spacing_mm / 1000}
    cfg = RunConfig(
        a.stage, a.stage_config, a.installation, a.downsample, a.seed, opts, a.samples, a.no_judge
    )
    if not a.suite:
        s = run(a.object, Placement(a.x, a.y, a.yaw), a.out, cfg)
        sys.stdout.write(json.dumps(s, indent=1) + "\n")
        return
    results = {}
    spec = tomllib.loads((ROOT / "config/cases.toml").read_text())
    for case in spec["case"]:
        mesh = ROOT / case["mesh"] if case["mesh"] else None
        if case["id"] in a.skip or (mesh is not None and not mesh.is_file()):
            continue
        for pl in case["placements"]:
            if pl.get("held_out") and not a.held_out:
                continue
            key = f"{case['id']}/{pl['name']}"
            sys.stderr.write(f"run {key} ...\n")
            p = Placement(pl.get("x", 0.0), pl.get("y", 0.0), pl.get("yaw", 0.0))
            results[key] = _brief(run(mesh, p, a.out / key, cfg))
            if getattr(a, "faults", False):
                for fault in spec.get("fault", []):
                    if (
                        "ts_offset_mm" not in fault
                        or fault["case"] != case["id"]
                        or fault["placement"] != pl["name"]
                    ):
                        continue
                    for enabled in (False, True):
                        name = f"fault-{fault['id']}/{pl['name']}/anchor-{int(enabled)}"
                        trial = replace(
                            cfg,
                            ts_offset_mm=tuple(fault["ts_offset_mm"]),
                            options={**opts, "anchors": enabled},
                        )
                        results[name] = _brief(run(mesh, p, a.out / name, trial))
            sys.stdout.write(json.dumps(results[key]) + "\n")
            (a.out / "suite.json").write_text(json.dumps(results, indent=1) + "\n")

    if not results:
        raise SystemExit("no matching suite cases")


if __name__ == "__main__":
    main()
