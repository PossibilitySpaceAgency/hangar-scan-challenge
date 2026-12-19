"""Design study: mount check, empty-hangar coverage and crane sweep for frozen installations.

    uv run --locked python tools/design_study.py runs/kernel-catalog/*/installation.json \\
        --sweep best8_corners --recommend best8_corners

Writes runs/design/<layout>/{installation.json,mounts.json,coverage.*} and the multiview,
painted and occlusion files (hangar.design.reports), crane sweeps under
runs/design/<layout>/crane<x>/, and runs/design/summary.json. Map and catalog only (firewall).
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from hangar.artifacts import Installation
from hangar.design import coverage_map, mount_check
from hangar.design.reports import write_reports
from hangar.site import load_map

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runs/design"
CRANE_SWEEP_X_M = (-30.0, -12.0, 0.0, 12.0, 30.0)
MV_KEYS = ("probe_ge2_pct", "probe_ge3_pct", "up_ge2_z_le_12m_pct", "objective")
KEYS = ("views_ge3_pct", "cavity_views_ge3_pct", "sep60_pct", "gsd_p95_mm", "gsd_max_mm")


def main() -> None:
    ap = argparse.ArgumentParser(description="Mount check, coverage and crane sweep.")
    ap.add_argument("installations", nargs="+", type=Path)
    ap.add_argument("--pitch", type=float, default=1.0)
    ap.add_argument("--sweep", nargs="*", default=[], help="layout names to sweep the crane for")
    ap.add_argument("--recommend", help="layout name to freeze as runs/design/recommended")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    parked = load_map()
    summary_path = args.out / "summary.json"
    summary = json.loads(summary_path.read_text()) if summary_path.is_file() else {}
    for path in args.installations:
        inst = Installation.load(path)
        d = args.out / inst.name
        d.mkdir(parents=True, exist_ok=True)
        inst.save(d / "installation.json")
        mounts = mount_check(inst, parked)
        (d / "mounts.json").write_text(json.dumps(mounts, indent=1) + "\n")
        cov = coverage_map(inst, parked, args.pitch)
        cov.save(d)
        rep = write_reports(d, inst, parked, args.pitch)
        row = {
            "cameras": len(inst.cameras),
            "products": sorted({c.product_id for c in inst.cameras}),
            "crane_x_m": parked.crane_x_m,
            **{k: cov.stats[k] for k in KEYS},
            "mounts_failing": [m["camera"] for m in mounts if not m["ok"]],
            "blockers_top3": list(cov.blockers[:3]),
            "multiview": {k: rep["multiview"][k] for k in MV_KEYS},
            "hidden_by_hangar_pct": rep["occlusion"]["hidden_by_hangar_pct"],
            "floor_roof_views_ge2_pct": rep["painted"]["floor_roof_views_ge2_pct"],
        }
        if inst.name in args.sweep:
            row["crane_sweep"] = {}
            for x in CRANE_SWEEP_X_M:
                c = coverage_map(inst, parked.with_crane_at(x), args.pitch)
                c.save(d / f"crane{x:+.0f}")
                row["crane_sweep"][f"{x:+.0f}"] = {k: c.stats[k] for k in KEYS[:3]}
        summary[inst.name] = row
        print(inst.name, json.dumps(row), flush=True)
        args.out.mkdir(parents=True, exist_ok=True)
        summary_path.write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")
    if args.recommend:
        src = args.out / args.recommend
        dst = args.out / "recommended"
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns("crane*"))
        print("recommended ->", dst)


if __name__ == "__main__":
    main()
