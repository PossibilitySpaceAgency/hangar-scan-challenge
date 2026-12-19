"""Generate arch/roi.html: cost per scan of the ground-drone system vs today's scanning process.

Inputs: agents/plan/roi.toml (sourced assumption ranges and the object list), README.md
§ Results (our cycle time and coverage per object) and the `ground-drone` BOM (capital cost
range). The page holds the data inline and does the arithmetic in the browser, so the
sliders work from a checkout, a clean export or the lab server.

    python tools/roi.py           write arch/roi.html
    python tools/roi.py --check   fail if arch/roi.html is stale or the inputs are invalid
"""

from __future__ import annotations

import argparse
import json
import sys
import tomllib
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))

from system_map import plain, results_rows, section, table  # noqa: E402  (sibling tool, stdlib only)

SOURCE = "agents/plan/roi.toml"
CROSS = "agents/research/joint-runs/README.md"
CROSS_HEADING = "Cloud cross-check on the freeze pin c436e50 (12/18, OL)"
TEMPLATE = "tools/roi.html"
OUTPUT = "arch/roi.html"
BASES = {"source", "derived", "assumption"}


def bom_range(assembly: str) -> dict[str, float]:
    """Point, low and high total of an assembly's BOM in USD."""
    from hangar.catalog.assembly import load_assembly
    from hangar.catalog.bom import build_bom

    total = build_bom(load_assembly(assembly))["total_usd"]
    return {
        "point": round(total["point"]),
        "low": round(total["low"]),
        "high": round(total["high"]),
    }


def validate(cfg: dict[str, Any], results: list[dict[str, Any]]) -> list[str]:
    """Every problem with the assumption file, as readable lines."""
    errors: list[str] = []
    seen: set[str] = set()
    for p in cfg.get("param", []):
        pid = p.get("id", "?")
        if pid in seen:
            errors.append(f"param {pid}: duplicate id")
        seen.add(pid)
        if p.get("basis") not in BASES:
            errors.append(f"param {pid}: basis must be one of {sorted(BASES)}")
        if p.get("basis") in ("source", "derived") and not p.get("src"):
            errors.append(f"param {pid}: basis {p.get('basis')} needs src")
        if not p.get("note"):
            errors.append(f"param {pid}: needs a note")
        if not p.get("from_bom") and not p.get("low", 0) <= p.get("point", -1) <= p.get("high", -2):
            errors.append(f"param {pid}: needs low <= point <= high")
    for o in cfg.get("object", []):
        lo, pt, hi = o.get("field_h", [0, -1, -2])
        if not lo <= pt <= hi:
            errors.append(f"object {o.get('id')}: field_h must be [low, point, high]")
        if match(o, results) is None:
            errors.append(
                f"object {o.get('id')}: no README § Results or cross-check row starts with {o.get('result')!r}"
            )
    return errors


def cross_rows(root: Path) -> list[dict[str, Any]]:
    """Placement-a rows of the frozen-code cross-check (development objects not in README)."""

    def num(cell: str) -> float | None:
        head = plain(cell).split()
        try:
            return float(head[0]) if head else None
        except ValueError:
            return None

    rows = table(section((root / CROSS).read_text(encoding="utf-8"), CROSS_HEADING))
    return [
        {
            "object": plain(r.get("Object", "")),
            "c3": num(r.get("3 mm", "")),
            "c100": num(r.get("100 mm", "")),
            "minutes": num(r.get("Scan time", "")),
        }
        for r in rows
        if plain(r.get("Placement", "")) == "a"
    ]


def match(obj: dict[str, Any], results: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The README results row for an object, by case-insensitive prefix."""
    key = str(obj.get("result", "")).lower()
    return next((r for r in results if r["object"].lower().startswith(key)), None)


def page_data(root: Path) -> tuple[list[str], dict[str, Any]]:
    """The inline data for the page, and any validation errors."""
    cfg = tomllib.loads((root / SOURCE).read_text(encoding="utf-8"))
    results = results_rows((root / "README.md").read_text(encoding="utf-8")) + cross_rows(root)
    errors = validate(cfg, results)
    if errors:
        return errors, {}
    bom = bom_range(cfg["assembly"])
    for p in cfg["param"]:
        if p.get("from_bom"):
            p.update(bom)
    objects = []
    for o in cfg["object"]:
        r = match(o, results) or {}
        objects.append({**o, "run_min": r.get("minutes"), "c3": r.get("c3"), "c100": r.get("c100")})
    data = {k: cfg[k] for k in ("schema", "title", "as_of", "assembly", "currency", "story")}
    data |= {
        "process": {k: cfg[k] for k in ("baseline", "outsourced", "ours")},
        "params": cfg["param"],
        "objects": objects,
        "bom": bom,
    }
    return [], data


def render(root: Path, data: dict[str, Any]) -> str:
    """The template with the data inlined."""
    template = (root / TEMPLATE).read_text(encoding="utf-8")
    blob = json.dumps(data, indent=1, ensure_ascii=False).replace("</", "<\\/")
    return template.replace("/*__ROI_DATA__*/null", blob)


def main(argv: list[str] | None = None, root: Path = REPO_ROOT) -> int:
    parser = argparse.ArgumentParser(description="Generate arch/roi.html")
    parser.add_argument("--check", action="store_true", help="fail if the output is stale")
    args = parser.parse_args(argv)
    errors, data = page_data(root)
    if errors:
        print("\n".join(f"{SOURCE}: {e}" for e in errors), file=sys.stderr)
        return 1
    text = render(root, data)
    out = root / OUTPUT
    if args.check:
        if not out.exists() or out.read_text(encoding="utf-8") != text:
            print(f"{OUTPUT} is stale: run python tools/roi.py", file=sys.stderr)
            return 1
        return 0
    out.write_text(text, encoding="utf-8")
    print(f"wrote {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
