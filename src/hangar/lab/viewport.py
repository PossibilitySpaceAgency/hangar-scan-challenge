"""Local evaluation only. Match completed case artifacts to the selected installation and pose."""

import json
from pathlib import Path
from typing import Any

from hangar import runs
from hangar.lab import projection
from hangar.lab.jobs import load_cases


def meshes(local: Path) -> dict[str, Path]:
    """Only the published aircraft and direct model files under the local object root."""
    candidates = {p.parent.name: p for p in local.glob("objects/*/model.stl")}
    suite = local.parent / "config/cases.toml"
    if suite.is_file():
        active = {case["id"] for case in load_cases(suite) if case.get("mesh")}
        candidates = {key: path for key, path in candidates.items() if key in active}
    else:
        candidates.setdefault("b787", local / "site/assets/b787_10.stl")
    return {k: p for k, p in candidates.items() if p.is_file() and p.resolve() == p}


def case_runs(root: Path, config: Path) -> list[dict[str, Any]]:
    """Newest first. Never combine a previous scenario or changed installation with live truth."""
    cases = config / "cases.toml"
    if not cases.is_file():
        return []
    poses = {
        (c["id"], p["name"]): (c.get("mesh"), (p.get("x", 0), p.get("y", 0), p.get("yaw", 0)))
        for c in load_cases(cases)
        for p in c.get("placements", [])
    }
    layouts = {
        runs.file_hash(path): path.parent.name
        for path in root.glob("design/*/installation.json")
        if path.resolve() == path
    }
    store = runs.Store(root)
    results = []
    hashes: dict[str, str] = {}
    suite = runs.file_hash(cases)
    for row in store.list():
        artifact = row["artifacts"].get("envelope")
        if row["state"] != "complete" or not artifact or not artifact["available"]:
            continue
        uid = row["run_id"]
        parts = Path(artifact["path"]).parts
        if len(parts) != 4 or parts[0] != "cases":
            continue
        _, case, placement, _ = parts
        spec = poses.get((case, placement))
        folder = projection.case_folder(root, uid, case, placement)
        if not spec or not folder or folder.resolve() != folder:
            continue
        mesh, pose = spec
        if mesh and mesh not in hashes:
            path = config.parent / mesh
            if not path.is_file() or path.resolve() != path:
                continue
            hashes[mesh] = runs.file_hash(path)
        if runs.digest([pose, hashes[mesh] if mesh else None, suite]) != row["inputs"].get(
            "scenario"
        ):
            continue
        file = store.path(uid) / "revision.json"
        if not file.is_file() or file.resolve() != file:
            continue
        revision = json.loads(file.read_text())
        layout = layouts.get(revision["inputs"]["installation"])
        if not layout:
            continue
        flags = {
            key: (folder / f"{key}.json").is_file()
            for key in ("envelope", "measurements", "score", "exposure", "scan_targets")
        }
        results.append(dict(flags, run_id=uid, layout=layout, case=case, placement=placement))
    return results
