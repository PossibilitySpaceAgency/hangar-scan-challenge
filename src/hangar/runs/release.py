"""Bind local release evidence to a single frozen revision. Never publishes."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from hangar.runs.revision import HASH, file_hash

RESULTS = {"unverified", "pass", "fail", "exempt", "optional"}


def evidence(objective: str, revision_id: str, result: str, reference: str) -> dict[str, str]:
    """A reference names the actual check, not the entire submission objective."""
    if not HASH.fullmatch(revision_id) or not objective.strip() or result not in RESULTS:
        raise ValueError("invalid release check")
    if result in {"pass", "fail"} and not reference.strip():
        raise ValueError("missing evidence")
    return dict(objective=objective, revision_id=revision_id, result=result, evidence=reference)


def compare(local: Path, http: Path) -> dict[str, Any]:
    """Compare two output folders from one fixture. No hosted uptime claim."""
    reports = [json.loads((folder / "report.json").read_text()) for folder in (local, http)]
    revision = reports[0].get("revision_id")
    for report in reports:
        if (
            report.get("schema") != "hsc.run_report/1"
            or not isinstance(revision, str)
            or report.get("revision_id") != revision
        ):
            raise ValueError("missing or mismatched revision")
    files = {
        mode: {name: file_hash(folder / name) for name in ("report.json", "scan.ply")}
        for mode, folder in (("cli", local), ("http", http))
    }
    result = "pass" if files["cli"]["scan.ply"] == files["http"]["scan.ply"] else "fail"
    return dict(
        schema="hsc.release/1",
        revision_id=revision,
        files=files,
        checks=[
            evidence("R6", revision, result, "Local CLI and loopback HTTP PLY hashes"),
            evidence("S5", revision, "unverified", "Hosted availability not tested"),
        ],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("local", type=Path)
    parser.add_argument("http", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    record = compare(args.local, args.http)
    args.out.write_text(json.dumps(record, indent=2) + "\n")
    if record["checks"][0]["result"] != "pass":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
