"""Submission tools: the rules audit resolves its evidence; the export drops and refuses."""

import importlib.util
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / f"tools/submission/{name}.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod  # dataclasses look their module up here
    spec.loader.exec_module(mod)
    return mod


def test_every_rule_has_resolving_evidence():
    audit = _load("rules_audit")
    rules = tomllib.loads(audit.RULES.read_text())["rule"]
    results = audit.audit(rules)
    broken = {r.id: r.problems for r in results if r.problems}
    assert not broken, broken
    assert {r.id for r in results} >= set(audit.REQUIRED_IDS)


def test_audit_flags_bad_evidence():
    audit = _load("rules_audit")
    rules = [
        {"id": "R4", "text": "t", "status": "met", "evidence": [{"file": "README.md"}]},
        {"id": "R7", "text": "t", "status": "partial", "gap": "g",
         "evidence": [{"test": "tests/test_service.py::test_does_not_exist"}]},
    ]  # fmt: skip
    results = {r.id: r for r in audit.audit(rules)}
    assert "'met' needs a resolving test or contract" in results["R4"].problems
    assert any("no test" in p for p in results["R7"].problems)
    assert results["R1"].problems == ["published rule has no entry"]


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    src = tmp_path / "src"
    (src / ".local/site").mkdir(parents=True)
    (src / "keep.txt").write_text("hello\n")
    (src / ".local/site/challenge-digest.md").write_text("gated\n")
    (src / ".local/site/assets").mkdir()
    (src / ".local/site/assets/Hangar_model.stl").write_text("map\n")
    (src / "agents/notes").mkdir(parents=True)
    (src / "agents/notes/PRIMER-PROMPT.md").write_text("private\n")
    (src / "agents/COLLAB.md").write_text("ledger\n")
    for args in (
        ["init", "-q"],
        ["config", "user.email", "dev@example.org"],
        ["config", "user.name", "Dev"],
        ["add", "-A"],
        ["commit", "-q", "-m", "x"],
    ):
        subprocess.run(["git", *args], cwd=src, check=True)  # fmt: skip
    return src


def _export(repo: Path, out: Path) -> subprocess.CompletedProcess[str]:
    script = repo / "tools/submission"
    script.mkdir(parents=True, exist_ok=True)
    for name in ("export_repo.py", "export.toml"):
        (script / name).write_bytes((ROOT / "tools/submission" / name).read_bytes())
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "tools"], cwd=repo, check=True)
    return subprocess.run([sys.executable, str(script / "export_repo.py"), "--out", str(out)],
                          cwd=repo, capture_output=True, text=True)  # fmt: skip


def test_export_drops_gated_files_and_starts_a_fresh_history(repo, tmp_path):
    out = tmp_path / "out"
    proc = _export(repo, out)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert (out / "keep.txt").read_text() == "hello\n"
    assert not (out / ".local/site/challenge-digest.md").exists()
    assert not (out / "agents/notes/PRIMER-PROMPT.md").exists()
    assert (out / ".local/site/assets/Hangar_model.stl").is_file()
    assert (out / "agents/COLLAB.md").is_file()
    log = subprocess.run(["git", "log", "--oneline"], cwd=out, capture_output=True, text=True)
    assert len(log.stdout.splitlines()) == 1


def test_export_refuses_the_committers_email(repo, tmp_path):
    (repo / "notes.txt").write_text("contact dev@example.org\n")
    proc = _export(repo, tmp_path / "out")
    assert proc.returncode == 2 and "notes.txt" in proc.stdout


def test_tracked_sensor_config_matches_the_submission_assembly():
    """Rule S3: the sensor config file is in the repo and matches the ground-drone BOM."""
    import json

    from hangar.catalog.assembly import load_assembly
    from hangar.catalog.bom import sensor_config

    tracked = json.loads((ROOT / "config/sensor-config.json").read_text())
    fresh = json.loads(json.dumps(sensor_config(load_assembly("ground-drone"))))
    assert tracked == fresh, "regenerate: python tools/bom.py ground-drone, copy sensor-config.json"
    assert tracked["sensor_count"]["yes"] <= 20
    assert all(s["datasheet"].startswith("http") for s in tracked["sensors"])


def test_readiness_sheet_agrees_with_rules_toml():
    """The UI's Readiness panel reads objective status from workflow.csv; rules.toml is the audit."""
    import csv

    rules = {
        r["id"]: r["status"]
        for r in tomllib.loads((ROOT / "tools/submission/rules.toml").read_text())["rule"]
    }
    with (ROOT / "agents/plan/workflow.csv").open(newline="") as f:
        sheet = {r["id"]: r["status"] for r in csv.DictReader(f) if r["level"] == "objective"}
    wrong = {
        k: (sheet[k], v)
        for k, v in rules.items()
        if k in sheet and sheet[k] != "n/a" and (sheet[k] == "met") != (v == "met")
    }
    assert not wrong, f"workflow.csv vs rules.toml status: {wrong}"
