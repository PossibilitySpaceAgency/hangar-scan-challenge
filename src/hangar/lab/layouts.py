"""Every installation layout file in the repo, and a design study launcher for one.

Claude UI stopgap (COLLAB U5): lets the Placement layout picker list layouts that have no
runs/design/<name> yet (for example agent research layouts) and start
`tools/design_study.py` for them. Reads files and starts one subprocess; computes nothing.
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from hangar.lab.server import Handler

REPO = Path(__file__).resolve().parents[3]
GLOBS = ("config/layouts/*.installation.json", "agents/research/*/layouts/*.installation.json")
_running: dict[str, subprocess.Popen[bytes]] = {}
_lock = threading.Lock()


def files() -> dict[str, Path]:
    """Layout name (the file's `name`, else its stem) to file, config first."""
    out: dict[str, Path] = {}
    for pattern in GLOBS:
        for path in sorted(REPO.glob(pattern)):
            try:
                name = json.loads(path.read_text()).get("name") or path.name.split(".")[0]
            except (OSError, ValueError):
                continue
            out.setdefault(str(name), path)
    return out


def listing(runs: Path) -> list[dict[str, Any]]:
    rows = []
    for name, path in files().items():
        proc = _running.get(name)
        rows.append(
            {
                "name": name,
                "file": str(path.relative_to(REPO)),
                "source": "config" if path.parts[-3] == "config" else path.parts[-3],
                "designed": (runs / "design" / name / "coverage.json").is_file(),
                "study": "running" if proc and proc.poll() is None else None,
            }
        )
    return rows


def start(name: str) -> dict[str, Any] | None:
    path = files().get(name)
    if path is None:
        return None
    with _lock:
        proc = _running.get(name)
        if proc is None or proc.poll() is not None:
            argv = [sys.executable, str(REPO / "tools/design_study.py"), str(path)]
            _running[name] = subprocess.Popen(  # noqa: S603 (fixed argv, whitelisted file)
                argv, cwd=REPO, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
    return {"name": name, "study": "running"}


def route_get(h: Handler) -> None:
    h._json(listing(h.store.runs))


def route_post(h: Handler, name: str) -> None:
    out = start(name)
    if out is None:
        return h._404("no such layout file")
    return h._json(out, 202)
