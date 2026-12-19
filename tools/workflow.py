#!/usr/bin/env python3
"""Load and validate the workflow outline, agents/plan/workflow.csv.

The CSV is the single source of truth for the workflow tree (superstage >
substage > section > component), the requirements each node carries, and how
they trace to the challenge objectives at the top of the same sheet. Corey
edits it in Numbers or Excel; tools/system_map.py renders it as the Plan view
and Claude builds the UI's stage strip, left tabs and right panels from it.

Checks: unique ids, known levels, a parent of the right level for each level,
integer order, known UI placement, status and priority; every superstage,
substage and section has an FR; every FR traces to at least one objective;
every objective (except status n/a) is traced by some row; every module named
exists, and every module in the system map is named by some row.

    python tools/workflow.py     validate and print a summary
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = "agents/plan/workflow.csv"
COLUMNS = (
    "id",
    "parent",
    "level",
    "order",
    "name",
    "purpose",
    "ui",
    "outputs",
    "fr",
    "traces",
    "modules",
    "status",
    "priority",
    "notes",
    "action",
    "scope",
    "needs",
    "verify",
)
# level -> the levels its parent may have ("" = no parent).
PARENTS = {
    "goal": {""},
    "group": {"goal"},
    "objective": {"group"},
    "superstage": {""},
    "substage": {"superstage"},
    "section": {"superstage", "substage"},
    "component": {"section", "component"},
}
OBJECTIVE_LEVELS = {"goal", "group", "objective"}
NEEDS_FR = {"superstage", "substage", "section"}
UI_PLACES = {
    "topbar": "Big-picture workflow strip and global controls",
    "left-tab": "Substage tab at the top of the left panel",
    "left-section": "Collapsible controls group in the left panel, top-down in flow order",
    "right-panel": "Outputs and data in the right panel, ordered by importance",
    "canvas": "3D canvas or its floating toolbar",
    "bottom-dock": "Sim dock and playback timeline (the only place the object exists)",
    "none": "No UI of its own",
}
WORK_STATUS = {"planned", "experimental", "stable", "deprecated"}
OBJECTIVE_STATUS = {"open", "met", "n/a"}
PRIORITIES = {"P0", "P1", "P2", "P3"}


ACTIONS = set(
    [
        "navigate",
        "inspect",
        "configure",
        "start",
        "freeze",
        "internal",
        "download",
        "generate",
        "verify",
    ]
)
SCOPES = set(
    [
        "view",
        "design",
        "run",
        "local",
        "sim",
        "lab",
        "shared",
        "system",
        "judge",
        "suite",
        "release",
    ]
)
INPUTS = set(
    [
        "assembly",
        "assumptions",
        "catalog",
        "catalogSnapshot",
        "cloud",
        "cloudScore",
        "contacts",
        "coverage",
        "criteria",
        "digest",
        "envelope",
        "envelopeScore",
        "estimate",
        "evidence",
        "exposure",
        "geometry",
        "grid",
        "installation",
        "map",
        "measurements",
        "method",
        "package",
        "plan",
        "poses",
        "pricedSnapshot",
        "provenance",
        "revision",
        "scanPlan",
        "scenario",
        "studies",
        "suite",
        "timeline",
        "timing",
    ]
)
SYSTEM_INPUTS = set(
    [
        "installation",
        "measurements",
        "envelope",
        "scanPlan",
        "poses",
        "cloud",
        "estimate",
        "provenance",
    ]
)
DESIGN_INPUTS = set(
    ["assembly", "assumptions", "catalog", "coverage", "grid", "map", "method", "studies"]
)


def split(cell: str) -> list[str]:
    """Split a semicolon list cell."""
    return [part.strip() for part in cell.split(";") if part.strip()]


def load(path: Path) -> tuple[list[dict[str, str]], list[str]]:
    """Read the CSV (UTF-8, with or without a BOM). Return rows and header errors."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
        rows = [
            {c: (row.get(c) or "").strip() for c in COLUMNS}
            for row in reader
            if any((v or "").strip() for v in row.values() if isinstance(v, str))
        ]
    return rows, [f"missing column {c!r}" for c in missing]


def _definition_errors(row: dict[str, str]) -> list[str]:
    rid, level = row["id"], row["level"]
    errors = []
    if level not in OBJECTIVE_LEVELS:
        if row["action"] not in ACTIONS or row["scope"] not in SCOPES:
            errors.append(f"{rid}: invalid action or scope")
        needs = set(split(row["needs"]))
        allowed = {"system": SYSTEM_INPUTS, "design": DESIGN_INPUTS}.get(row["scope"], INPUTS)
        if not needs or needs - allowed:
            errors.append(
                f"{rid}: missing or forbidden input for {row['scope']}: {sorted(needs - allowed)}"
            )
        if not row["verify"] or not row["outputs"] or not row["modules"]:
            errors.append(f"{rid}: require verification, outputs and modules")
    return errors


