"""Tests for tools/reviews.py: registry consistency (RS11) and last-run parsing."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_TOOL = Path(__file__).resolve().parent.parent / "tools" / "reviews.py"
_SPEC = importlib.util.spec_from_file_location("reviews", _TOOL)
assert _SPEC is not None and _SPEC.loader is not None
reviews = importlib.util.module_from_spec(_SPEC)
sys.modules["reviews"] = reviews
_SPEC.loader.exec_module(reviews)

ENTRY = {
    "purpose": "p",
    "trigger": "pre-handoff",
    "scope": "s",
    "verdict": "PASS or FAIL",
    "deterministic": "tools/check.sh",
}


def make(tmp_path: Path, *, rubric: bool = True, agent: str | None = None) -> None:
    if rubric:
        (tmp_path / "review" / "demo").mkdir(parents=True)
        (tmp_path / "review" / "demo" / "README.md").write_text("# Demo\n")
    (tmp_path / "review").mkdir(exist_ok=True)
    if agent is not None:
        (tmp_path / ".claude" / "agents").mkdir(parents=True)
        (tmp_path / ".claude" / "agents" / "demo.md").write_text(agent)


def test_complete_reviewer_passes(tmp_path):
    make(tmp_path, agent="Follow review/demo/README.md.\n")
    assert reviews.problems({"demo": ENTRY}, tmp_path) == []


def test_missing_parts_and_bad_trigger_are_reported(tmp_path):
    make(tmp_path, rubric=False, agent="Follow your instincts.\n")
    found = reviews.problems({"demo": {**ENTRY, "trigger": "sometimes"}}, tmp_path)
    assert found == [
        "demo: trigger must be one of ('pre-handoff', 'per-component', 'periodic', 'pre-submit')",
        "demo: no rubric at review/demo/README.md",
        "demo: agent wrapper does not point at its rubric",
    ]


def test_last_run_reads_newest_report_verdict(tmp_path):
    audits = tmp_path / "agents" / "audits"
    audits.mkdir(parents=True)
    (audits / "demo-x-2026-12-17-1000.md").write_text("Verdict: FAIL — x\n")
    (audits / "demo-y-2026-12-17-1100.md").write_text("Verdict: PASS — y\n")
    (audits / "other-2026-12-17-1200.md").write_text("Verdict: FAIL\n")
    run = reviews.last_runs({"demo": ENTRY}, tmp_path)["demo"]
    assert (run["verdict"], run["at"]) == ("PASS", "2026-12-17-1100")
