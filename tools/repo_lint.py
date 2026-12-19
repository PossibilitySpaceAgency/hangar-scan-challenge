#!/usr/bin/env python3
"""Enforce the repo standards in docs/design.md § Repo standards.

Each check is named after the standard it enforces (RS1, RS2, ...). Errors fail
`tools/check.sh`; warnings print and pass. Existing violations that belong to
another owner are listed in DEBT with that owner, so new violations fail while
old ones stay visible until their owner fixes them. Standard library only.

    python tools/repo_lint.py
    python tools/repo_lint.py --fix-serves   # sync manifest `serves:` from workflow.csv
"""

from __future__ import annotations

import csv
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# RS1: the tracked doc set (D2). Anything else under docs/ or any other tracked
# markdown outside .local/, .claude/ and agents/ is an error.
ROOT_DOCS = frozenset({"README.md", "AGENTS.md", "CLAUDE.md"})
DOCS_DIR = frozenset({"docs/design.md", "docs/engineering.md", "docs/how-a-scan-works.md"})
PRIVATE_PREFIXES = (".local/", ".claude/", "agents/")

# RS1/RS12: top-level folders whose subfolders each carry a README.md.
FOLDER_README_ROOTS = frozenset(
    {"src", "ui", "config", "review", "tools", "tests", "deploy", "arch"}
)

# RS12: module context. Every tracked folder under these roots has a README, and every
# module manifest under src/hangar says which workflow rows it serves and which tests pin it.
CONTEXT_ROOTS = ("src/hangar", "tools", "tests", "config", "deploy", "arch")
CONTEXT_EXEMPT = {
    "src/hangar/service/static": "served publicly as the upload page",
    "src/hangar/service/static/replay": "built hosted replay (ui/ npm run build:replay), served publicly",
    "src/hangar/service/static/replay/assets": "built replay bundle, served publicly",
    "deploy/cloudflare/src": "one Worker file, described in deploy/cloudflare/README.md",
}
# Package roots that hold only subpackages: a plain README, no manifest.
PACKAGE_ROOTS = frozenset({"src/hangar", "src/hangar/sim"})
WORKFLOW = "agents/plan/workflow.csv"

# RS3: line budgets. A doc over budget has grown a session log or duplicated detail.
DOC_BUDGET = {"README.md": 80, "AGENTS.md": 40, "docs/design.md": 400, "docs/engineering.md": 400}
MODULE_README_BUDGET = 120
PY_FILE_BUDGET = 500

# RS4: Decisions table.
STATUSES = ("Law", "Preference", "Withdrawn", "Unconfirmed")

# Known violations, each with its owner. Remove an entry when it is fixed; never add
# one to make a new change pass.
DEBT: dict[tuple[str, str], str] = {}

LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
CODE_SPAN = re.compile(r"`[^`]*`")
FENCE = re.compile(r"^\s*(```|~~~)")
HEADING = re.compile(r"^ {0,3}#{1,6}\s+(.*?)\s*#*\s*$")
SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
DREF = re.compile(r"\bD(\d{1,2})\b")


@dataclass
class Finding:
    """One standard violation at a path."""

    code: str
    path: str
    message: str
    warning: bool = False

    def __str__(self) -> str:
        return f"{self.code} {self.path}: {self.message}"


def tracked_files() -> list[str]:
    """Return the repo's tracked file paths, relative to the root."""
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout
    return [p for p in out.split("\0") if p and (ROOT / p).exists()]


def public(path: str) -> bool:
    """True for files that the standards cover (not private agent notes)."""
    return not path.startswith(PRIVATE_PREFIXES)


def is_module_readme(path: str) -> bool:
    """True for a README.md inside a module or config folder."""
    return path.endswith("/README.md") and path.split("/")[0] in FOLDER_README_ROOTS


def check_doc_set(files: list[str]) -> list[Finding]:
    """RS1: only the agreed docs are tracked."""
    found = []
    for path in filter(public, files):
        if path.startswith("docs/") and path not in DOCS_DIR:
            found.append(
                Finding(
                    "RS1", path, "docs/ holds only design.md, engineering.md, how-a-scan-works.md"
                )
            )
        elif (
            path.endswith(".md") and path not in ROOT_DOCS | DOCS_DIR and not is_module_readme(path)
        ):
            found.append(Finding("RS1", path, "markdown outside the doc set (D2)"))
        if path.endswith(".log") or path.startswith("runs/"):
            found.append(Finding("RS1", path, "generated output is tracked"))
    return found


def slug(text: str) -> str:
    """GitHub's heading anchor for a heading text."""
    text = CODE_SPAN.sub(lambda m: m.group(0)[1:-1], text).strip().lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def prose_lines(path: Path) -> list[str]:
    """Lines outside fenced code blocks, with inline code removed."""
    lines, fenced = [], False
    for line in path.read_text(encoding="utf-8").splitlines():
        if FENCE.match(line):
            fenced = not fenced
            continue
        if not fenced:
            lines.append(CODE_SPAN.sub("", line))
    return lines


