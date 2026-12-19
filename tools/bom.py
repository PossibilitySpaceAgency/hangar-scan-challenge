#!/usr/bin/env python3
"""Generate the BOM, sensor config and compliance report for one or more assemblies.

    python tools/bom.py drone-photogrammetry          # -> runs/bom/drone-photogrammetry/
    python tools/bom.py --all [--out runs/bom] [--no-pdf]

Writes bom.json, bom.csv, bom.pdf, sensor-config.json and compliance.json per assembly, plus
runs/bom/index.json (one row per assembly) and runs/bom/catalog.json (every product) for the UI. Exit 1 if any
assembly's compliance status is "fail" (the research stage fails only on the sensor limit).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from hangar.catalog.assembly import list_assemblies, load_assembly
from hangar.catalog.bom import bom_csv, build_bom, compliance, sensor_config
from hangar.catalog.products import catalog_export, load_catalog

ROOT = Path(__file__).resolve().parent.parent


def write_one(name: str, out_root: Path, *, pdf: bool, catalog: dict) -> dict:
    """Write one assembly's files and return its index row."""
    asm = load_assembly(name, catalog)
    out = out_root / asm.id
    out.mkdir(parents=True, exist_ok=True)
    bom = build_bom(asm)
    comp = compliance(asm)
    (out / "bom.json").write_text(json.dumps(bom, indent=1))
    (out / "bom.csv").write_text(bom_csv(bom))
    (out / "sensor-config.json").write_text(json.dumps(sensor_config(asm), indent=1))
    (out / "compliance.json").write_text(json.dumps(comp, indent=1))
    if pdf:
        from hangar.catalog.bom_pdf import render_pdf

        render_pdf(bom, out / "bom.pdf")
    t = bom["total_usd"]
    n = bom["sensor_count"]
    warn = [c["id"] for c in comp["checks"] if c["status"] != "pass"]
    print(
        f"{asm.id:28s} ${t['point']:>10,.0f}  (${t['low']:,.0f}-${t['high']:,.0f})  "
        f"sensors {n['yes']:g}+{n['unclear']:g}?  unpriced {len(bom['unpriced_lines'])}  "
        f"{comp['status']}: {', '.join(warn)}  -> {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}"
    )
    return {
        "id": asm.id,
        "title": asm.title,
        "stage": asm.stage,
        "total_usd": t,
        "sensor_count": n,
        "line_count": bom["line_count"],
        "unpriced": len(bom["unpriced_lines"]),
        "compliance": comp["status"],
        "path": f"{asm.id}/",
    }


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("assemblies", nargs="*")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--out", default=str(ROOT / "runs/bom"))
    ap.add_argument("--no-pdf", action="store_true")
    args = ap.parse_args(argv)
    names = list_assemblies() if args.all or not args.assemblies else args.assemblies
    catalog = load_catalog()
    out = Path(args.out)
    results = [write_one(n, out, pdf=not args.no_pdf, catalog=catalog) for n in names]
    out.mkdir(parents=True, exist_ok=True)
    index = {"schema": "hsc.bom-index/1", "assemblies": results}
    (out / "index.json").write_text(json.dumps(index, indent=1))
    (out / "catalog.json").write_text(json.dumps(catalog_export(catalog), indent=1))
    return 1 if any(r["compliance"] == "fail" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
