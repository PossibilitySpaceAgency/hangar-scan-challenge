"""Tests for tools/system_map.py: artifact flow, the E1 firewall check, roadmap parsing."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

_TOOL = Path(__file__).resolve().parent.parent / "tools" / "system_map.py"
_SPEC = importlib.util.spec_from_file_location("system_map", _TOOL)
assert _SPEC is not None and _SPEC.loader is not None
system_map = importlib.util.module_from_spec(_SPEC)
sys.modules["system_map"] = system_map
_SPEC.loader.exec_module(system_map)

ROOT = Path(__file__).resolve().parent.parent


def module(module_id, part="system", stage="envelope", inputs=(), outputs=(), *, leaf=True):
    return {
        "id": module_id,
        "part": part,
        "stage": stage,
        "inputs": list(inputs),
        "outputs": list(outputs),
        "leaf": leaf,
        "code": leaf,
        "path": "src/x",
    }


def test_canonical_names_merge_aliases_and_config_files():
    assert system_map.canonical("pose_estimate") == "pose estimates"
    assert system_map.canonical("Hangar map STL") == "hangar map"
    assert system_map.canonical("config/sensors.toml") == "catalog config"


def test_flows_link_producer_to_consumer_and_skip_libraries():
    mods = [
        module("sim.cameras", "sim", outputs=["measurements"]),
        module("system.carve", inputs=["measurements"], outputs=["envelope"]),
        module("kernel.raycast", "kernel", "shared", outputs=["measurements"]),
        module("system", outputs=["envelope"], leaf=False),
    ]
    mods[3]["code"] = False
    artifacts, edges = system_map.flows(mods)
    assert edges == [{"from": "sim.cameras", "to": "system.carve", "artifact": "measurements"}]
    envelope = next(a for a in artifacts if a["id"] == "envelope")
    assert envelope["producers"] == ["system.carve"]


def test_firewall_rejects_truth_input_to_system():
    bad = [module("system.cheat", inputs=["object mesh"])]
    assert system_map.firewall_errors(bad)
    assert not system_map.firewall_errors([module("sim.x", "sim", inputs=["object mesh"])])


def test_roadmap_parses_design_doc():
    road = system_map.roadmap((ROOT / "docs" / "design.md").read_text(encoding="utf-8"))
    assert road["deadline"] is not None
    assert road["milestones"][0]["due"].startswith("2026-12-18T00:00")
    assert [m["id"] for m in road["milestones"]][:2] == ["Gate", "M1"]
    assert road["readiness"]
    assert {r["rag"] for r in road["readiness"]} <= {"red", "amber", "green"}


def test_build_on_repo_inlines_the_same_data():
    errors, outputs = system_map.build(ROOT)
    assert errors == []
    data = json.loads(outputs[system_map.OUT_JSON])
    assert data["modules"] and data["roadmap"]["milestones"]
    html = outputs[system_map.OUT_HTML]
    assert system_map.DATA_MARK not in html
    assert '"_generated"' in html


def test_check_flags_stale_output(tmp_path: Path) -> None:
    errors, outputs = system_map.build(ROOT)
    assert errors == []
    for rel, text in outputs.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text + "stale", encoding="utf-8")
    fresh = {rel: (tmp_path / rel).read_text(encoding="utf-8") == t for rel, t in outputs.items()}
    assert not any(fresh.values())


def test_missing_design_heading_is_reported() -> None:
    try:
        system_map.section("# Doc\n\n## Other\n", "Phase B: build (after the gate)")
    except KeyError as exc:
        assert "Phase B" in str(exc)
    else:
        raise AssertionError("missing heading was not reported")


def test_decisions_parse_status_and_time_from_design_doc():
    rows = system_map.decision_rows((ROOT / "docs" / "design.md").read_text(encoding="utf-8"))
    ids = [r["id"] for r in rows]
    assert ids == sorted(ids, key=lambda i: int(i[1:]))
    assert {r["status"] for r in rows} <= set(system_map.DECISION_STATUS)
    assert all(r["quote"] for r in rows)
    d1 = next(r for r in rows if r["id"] == "D1")
    assert d1["status"] == "Law" and d1["time"] == "12:28"


def test_results_parse_readme_table():
    rows = system_map.results_rows(
        "# X\n\n## Results (sim)\n\n| Object | 3 mm | 100 mm | RMS | Time | How |\n"
        "|---|---|---|---|---|---|\n| 787 (stress case) | 36.0 % | **86.8 %** | 2.17 mm | 30.3 min | p |\n"
    )
    assert rows == [
        {
            "object": "787 (stress case)",
            "c3": 36.0,
            "c100": 86.8,
            "rms": 2.17,
            "minutes": 30.3,
            "how": "p",
            "stress": True,
        }
    ]


def test_story_rejects_unknown_ids(tmp_path):
    (tmp_path / "agents" / "plan").mkdir(parents=True)
    (tmp_path / "README.md").write_text(
        "## Results\n\n| Object | 3 mm |\n|---|---|\n| A | 1 % |\n", encoding="utf-8"
    )
    (tmp_path / system_map.STORY).write_text(
        '[story]\ncriteria = ["M9"]\n[[steps]]\nid = "x"\ndecisions = ["D999"]\nmodules = ["nope"]\n'
        '[[themes]]\nid = "a"\ndecisions = ["D1"]\n[[themes]]\nid = "b"\ndecisions = ["D1"]\n',
        encoding="utf-8",
    )
    design = '## Decisions\n\n| # | Date | Decision | Corey\'s words (source) | Status |\n|---|---|---|---|---|\n| D1 | 12/17 | x | "y" (chat, 12:00 PT) | Law |\n'
    errors, _ = system_map.story_data(tmp_path, design, {"M1"}, {"sim"})
    text = "\n".join(errors)
    assert "M9" in text and "D999" in text and "nope" in text and "more than one theme" in text


def test_repo_story_is_valid():
    errors, outputs = system_map.build(ROOT)
    assert not errors
    data = json.loads(outputs[system_map.OUT_JSON])
    assert data["story"]["steps"] and data["story"]["decisions"] and data["story"]["results"]
    for row in data["story"]["results"]:
        assert all(row[k] is not None for k in ("c3", "c100", "rms", "minutes")), row["object"]


def test_planning_steps_cite_existing_files():
    errors, outputs = system_map.build(ROOT)
    assert not errors
    steps = json.loads(outputs[system_map.OUT_JSON])["story"]["planning"]
    assert steps and all(s["chosen"] and s["how"] and s["evidence"] for s in steps)
