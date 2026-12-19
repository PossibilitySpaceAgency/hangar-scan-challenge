#!/usr/bin/env python3
"""Validate the reviewer registry and report each reviewer's last run (RS11).

A reviewer is a rubric (review/<name>/README.md), an agent wrapper
(.claude/agents/<name>.md) and an entry in review/reviewers.toml. Reports land in
agents/audits/<name>-<target>-<YYYY-MM-DD-HHMM>.md with a first line
`Verdict: <value> — <target>`. See review/README.md. Standard library only.

    python tools/reviews.py            validate; exit 1 on a broken reviewer
    python tools/reviews.py --status   also print each reviewer's last report
    python tools/reviews.py --json     print registry plus last runs as JSON
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / "review" / "reviewers.toml"
AUDITS = ROOT / "agents" / "audits"
FIELDS = ("purpose", "trigger", "scope", "verdict", "deterministic")
TRIGGERS = ("pre-handoff", "per-component", "periodic", "pre-submit")
STAMP = re.compile(r"-(\d{4}-\d{2}-\d{2}-\d{4})\.md$")
VERDICT = re.compile(r"^Verdict:\s*([A-Z][A-Z ]*?)\s*(?:—|$)")


def load(root: Path = ROOT) -> dict[str, dict[str, str]]:
    """Read the registry."""
    with (root / "review" / "reviewers.toml").open("rb") as handle:
        return tomllib.load(handle)


def problems(registry: dict[str, dict[str, str]], root: Path = ROOT) -> list[str]:
    """Every way the registry, rubrics and agent wrappers disagree."""
    found = []
    rubrics = {p.parent.name for p in (root / "review").glob("*/README.md")}
    for name, entry in registry.items():
        missing = [f for f in FIELDS if not entry.get(f)]
        if missing:
            found.append(f"{name}: registry entry lacks {', '.join(missing)}")
        if entry.get("trigger") not in TRIGGERS:
            found.append(f"{name}: trigger must be one of {TRIGGERS}")
        if name not in rubrics:
            found.append(f"{name}: no rubric at review/{name}/README.md")
        agent = root / ".claude" / "agents" / f"{name}.md"
        if not agent.exists():
            found.append(f"{name}: no agent wrapper at .claude/agents/{name}.md")
        elif f"review/{name}/README.md" not in agent.read_text(encoding="utf-8"):
            found.append(f"{name}: agent wrapper does not point at its rubric")
    found += [f"{n}: rubric without a registry entry" for n in sorted(rubrics - set(registry))]
    return found


def last_runs(registry: dict[str, dict[str, str]], root: Path = ROOT) -> dict[str, dict]:
    """The newest report per reviewer: path, timestamp and verdict from its first lines."""
    runs: dict[str, dict] = {}
    audits = root / "agents" / "audits"
    for path in sorted(audits.glob("*.md")) if audits.exists() else []:
        stamp = STAMP.search(path.name)
        owner = next((n for n in registry if path.name.startswith(f"{n}-")), None)
        if owner is None or stamp is None:
            continue
        if owner in runs and runs[owner]["at"] >= stamp.group(1):
            continue
        first = path.read_text(encoding="utf-8").partition("\n")[0]
        match = VERDICT.match(first)
        runs[owner] = {
            "at": stamp.group(1),
            "report": str(path.relative_to(root)),
            "verdict": match.group(1) if match else "UNKNOWN (first line is not `Verdict: ...`)",
        }
    return runs


def main() -> int:
    """Validate, then optionally print the status table or JSON."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--status", action="store_true", help="print each reviewer's last run")
    parser.add_argument("--json", action="store_true", help="print registry and last runs as JSON")
    args = parser.parse_args()
    registry = load()
    errors = problems(registry)
    runs = last_runs(registry)
    if args.json:
        payload = {n: {**e, "last_run": runs.get(n)} for n, e in registry.items()}
        sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    elif args.status:
        for name, entry in registry.items():
            run = runs.get(name)
            last = f"{run['verdict']} {run['at']} {run['report']}" if run else "never run"
            sys.stdout.write(f"{name:15} {entry['trigger']:14} {last}\n")
    for error in errors:
        sys.stderr.write(f"ERROR RS11 {error}\n")
    if not args.json:
        sys.stdout.write(f"reviews: {len(registry)} reviewers, {len(errors)} errors\n")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