def anchors(path: Path) -> set[str]:
    """Heading anchors defined in a markdown file."""
    found: set[str] = set()
    for line in prose_lines(path):
        match = HEADING.match(line)
        if match:
            found.add(slug(match.group(1)))
    return found


def check_links(files: list[str]) -> list[Finding]:
    """RS2: every relative link in a tracked doc resolves, anchors included."""
    found = []
    for path in (p for p in files if p.endswith(".md") and public(p)):
        here = ROOT / path
        for line in prose_lines(here):
            for target in LINK.findall(line):
                if SCHEME.match(target):
                    continue
                file_part, _, anchor = target.partition("#")
                dest = (here.parent / file_part).resolve() if file_part else here
                if not dest.exists():
                    found.append(Finding("RS2", path, f"broken link {target}"))
                elif anchor and dest.suffix == ".md" and anchor not in anchors(dest):
                    found.append(Finding("RS2", path, f"missing anchor {target}"))
    return found


def check_budgets(files: list[str]) -> list[Finding]:
    """RS3: docs and source files stay within their line budgets."""
    found = []
    for path in filter(public, files):
        if path in DOC_BUDGET:
            budget = DOC_BUDGET[path]
        elif is_module_readme(path):
            budget = MODULE_README_BUDGET
        elif path.endswith(".py") and path.split("/")[0] in {"src", "tools", "config"}:
            budget = PY_FILE_BUDGET
        else:
            continue
        lines = len((ROOT / path).read_text(encoding="utf-8").splitlines())
        if lines > budget:
            advisory = path.endswith(".py")
            label = "guideline" if advisory else "budget"
            found.append(Finding("RS3", path, f"{lines} lines, {label} {budget}", warning=advisory))
    return found


def decision_rows() -> dict[str, list[str]]:
    """Map D-number to the cells of its row in design.md § Decisions."""
    rows: dict[str, list[str]] = {}
    for line in (ROOT / "docs/design.md").read_text(encoding="utf-8").splitlines():
        match = re.match(r"^\|\s*D(\d+)\s*\|", line)
        if match:
            rows[match.group(1)] = [c.strip() for c in line.strip().strip("|").split("|")]
    return rows


def check_decisions(files: list[str]) -> list[Finding]:
    """RS4: Decisions rows are well formed, and every Dn reference resolves."""
    found, rows = [], decision_rows()
    for number, cells in rows.items():
        where = f"docs/design.md D{number}"
        if len(cells) != 5:
            found.append(Finding("RS4", where, f"{len(cells)} cells, expected 5"))
            continue
        status, words = cells[4], cells[3]
        if not status.startswith(STATUSES):
            found.append(Finding("RS4", where, f"status must start with one of {STATUSES}"))
        if status.startswith(("Law", "Preference")) and '"' not in words:
            found.append(
                Finding("RS4", where, "law or preference without the project lead's quoted words")
            )
    for path in (p for p in files if public(p) and p.endswith((".md", ".py", ".toml"))):
        if path == "docs/design.md" or path.startswith("tests/"):
            continue
        for line in prose_lines(ROOT / path):
            for number in DREF.findall(line):
                row = rows.get(number)
                if row is None:
                    found.append(Finding("RS4", path, f"D{number} is not in design.md Decisions"))
                elif len(row) == 5 and row[4].startswith("Withdrawn"):
                    found.append(Finding("RS4", path, f"cites withdrawn decision D{number}"))
    return found


def check_tests(files: list[str]) -> list[Finding]:
    """RS5: every src package with code is imported by at least one test."""
    tests = "\n".join(
        (ROOT / p).read_text(encoding="utf-8") for p in files if p.startswith("tests/")
    )
    packages = {
        str(Path(p).parent)
        for p in files
        if p.startswith("src/hangar/") and p.endswith(".py") and not p.endswith("__init__.py")
    }
    found = []
    for package in sorted(packages):
        dotted = package.removeprefix("src/").replace("/", ".")
        if dotted == "hangar":
            continue
        imports = rf"^\s*(from|import)\s+{re.escape(dotted)}\b"
        if not re.search(imports, tests, flags=re.MULTILINE):
            found.append(Finding("RS5", package, f"no test imports {dotted}"))
    return found


def front_matter(path: Path) -> dict[str, str] | None:
    """The `key: value` lines of a README's YAML front matter, or None without one."""
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].rstrip() != "---":
        return None
    fields: dict[str, str] = {}
    for line in lines[1:]:
        if line.rstrip() == "---":
            return fields
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return fields


def inline_list(value: str) -> list[str]:
    """Items of an inline YAML list like `[a, b]`."""
    return [item.strip() for item in value.strip("[]").split(",") if item.strip()]


def workflow_serves() -> dict[str, list[str]]:
    """Map module id to the workflow.csv rows whose `modules` cell names it, in sheet order."""
    serves: dict[str, list[str]] = {}
    with (ROOT / WORKFLOW).open(encoding="utf-8", newline="") as sheet:
        for row in csv.DictReader(sheet):
            for module in filter(None, (m.strip() for m in row["modules"].split(";"))):
                serves.setdefault(module, []).append(row["id"])
    return serves


