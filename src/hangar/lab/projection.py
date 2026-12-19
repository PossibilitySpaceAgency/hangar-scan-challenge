"""Selected-run status projection. Historical files never prove freshness."""

import json
from pathlib import Path
from typing import Any

from hangar.runs import Store, artifact_state

STAGES = {
    "SCENE": "scene",
    "ENV": "envelope",
    "SCAN": "cloud",
    "SCORE": "score",
    "SUBMIT": "release",
}


def stages(root: Path, selected: str, revision: str) -> dict[str, Any]:
    store = Store(root)
    history = store.list()
    target = next((r for r in history if r["run_id"] == selected), None)
    if not target and not selected:
        target = next((r for r in history if not revision or r["revision_id"] == revision), None)
    expected = {}
    if target:
        expected = {**target["inputs"], "revision": revision or target["revision_id"]}
    out = {}
    for stage, name in STAGES.items():
        state = artifact_state(target, name, expected)
        if not history and not selected and stage != "SUBMIT":
            legacy = (
                root / {"ENV": "cases", "SCAN": "scan", "SCORE": "cases", "SCENE": "design"}[stage]
            )
            if legacy.is_dir():
                state = "unknown"
        last = next(
            (
                r["run_id"]
                for r in history
                if r["state"] == "complete" and artifact_state(r, name, expected) == "current"
            ),
            None,
        )
        out[stage] = {"state": state, "last_run": last}
    return {
        "stages": out,
        "run_id": target["run_id"] if target else None,
        "revision_id": expected.get("revision", revision or None),
    }


REPO = Path(__file__).resolve().parents[3]


def modules() -> list[dict[str, str]]:
    """Project the scalar header fields and first purpose line from source manifests."""
    data = json.loads((REPO / "arch/system-map.json").read_text())
    keys = ("id", "part", "stage", "status", "purpose")
    return [{key: row.get(key) or "" for key in keys} for row in data["modules"]]


def map_document(path: str) -> Path | None:
    """Only the evidence log and mapped README files, never arbitrary checkout files."""
    if path == "/docs/engineering.md":
        return REPO / "docs/engineering.md"
    data = json.loads((REPO / "arch/system-map.json").read_text())
    for row in data["modules"]:
        if row["status"] == "unmapped" or path != f"/{row['path']}/README.md":
            continue
        doc = REPO / row["path"] / "README.md"
        if doc.resolve() == doc and doc.is_relative_to(REPO) and ".." not in doc.parts:
            return doc
    return None


def case_folder(root: Path, run_id: str, case: str, placement: str) -> Path | None:
    """Only resolve a case directory explicitly published by the selected record."""
    store = Store(root)
    try:
        record = store.get(run_id)
    except ValueError:
        return None
    if not record:
        return None
    for key in ("envelope", f"envelope/{case}/{placement}"):
        entry = record["artifacts"].get(key)
        if not entry or not entry["available"]:
            continue
        path = Path(entry["path"])
        if path.parts[-3:] == (case, placement, "envelope.json"):
            return store.path(run_id) / path.parent
    return None
