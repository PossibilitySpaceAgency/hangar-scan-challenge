"""Tests for tools/roi.py: the assumption file is valid and arch/roi.html is current."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_TOOL = ROOT / "tools" / "roi.py"
_SPEC = importlib.util.spec_from_file_location("roi", _TOOL)
assert _SPEC is not None and _SPEC.loader is not None
roi = importlib.util.module_from_spec(_SPEC)
sys.modules["roi"] = roi
_SPEC.loader.exec_module(roi)


def test_inputs_valid_and_every_object_has_a_result() -> None:
    errors, data = roi.page_data(ROOT)
    assert errors == []
    assert all(o["run_min"] and o["c3"] is not None for o in data["objects"])
    capex = next(p for p in data["params"] if p["id"] == "capex_usd")
    assert capex["low"] <= capex["point"] <= capex["high"]


def test_validate_flags_bad_rows() -> None:
    cfg = {
        "param": [{"id": "x", "basis": "source", "low": 2, "point": 1, "high": 3, "note": "n"}],
        "object": [{"id": "o", "result": "Nope", "field_h": [1, 2, 3]}],
    }
    errors = roi.validate(cfg, [{"object": "Small part"}])
    assert any("needs src" in e for e in errors)
    assert any("low <= point" in e for e in errors)
    assert any("no README" in e for e in errors)


def test_page_is_current() -> None:
    assert roi.main(["--check"]) == 0