def check_folders(files: list[str]) -> list[Finding]:
    """RS12: every tracked folder under the context roots has a README.md."""
    folders = {
        str(Path(p).parent) for p in files if p.startswith(tuple(f"{r}/" for r in CONTEXT_ROOTS))
    }
    return [
        Finding("RS12", folder, "folder has no README.md (purpose, contents, owner, how to test)")
        for folder in sorted(folders)
        if folder not in CONTEXT_EXEMPT and f"{folder}/README.md" not in files
    ]


def check_manifest(
    path: str, fields: dict[str, str], serves: dict[str, list[str]], *, has_code: bool
) -> list[Finding]:
    """RS12: one manifest names its workflow rows and its tests, and states its purpose."""
    found = []
    module = fields.get("id", "")
    if "serves" not in fields or "tests" not in fields:
        return [Finding("RS12", path, "manifest needs `serves:` (workflow rows) and `tests:`")]
    listed, expected = inline_list(fields["serves"]), serves.get(module, [])
    if listed != expected:
        found.append(
            Finding(
                "RS12",
                path,
                f"serves must be {expected} (rows naming {module} in {WORKFLOW}; "
                "run `python tools/repo_lint.py --fix-serves`)",
            )
        )
    tests = inline_list(fields["tests"])
    found += [
        Finding("RS12", path, f"test file {t} does not exist")
        for t in tests
        if not t.startswith("tests/") or not (ROOT / t).is_file()
    ]
    if not tests and has_code:
        found.append(Finding("RS12", path, "a folder with code lists at least one test file"))
    if "**Purpose.**" not in (ROOT / path).read_text(encoding="utf-8"):
        found.append(Finding("RS12", path, "body has no **Purpose.** sentence"))
    return found


def check_context(files: list[str]) -> list[Finding]:
    """RS12: folder READMEs exist; src manifests carry serves, tests and a purpose."""
    found, serves = check_folders(files), workflow_serves()
    for path in (p for p in files if p.startswith("src/hangar/") and p.endswith("/README.md")):
        fields = front_matter(ROOT / path)
        folder = str(Path(path).parent)
        has_code = any(
            str(Path(p).parent) == folder and p.endswith(".py") and not p.endswith("__init__.py")
            for p in files
        )
        if fields is None:
            if has_code and folder not in PACKAGE_ROOTS:
                found.append(Finding("RS12", path, "a folder with code needs a manifest (D8)"))
            continue
        found += check_manifest(path, fields, serves, has_code=has_code)
    return found


def fix_serves(files: list[str]) -> int:
    """Rewrite every src manifest's `serves:` line from the workflow sheet."""
    serves, changed = workflow_serves(), 0
    for path in (p for p in files if p.startswith("src/hangar/") and p.endswith("/README.md")):
        fields = front_matter(ROOT / path)
        if fields is None or "id" not in fields:
            continue
        line = f"serves: [{', '.join(serves.get(fields['id'], []))}]"
        text = (ROOT / path).read_text(encoding="utf-8")
        new = re.sub(r"^serves:.*$", line, text, count=1, flags=re.MULTILINE)
        if "serves" not in fields:
            new = re.sub(r"^(spec:.*)$", rf"\1\n{line}", text, count=1, flags=re.MULTILINE)
        if new != text:
            (ROOT / path).write_text(new, encoding="utf-8")
            changed += 1
    sys.stdout.write(f"repo_lint: rewrote serves in {changed} manifests\n")
    return 0


def main() -> int:
    """Run every check, print findings and return the exit status."""
    files = tracked_files()
    if "--fix-serves" in sys.argv[1:]:
        return fix_serves(files)
    findings = [
        *check_doc_set(files),
        *check_links(files),
        *check_budgets(files),
        *check_decisions(files),
        *check_tests(files),
        *check_context(files),
    ]
    warnings = [f for f in findings if f.warning]
    for finding in warnings:
        sys.stdout.write(f"WARN  {finding}\n")
    errors = [f for f in findings if not f.warning and (f.code, f.path) not in DEBT]
    debts = [f for f in findings if (f.code, f.path) in DEBT]
    for finding in debts:
        sys.stdout.write(f"debt  {finding} ({DEBT[(finding.code, finding.path)]})\n")
    for finding in errors:
        sys.stdout.write(f"ERROR {finding}\n")
    stale = set(DEBT) - {(f.code, f.path) for f in debts}
    for code, path in sorted(stale):
        sys.stdout.write(f"ERROR {code} {path}: fixed, remove it from DEBT in tools/repo_lint.py\n")
    sys.stdout.write(
        f"repo_lint: {len(errors) + len(stale)} errors, {len(warnings)} warnings, {len(debts)} debts\n"
    )
    return 1 if errors or stale else 0


if __name__ == "__main__":
    raise SystemExit(main())
