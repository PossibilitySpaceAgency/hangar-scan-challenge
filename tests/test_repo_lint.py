"""Tests for tools/repo_lint.py: anchors, the doc set (RS1) and the Decisions rules (RS4)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_TOOL = Path(__file__).resolve().parent.parent / "tools" / "repo_lint.py"
_SPEC = importlib.util.spec_from_file_location("repo_lint", _TOOL)
assert _SPEC is not None and _SPEC.loader is not None
repo_lint = importlib.util.module_from_spec(_SPEC)
sys.modules["repo_lint"] = repo_lint
_SPEC.loader.exec_module(repo_lint)


def test_slug_matches_github_anchors():
    assert repo_lint.slug("Pass 1 design study with catalog optics — 2026-12-17") == (
        "pass-1-design-study-with-catalog-optics--2026-12-17"
    )
    assert repo_lint.slug("The `hangar` CLI") == "the-hangar-cli"


def test_doc_set_flags_stray_docs_and_generated_output():
    files = [
        "README.md",
        "docs/design.md",
        "docs/notes.md",
        "src/hangar/kernel/README.md",
        "src/hangar/kernel/NOTES.md",
        ".local/anything.md",
        "runs/out.json",
    ]
    flagged = {f.path for f in repo_lint.check_doc_set(files)}
    assert flagged == {"docs/notes.md", "src/hangar/kernel/NOTES.md", "runs/out.json"}


def test_decisions_need_quotes_and_known_status(tmp_path, monkeypatch):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "design.md").write_text(
        "| # | Date | Decision | Words | Status |\n"
        "|---|---|---|---|---|\n"
        '| D1 | 12/17 | A | "yes" (chat) | Law |\n'
        "| D2 | 12/17 | B | Not recorded | Law |\n"
        "| D3 | 12/17 | C | Not recorded | Withdrawn |\n"
        "| D4 | 12/17 | D | Not recorded | Maybe |\n"
    )
    (tmp_path / "README.md").write_text("Per D1 and D3, and D9.\n")
    monkeypatch.setattr(repo_lint, "ROOT", tmp_path)
    messages = sorted(str(f) for f in repo_lint.check_decisions(["README.md"]))
    assert messages == [
        "RS4 README.md: D9 is not in design.md Decisions",
        "RS4 README.md: cites withdrawn decision D3",
        "RS4 docs/design.md D2: law or preference without the project lead's quoted words",
        "RS4 docs/design.md D4: status must start with one of "
        "('Law', 'Preference', 'Withdrawn', 'Unconfirmed')",
    ]


def test_folders_without_readme_fail_unless_exempt():
    files = [
        "tools/README.md",
        "tools/a.py",
        "tests/test_a.py",
        "src/hangar/service/static/index.html",
    ]
    found = {f.path for f in repo_lint.check_folders(files)}
    assert found == {"tests"}


def test_manifest_context_checks_serves_tests_and_purpose(tmp_path, monkeypatch):
    monkeypatch.setattr(repo_lint, "ROOT", tmp_path)
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/test_mod.py").write_text("", encoding="utf-8")
    readme = tmp_path / "README.md"
    readme.write_text(
        "---\nid: mod\n---\n# mod\n\n**Purpose.** Does one thing.\n", encoding="utf-8"
    )
    serves = {"mod": ["ROW.a", "ROW.b"]}

    good = {"id": "mod", "serves": "[ROW.a, ROW.b]", "tests": "[tests/test_mod.py]"}
    assert repo_lint.check_manifest("README.md", good, serves, has_code=True) == []

    stale = {**good, "serves": "[ROW.a]"}
    assert (
        "serves must be"
        in repo_lint.check_manifest("README.md", stale, serves, has_code=True)[0].message
    )

    missing = {**good, "tests": "[tests/test_gone.py]"}
    assert (
        "does not exist"
        in repo_lint.check_manifest("README.md", missing, serves, has_code=True)[0].message
    )

    untested = {**good, "tests": "[]"}
    assert repo_lint.check_manifest("README.md", untested, serves, has_code=False) == []
    assert repo_lint.check_manifest("README.md", untested, serves, has_code=True)

    readme.write_text("---\nid: mod\n---\n# mod\n", encoding="utf-8")
    assert (
        "Purpose" in repo_lint.check_manifest("README.md", good, serves, has_code=True)[0].message
    )
    assert (
        "serves:"
        in repo_lint.check_manifest("README.md", {"id": "mod"}, serves, has_code=True)[0].message
    )


def test_fix_serves_rewrites_and_inserts(tmp_path, monkeypatch):
    monkeypatch.setattr(repo_lint, "ROOT", tmp_path)
    monkeypatch.setattr(repo_lint, "workflow_serves", lambda: {"a": ["R.1", "R.2"], "b": ["R.3"]})
    folder = tmp_path / "src/hangar"
    (folder / "a").mkdir(parents=True)
    (folder / "b").mkdir()
    (folder / "a/README.md").write_text(
        "---\nid: a\nspec: x\nserves: [OLD]\n---\n", encoding="utf-8"
    )
    (folder / "b/README.md").write_text("---\nid: b\nspec: x\n---\n", encoding="utf-8")
    assert repo_lint.fix_serves(["src/hangar/a/README.md", "src/hangar/b/README.md"]) == 0
    assert "serves: [R.1, R.2]\n" in (folder / "a/README.md").read_text(encoding="utf-8")
    assert "spec: x\nserves: [R.3]\n" in (folder / "b/README.md").read_text(encoding="utf-8")
    for name in ("a", "b"):
        text = (folder / name / "README.md").read_text(encoding="utf-8")
        assert text.count("serves:") == 1
        assert "OLD" not in text


def test_python_size_is_advisory_but_document_budget_still_fails(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(repo_lint, "ROOT", tmp_path)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/design.md").write_text("")
    (tmp_path / "tools").mkdir()
    source = tmp_path / "tools/example.py"
    files = ["tools/example.py", "tools/README.md"]
    (tmp_path / "tools/README.md").write_text("# Example")
    monkeypatch.setattr(repo_lint, "tracked_files", lambda: files)
    monkeypatch.setattr(repo_lint, "workflow_serves", dict)
    source.write_text("# line\n" * 500)
    assert not repo_lint.check_budgets(files)
    source.write_text("# line\n" * 501)
    assert repo_lint.main() == 0
    assert "WARN  RS3 tools/example.py" in capsys.readouterr().out
    (tmp_path / "tools/README.md").write_text("line\n" * 121)
    assert repo_lint.main() == 1
    assert "ERROR RS3 tools/README.md" in capsys.readouterr().out
