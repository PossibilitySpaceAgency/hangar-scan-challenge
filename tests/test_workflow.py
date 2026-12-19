"""Workflow definitions published to the shell."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("workflow", ROOT / "tools/workflow.py")
assert spec and spec.loader
workflow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(workflow)


def test_plan_exports_all_definitions():
    errors, plan = workflow.plan_data(ROOT, None)
    assert not errors
    rows, _ = workflow.load(ROOT / workflow.CSV_PATH)
    exported = {r["id"]: r for r in plan["rows"]}
    assert set(exported) == {r["id"] for r in rows}
    assert "assumptions" in exported["SHELL.freeze"]["needs"]
    assert exported["SHELL.run"]["needs"] == ["revision", "scenario"]
    assert exported["SCAN.CLD.download"]["action"] == "download"


@pytest.mark.parametrize(
    "node,key,value",
    [
        ("ENV.RUN.sum", "needs", "envelope;scenario"),
        ("ENV.PLC", "scope", "unknown"),
        ("ENV.COV.sum", "needs", "exposure"),
        ("SHELL.run", "action", "maybe"),
        ("SHELL.dock.pose", "verify", ""),
        ("SCORE.time", "needs", "typo"),
    ],
)
def test_invalid_definition(node, key, value):
    rows, _ = workflow.load(ROOT / workflow.CSV_PATH)
    next(r for r in rows if r["id"] == node)[key] = value
    assert any(e.startswith(node + ":") for e in workflow.validate(rows))
