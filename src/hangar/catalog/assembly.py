"""Assemblies: a candidate system as catalogue products, quantities and groups.

An assembly TOML (config/assemblies/<id>.toml) is the one hardware definition that the BOM,
the sensor config file and the simulator read. Catalog part: config files only.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from hangar.catalog.products import Price, Product, form_price, load_catalog
from hangar.catalog.sensors import ROOT, CatalogError

ASSEMBLY_DIR = ROOT / "config/assemblies"
ASSEMBLY_SCHEMA = "hsc.assembly/1"
STAGES = ("research", "submission")


@dataclass(frozen=True)
class Line:
    """One BOM line: a catalogue product (or a custom item) times a quantity."""

    group: str
    item: str
    qty: float
    product: Product | None
    custom: dict[str, Any]
    """make, model, and a price table for an item with no catalogue entry."""
    price: Price | None
    price_issue: str
    role: str = ""
    vehicle: str = ""
    """The platform unit this line rides on or is (for sensors and platforms)."""
    justification: str = ""
    note: str = ""

    @property
    def ref(self) -> str:
        return self.product.id if self.product else ""

    @property
    def make_model(self) -> tuple[str, str]:
        if self.product:
            e = self.product.entry
            return str(e.get("make", "")), str(e.get("model", ""))
        return str(self.custom.get("make", "")), str(self.custom.get("model", ""))


@dataclass(frozen=True)
class Assembly:
    """A candidate system: groups of BOM lines plus the text around them."""

    id: str
    title: str
    stage: str
    summary: str
    date: str
    groups: list[tuple[str, str]]
    """(group id, title), in BOM order."""
    lines: list[Line]
    assumptions: list[str] = field(default_factory=list)
    exclusions: list[str] = field(default_factory=list)
    writeup: list[tuple[str, str]] = field(default_factory=list)
    """(heading, body) sections appended to the BOM PDF."""
    installation: str = ""
    """Path of the fixed-sensor layout (poses) this assembly pairs with, carried into bom.json."""


def assembly_path(name: str) -> Path:
    p = Path(name)
    if p.suffix == ".toml" and p.exists():
        return p
    return ASSEMBLY_DIR / f"{name}.toml"


def _line(raw: dict[str, Any], catalog: dict[str, Product], aid: str, as_of: str) -> Line:
    where = f"assembly {aid} line {raw.get('item') or raw.get('ref')!r}"
    if "group" not in raw or "qty" not in raw:
        raise CatalogError(f"{where}: needs group and qty")
    ref = raw.get("ref")
    product = None
    custom: dict[str, Any] = {}
    if ref:
        if ref not in catalog:
            raise CatalogError(f"{where}: {ref!r} is not in the catalogue")
        product = catalog[ref]
        if product.entry.get("status") == "rejected":
            raise CatalogError(f"{where}: {ref!r} is rejected in the catalogue")
        price_raw = raw.get("price") or product.entry.get("price")
    else:
        custom = {k: raw[k] for k in ("make", "model") if k in raw}
        if "model" not in custom:
            raise CatalogError(f"{where}: a line without ref needs make and model")
        price_raw = raw.get("price")
    price, issue = form_price(price_raw, where, as_of)
    item = str(raw.get("item") or (product.label if product else custom.get("model", "")))
    return Line(
        group=str(raw["group"]),
        item=item,
        qty=float(raw["qty"]),
        product=product,
        custom=custom,
        price=price,
        price_issue=issue,
        role=str(raw.get("role", "")),
        vehicle=str(raw.get("vehicle", "")),
        justification=str(raw.get("justification", "")).strip(),
        note=str(raw.get("note", "")).strip(),
    )


def read_raw(name: str, seen: tuple[str, ...] = ()) -> dict[str, Any]:
    """The assembly table with `extends` applied: the parent's groups and lines come first,
    the child's scalars and write-up win, and assumptions and exclusions concatenate."""
    path = assembly_path(name)
    with open(path, "rb") as f:
        raw = tomllib.load(f)
    parent = raw.get("extends")
    if not parent:
        return raw
    if parent in seen:
        raise CatalogError(f"{path}: extends cycle through {parent!r}")
    base = read_raw(str(parent), (*seen, name))
    merged = {k: v for k, v in base.items() if k not in {"id", "title", "summary", "stage"}}
    for k, v in raw.items():
        if k == "group":
            ids = {g["id"] for g in merged.get("group", [])}
            merged["group"] = merged.get("group", []) + [g for g in v if g["id"] not in ids]
        elif isinstance(v, list) and k in {"line", "assumptions", "exclusions"}:
            merged[k] = merged.get(k, []) + v
        else:
            merged[k] = v
    merged.pop("extends", None)
    return merged


def _writeup_file(rel: object) -> list[dict[str, Any]]:
    """[[writeup]] sections from a shared file (repo-relative); a file not yet written gives none."""
    if not rel:
        return []
    path = ROOT / str(rel)
    if not path.exists():
        return []
    with path.open("rb") as f:
        return list(tomllib.load(f).get("writeup", []))


def load_assembly(name: str, catalog: dict[str, Product] | None = None) -> Assembly:
    """Read config/assemblies/<name>.toml (or a path) and resolve every line."""
    path = assembly_path(name)
    raw = read_raw(name)
    if raw.get("schema") != ASSEMBLY_SCHEMA:
        raise CatalogError(f"{path}: schema must be {ASSEMBLY_SCHEMA!r}")
    aid = str(raw.get("id") or path.stem)
    stage = str(raw.get("stage", "research"))
    if stage not in STAGES:
        raise CatalogError(f"{path}: stage {stage!r} not in {STAGES}")
    catalog = load_catalog() if catalog is None else catalog
    groups = [(str(g["id"]), str(g.get("title", g["id"]))) for g in raw.get("group", [])]
    known = {g for g, _ in groups}
    date = str(raw.get("date", ""))
    lines = [_line(r, catalog, aid, date) for r in raw.get("line", [])]
    for ln in lines:
        if ln.group not in known:
            raise CatalogError(f"assembly {aid}: line {ln.item!r} names unknown group {ln.group!r}")
    writeup = [
        (str(s.get("heading", "")), str(s.get("body", "")).strip())
        for s in raw.get("writeup") or _writeup_file(raw.get("writeup_file"))
    ]
    return Assembly(
        id=aid,
        title=str(raw.get("title", aid)),
        stage=stage,
        summary=str(raw.get("summary", "")).strip(),
        date=date,
        groups=groups,
        lines=lines,
        assumptions=[str(a) for a in raw.get("assumptions", [])],
        exclusions=[str(a) for a in raw.get("exclusions", [])],
        writeup=writeup,
        installation=str(raw.get("installation", "")),
    )


def list_assemblies() -> list[str]:
    """Assembly ids; files starting with an underscore are bases for `extends` only."""
    return sorted(p.stem for p in ASSEMBLY_DIR.glob("*.toml") if not p.stem.startswith("_"))