def _row_errors(row: dict[str, str], levels: dict[str, str]) -> list[str]:
    """Field checks for one row."""
    rid, level = row["id"], row["level"]
    errors = []
    if level not in PARENTS:
        return [f"{rid}: unknown level {level!r} (use {', '.join(PARENTS)})"]
    parent_level = levels.get(row["parent"], "?") if row["parent"] else ""
    if parent_level not in PARENTS[level]:
        errors.append(
            f"{rid}: parent {row['parent']!r} must be a {' or '.join(sorted(PARENTS[level])) or 'blank'}"
        )
    if not row["order"].lstrip("-").isdigit():
        errors.append(f"{rid}: order {row['order']!r} is not a whole number")
    if row["ui"] not in UI_PLACES:
        errors.append(f"{rid}: ui {row['ui']!r} not one of {', '.join(UI_PLACES)}")
    statuses = OBJECTIVE_STATUS if level in OBJECTIVE_LEVELS else WORK_STATUS
    if row["status"] not in statuses:
        errors.append(f"{rid}: status {row['status']!r} not one of {', '.join(sorted(statuses))}")
    if row["priority"] not in PRIORITIES:
        errors.append(f"{rid}: priority {row['priority']!r} not one of P0-P3")
    errors += _definition_errors(row)
    if level in NEEDS_FR | {"component"} and not row["fr"]:
        errors.append(f"{rid}: a {level} needs an FR (a placeholder is fine)")
    if row["fr"] and not row["traces"]:
        errors.append(f"{rid}: FR is not traced to any objective")
    return errors


def _link_errors(rows: list[dict[str, str]], modules: set[str] | None) -> list[str]:
    """Trace and module references, both directions."""
    errors = []
    objectives = {r["id"] for r in rows if r["level"] == "objective"}
    traced: set[str] = set()
    named: set[str] = set()
    for row in rows:
        for ref in split(row["traces"]):
            traced.add(ref)
            if ref not in objectives:
                errors.append(f"{row['id']}: traces {ref!r}, which is not an objective row")
        for mod in split(row["modules"]):
            named.add(mod)
            if modules is not None and mod not in modules:
                errors.append(f"{row['id']}: module {mod!r} is not in the system map")
    errors += [
        f"{r['id']}: objective is traced by no row (or set its status to n/a)"
        for r in rows
        if r["level"] == "objective" and r["status"] != "n/a" and r["id"] not in traced
    ]
    if modules is not None:
        errors += [f"module {m!r} is named by no workflow row" for m in sorted(modules - named)]
    return errors


def validate(rows: list[dict[str, str]], modules: set[str] | None = None) -> list[str]:
    """Return every error in the sheet; `modules` enables the module cross-check."""
    errors = []
    levels: dict[str, str] = {}
    for row in rows:
        if not row["id"] or " " in row["id"]:
            errors.append(f"row {row['name']!r}: id must be non-empty with no spaces")
        elif row["id"] in levels:
            errors.append(f"{row['id']}: duplicate id")
        levels[row["id"]] = row["level"]
    for row in rows:
        errors += _row_errors(row, levels)
    return errors + _link_errors(rows, modules)


def tree(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Rows in display order (depth first, by order then sheet position) with depth and lists."""
    kids: dict[str, list[dict[str, str]]] = {}
    for pos, row in enumerate(rows):
        kids.setdefault(row["parent"], []).append({**row, "_pos": str(pos)})
    out: list[dict[str, Any]] = []

    def walk(parent: str, depth: int) -> None:
        children = sorted(
            kids.get(parent, []), key=lambda r: (int(r["order"] or 0), int(r["_pos"]))
        )
        for row in children:
            item: dict[str, Any] = {k: v for k, v in row.items() if k != "_pos"}
            item.update(
                needs=split(row["needs"]),
                depth=depth,
                traces=split(row["traces"]),
                modules=split(row["modules"]),
            )
            out.append(item)
            walk(row["id"], depth + 1)

    walk("", 0)
    return out


def plan_data(root: Path, modules: set[str] | None) -> tuple[list[str], dict[str, Any]]:
    """Load, validate and shape the sheet for the system map JSON."""
    path = root / CSV_PATH
    if not path.is_file():
        return [f"{CSV_PATH}: missing"], {}
    rows, errors = load(path)
    if errors:
        return [f"{CSV_PATH}: {e}" for e in errors], {}
    errors = [f"{CSV_PATH}: {e}" for e in validate(rows, modules)]
    if errors:
        return errors, {}
    data = {"source": CSV_PATH, "ui": UI_PLACES, "rows": tree(rows)}
    return errors, data


def _module_ids(root: Path) -> set[str] | None:
    """Module ids from the generated system map, if present (unmapped folders excluded)."""
    path = root / "arch" / "system-map.json"
    if not path.is_file():
        return None
    mods = json.loads(path.read_text(encoding="utf-8"))["modules"]
    return {m["id"] for m in mods if m["status"] != "unmapped"}


def main(root: Path = REPO_ROOT) -> int:
    """Validate the sheet and print a short summary."""
    errors, data = plan_data(root, _module_ids(root))
    for error in errors:
        print(f"error: {error}", file=sys.stderr)
    if errors:
        print(f"workflow: {len(errors)} error(s)", file=sys.stderr)
        return 1
    count: dict[str, int] = {}
    for row in data["rows"]:
        count[row["level"]] = count.get(row["level"], 0) + 1
    print("workflow: ok · " + " · ".join(f"{n} {lv}" for lv, n in count.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
