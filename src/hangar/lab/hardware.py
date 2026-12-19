"""Serve generated hardware files without importing the catalogue."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from hangar.lab.server import Handler

_FILES = {
    "bom.pdf": "application/pdf",
    "bom.csv": "text/csv",
    "bom.json": "application/json",
    "sensor-config.json": "application/json",
    "compliance.json": "application/json",
}


def _read(path: Path) -> dict[str, Any]:
    if path.resolve() != path or not path.is_file():
        return {}
    return json.loads(path.read_text())


def products(root: Path) -> list[dict[str, Any]]:
    return _read(root / "catalog.json").get("products", [])


def summary(index: dict[str, Any], revision: str) -> dict[str, Any]:
    """Only a unique catalog-issued binding may supply the selected totals."""
    matches = [
        row
        for row in index.get("assemblies", [])
        if isinstance(row, dict) and revision and row.get("revision_id") == revision
    ]
    row = matches[0] if len(matches) == 1 else {}
    price = row.get("total_usd") or {}
    count = row.get("sensor_count") or {}
    return {
        "revision_id": revision or None,
        "assembly": row.get("id"),
        "state": "current" if row else "unknown",
        "total_usd": price.get("point"),
        "low_usd": price.get("low"),
        "high_usd": price.get("high"),
        "min_confidence": row.get("min_confidence"),
        "sensor_count": count.get("yes"),
        "unclear": count.get("unclear"),
        "unpriced": row.get("unpriced"),
    }


def route(h: Handler, seg: list[str]) -> None:
    root = h.store.runs / "bom"
    if seg[0] == "catalog":
        value = next((p for p in products(root) if p["id"] == seg[1]), None)
        return h._json(value) if value else h._404()
    if len(seg) == 1:
        index = _read(root / "index.json")
        return h._json({**index, "summary": summary(index, h.parameter("revision_id"))})
    folder = root / seg[1]
    if len(seg) == 2:
        bom = _read(folder / "bom.json")
        exports = [
            name
            for name in ("bom.csv", "bom.pdf")
            if (folder / name).is_file() and (folder / name).resolve() == folder / name
        ]
        return (
            h._json({**bom, "exports": exports, "compliance": _read(folder / "compliance.json")})
            if bom
            else h._404()
        )
    file = folder / seg[2]
    if len(seg) == 3 and file.name in _FILES and file.resolve() == file:
        return h._file(file, _FILES[file.name])
    return h._404()
