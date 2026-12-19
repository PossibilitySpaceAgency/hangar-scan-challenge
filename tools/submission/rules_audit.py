#!/usr/bin/env python3
"""Audit the GMR challenge rules against the evidence in this repo.

Reads tools/submission/rules.toml (one entry per published rule) and checks that every
piece of evidence resolves: a named test exists, an import contract exists, a file exists.
Prints a Markdown table, writes runs/rules/audit.{md,json}, and exits 1 when a reference
is broken, a rule claims "met" without a test or contract, or a gap has no description.

    python tools/submission/rules_audit.py               # static audit (seconds)
    python tools/submission/rules_audit.py --run         # also run every cited test
    python tools/submission/rules_audit.py --strict      # also fail on any rule not met

Standard library only. The rules-redteam agent runs this first (.claude/agents/).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RULES = ROOT / "tools/submission/rules.toml"
STATUSES = ("met", "partial", "gap", "na")
REQUIRED_IDS = tuple(f"R{i}" for i in (1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13, 16, 17)) + tuple(
    f"S{i}" for i in range(1, 8)
)
"""Published rules that need evidence. R5, R14 and R15 only permit things."""


@dataclass
class Result:
    """One rule's audit outcome."""

    id: str
    status: str
    owner: str
    text: str
    gap: str
    refs: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    automated: bool = False


def _contracts() -> set[str]:
    text = (ROOT / "pyproject.toml").read_text()
    return set(re.findall(r'^name = "(.*)"$', text, flags=re.M))


def _check_test(ref: str) -> str | None:
    path, _, name = ref.partition("::")
    file = ROOT / path
    if not file.is_file():
        return f"missing test file {path}"
    if not re.search(rf"^def {re.escape(name)}\(", file.read_text(), flags=re.M):
        return f"no test {name} in {path}"
    return None


def _check(item: dict[str, str], contracts: set[str]) -> tuple[str, str | None, bool]:
    """Return (label, problem or None, counts as automated)."""
    if "test" in item:
        return f"test `{item['test']}`", _check_test(item["test"]), True
    if "contract" in item:
        missing = None if item["contract"] in contracts else "no such import contract"
        return f"contract “{item['contract']}”", missing, True
    if "file" in item:
        missing = None if (ROOT / item["file"]).exists() else f"missing file {item['file']}"
        return f"file `{item['file']}`", missing, False
    if "manual" in item:
        return f"manual: {item['manual']}", None, False
    return str(item), "unknown evidence kind", False


def audit(rules: list[dict]) -> list[Result]:
    """Check every rule's evidence; problems are listed per rule."""
    contracts = _contracts()
    results = []
    for rule in rules:
        r = Result(rule["id"], rule.get("status", ""), rule.get("owner", ""), rule["text"],
                   rule.get("gap", ""))  # fmt: skip
        if r.status not in STATUSES:
            r.problems.append(f"unknown status {r.status!r}")
        for item in rule.get("evidence", []):
            label, problem, automated = _check(item, contracts)
            r.refs.append(label)
            r.automated |= automated and problem is None
            if problem:
                r.problems.append(problem)
        if not r.refs:
            r.problems.append("no evidence listed")
        if r.status == "met" and not r.automated:
            r.problems.append("'met' needs a resolving test or contract")
        if r.status in ("partial", "gap") and not r.gap:
            r.problems.append("partial or gap needs a gap description")
        results.append(r)
    seen = {r.id for r in results}
    for rid in REQUIRED_IDS:
        if rid not in seen:
            results.append(Result(rid, "gap", "", "(missing from rules.toml)", "",
                                  problems=["published rule has no entry"]))  # fmt: skip
    return results


def run_tests(results: list[Result]) -> int:
    """Run every cited test once; return pytest's exit code."""
    nodes = sorted({ref.split("`")[1] for r in results for ref in r.refs if ref.startswith("test")})
    return subprocess.run([sys.executable, "-m", "pytest", "-q", *nodes], cwd=ROOT).returncode


def markdown(results: list[Result]) -> str:
    """The audit as a Markdown table, gaps first."""
    order = {"gap": 0, "partial": 1, "met": 2, "na": 3}
    lines = ["| Rule | Status | Owner | Evidence | Gap |", "|---|---|---|---|---|"]
    for r in sorted(results, key=lambda r: (order.get(r.status, -1), r.id)):
        status = r.status + (" ⚠ " + "; ".join(r.problems) if r.problems else "")
        lines.append(f"| {r.id} | {status} | {r.owner} | {'<br>'.join(r.refs)} | {r.gap} |")
    counts = {s: sum(r.status == s for r in results) for s in STATUSES}
    lines.append("")
    lines.append(", ".join(f"{n} {s}" for s, n in counts.items()) + f"; {len(results)} rules")
    return "\n".join(lines) + "\n"


def main() -> int:
    """CLI entry point."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--run", action="store_true", help="also run every cited test")
    ap.add_argument("--strict", action="store_true", help="fail unless every rule is met or na")
    ap.add_argument("--out", type=Path, default=ROOT / "runs/rules")
    a = ap.parse_args()
    results = audit(tomllib.loads(RULES.read_text())["rule"])
    table = markdown(results)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "audit.md").write_text(table)
    (a.out / "audit.json").write_text(json.dumps([r.__dict__ for r in results], indent=1) + "\n")
    print(table)
    broken = [r for r in results if r.problems]
    unmet = [r for r in results if r.status not in ("met", "na")]
    code = 1 if broken or (a.strict and unmet) else 0
    if a.run and run_tests(results) != 0:
        code = 1
    print(f"rules_audit: {len(broken)} with broken evidence, {len(unmet)} not met")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
