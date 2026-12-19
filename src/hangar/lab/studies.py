"""Read design study or offline exposure reports and describe their numeric arrays."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

if TYPE_CHECKING:
    from hangar.lab.server import Handler

EVALUATIONS = ("multiview", "painted", "occlusion")


def read(folder: Path, kind: str) -> dict[str, Any] | None:
    """Return an allowlisted report with concrete archive header metadata."""
    if kind not in (*EVALUATIONS, "exposure"):
        return None
    report, archive = folder / f"{kind}.json", folder / f"{kind}.npz"
    if not report.is_file() or report.resolve() != report:
        return None
    data = json.loads(report.read_text())
    if archive.is_file() and archive.resolve() == archive:
        arrays = {}
        with zipfile.ZipFile(archive) as z:
            for member in z.namelist():
                name = member.removesuffix(".npy")
                if not member.endswith(".npy") or not name.isidentifier():
                    continue
                with z.open(member) as f:
                    version = np.lib.format.read_magic(f)
                    if version == (1, 0):
                        shape, _, dtype = np.lib.format.read_array_header_1_0(f)
                    elif version == (2, 0):
                        shape, _, dtype = np.lib.format.read_array_header_2_0(f)
                    else:
                        continue
                if not dtype.hasobject:
                    arrays[name] = {"dtype": dtype.name, "shape": list(shape)}
        if data.get("arrays"):
            data["array_notes"] = data["arrays"]
        data["arrays"] = arrays
    else:
        data["arrays"] = {}
    return data


def route(h: Handler, seg: list[str]) -> None:
    kind = seg[0]
    if kind == "exposure" and len(seg) in (3, 4):
        folder, rest = h.case_folder(seg[1], seg[2]), seg[3:]
    elif kind in EVALUATIONS and len(seg) in (2, 3):
        folder, rest = h.store.folder("design", seg[1]), seg[2:]
    else:
        return h._404()
    if folder is None:
        return h._404()
    return _report(h, folder, kind, rest)


def _report(h: Handler, folder: Path, kind: str, rest: list[str]) -> None:
    report = read(folder, kind)
    if report is None:
        return h._404()
    if not rest:
        return h._json(report)
    name = rest[0]
    archive = folder / f"{kind}.npz"
    if (
        not name.endswith(".bin")
        or archive.resolve() != archive
        or name[:-4] not in report["arrays"]
    ):
        return h._404()
    return h._array(archive, name[:-4])
