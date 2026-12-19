#!/usr/bin/env python3
"""Build the clean public submission repo (D21) from a ref of this private repo.

Copies every file tracked at --ref, minus the exclusions in tools/submission/export.toml,
into a new folder with a fresh Git history of one commit. Fails if any exported file
matches a secret pattern or contains the committer's own email address. Then, with
--check, runs the repo's own gate in the export: `uv sync --locked` and `tools/check.sh`
(the same standards as here), plus the rules audit.

    python tools/submission/export_repo.py --out ../hangar-scan-submission
    python tools/submission/export_repo.py --out /tmp/sub --ref origin/main --check

It never pushes. Creating and pushing the public repository is the project lead's step (outreach).
"""

from __future__ import annotations

import argparse
import fnmatch
import io
import re
import subprocess
import sys
import tarfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "tools/submission/export.toml"
MESSAGE = "Hangar Scan Challenge submission\n\nExported from the private development repo.\n"
# Public author of the export commit: the GitHub noreply address (project lead, project chat 12/18
# 15:19 PT: "Keep map, switch to noreply"), so the personal email never reaches the public history.
AUTHOR = ("PossibilitySpaceAgency", "225457251+PossibilitySpaceAgency@users.noreply.github.com")


def _git(*args: str, cwd: Path = ROOT) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                          text=True).stdout  # fmt: skip


def _members(ref: str) -> tarfile.TarFile:
    raw = subprocess.run(["git", "archive", "--format=tar", ref], cwd=ROOT, check=True,
                         capture_output=True).stdout  # fmt: skip
    return tarfile.open(fileobj=io.BytesIO(raw))


def _excluded(path: str, globs: list[str]) -> bool:
    return any(fnmatch.fnmatch(path, g) for g in globs)


def _secret_patterns(config: dict) -> list[re.Pattern[bytes]]:
    pats = [re.compile(p.encode()) for p in config.get("secrets", {}).get("patterns", [])]
    email = subprocess.run(["git", "config", "user.email"], cwd=ROOT, capture_output=True,
                           text=True).stdout.strip()  # fmt: skip
    if email:  # held in memory only; never printed
        pats.append(re.compile(re.escape(email.encode()), re.I))
    return pats


def export(ref: str, out: Path) -> tuple[int, list[str], list[str]]:
    """Write the export; return (files written, excluded paths, files with secrets)."""
    config = tomllib.loads(CONFIG.read_text())
    globs = config.get("exclude", [])
    keep = config.get("keep", [])
    private = config.get("private", [])
    secrets = _secret_patterns(config)
    written, skipped, leaks = 0, [], []
    with _members(ref) as tar:
        for m in tar.getmembers():
            if not m.isfile():
                continue
            dropped = _excluded(m.name, globs) and not _excluded(m.name, keep)
            if dropped or _excluded(m.name, private):
                skipped.append(m.name)
                continue
            data = tar.extractfile(m).read()  # type: ignore[union-attr]
            if any(p.search(data) for p in secrets):
                leaks.append(m.name)
                continue
            dest = out / m.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            dest.chmod(m.mode & 0o777)
            written += 1
    return written, skipped, leaks


def commit(out: Path, ref: str) -> None:
    """Fresh history: one commit that records the source ref."""
    source = _git("rev-parse", "--short", ref).strip()
    _git("init", "-q", "-b", "main", cwd=out)
    _git("config", "user.name", AUTHOR[0], cwd=out)
    _git("config", "user.email", AUTHOR[1], cwd=out)
    _git("add", "-A", cwd=out)
    _git("commit", "-q", "-m", MESSAGE + f"Source commit: {source}\n", cwd=out)


def check(out: Path) -> int:
    """Run the export's own gate. Returns the first failing exit code, else 0."""
    steps = [
        ["uv", "sync", "--locked"],
        ["uv", "run", "--locked", "sh", "tools/check.sh"],
        ["uv", "run", "--locked", "python", "tools/submission/rules_audit.py"],
    ]
    for argv in steps:
        print("$", " ".join(argv), flush=True)
        code = subprocess.run(argv, cwd=out).returncode
        if code:
            return code
    return 0


def main() -> int:
    """CLI entry point."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--out", type=Path, required=True, help="new folder (must not exist)")
    ap.add_argument("--ref", default="HEAD", help="commit to export (default HEAD)")
    ap.add_argument("--check", action="store_true", help="run check.sh and the rules audit there")
    a = ap.parse_args()
    if a.out.exists():
        ap.error(f"{a.out} exists; pick a new folder")
    a.out.mkdir(parents=True)
    written, skipped, leaks = export(a.ref, a.out)
    print(f"exported {written} files from {a.ref}; excluded {len(skipped)}:")
    for path in skipped:
        print("  -", path)
    if leaks:
        print("REFUSED: secret or personal pattern found in:", *leaks, sep="\n  ")
        return 2
    commit(a.out, a.ref)
    print(f"fresh repository with one commit at {a.out}")
    return check(a.out) if a.check else 0


if __name__ == "__main__":
    sys.exit(main())
