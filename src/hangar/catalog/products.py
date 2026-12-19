"""One lookup over the three catalogue files (sensors, platforms, components) and the price
rules that turn a catalogue price into a BOM unit price with a range.

Catalog part: reads config/*.toml only. Never fills a missing number; a price it cannot form
comes back as None with the reason.
"""

from __future__ import annotations

import datetime as dt
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hangar.catalog.sensors import ROOT, CatalogError

CATALOG_FILES = {
    "sensor": ROOT / "config/sensors.toml",
    "platform": ROOT / "config/platforms.toml",
    "component": ROOT / "config/components.toml",
}

# Default half-width of the price range when the catalogue gives only a point value.
# Convention (hardware lead, 2026-12-17), after GMR's sample BOM: one distributor price
# +/-15 %, a snippet-only price +/-20 %. The other bases are our own judgement.
DEFAULT_SPREAD = {
    "list": 0.10,
    "distributor": 0.15,
    "secondhand": 0.30,
    "estimate": 0.30,
    "rental": 0.20,
}
SNIPPET_SPREAD = 0.20
STALE_DAYS = 365


def _date(iso: str) -> dt.date | None:
    try:
        return dt.date.fromisoformat(iso if len(iso) > 7 else f"{iso}-01")
    except ValueError:
        return None


def _age_days(iso: str, as_of: str) -> int:
    """Days from a price date to the as-of date (ISO, YYYY-MM-DD or YYYY-MM); 0 when either
    is missing or unparseable, so a result never depends on the day it was built."""
    d, ref = _date(iso), _date(as_of)
    return (ref - d).days if d and ref else 0


@dataclass(frozen=True)
class Product:
    """A catalogue entry of any kind, with its raw table."""

    id: str
    kind: str
    """sensor | platform | component"""
    entry: dict[str, Any]

    @property
    def label(self) -> str:
        return f"{self.entry.get('make', '')} {self.entry.get('model', '')}".strip()

    @property
    def subtype(self) -> str:
        """Sensor modality, or platform or component kind."""
        return str(self.entry.get("modality") or self.entry.get("kind") or "")

    @property
    def counts_toward_20(self) -> str:
        return str(self.entry.get("counts_toward_20", "no")) if self.kind == "sensor" else "no"


@dataclass(frozen=True)
class Price:
    """A BOM unit price in USD with its range and where it came from."""

    point: float
    low: float
    high: float
    basis: str
    src: str
    note: str
    unit: str = "each"
    range_rule: str = "catalogue"

    date: str = ""
    as_of: str = ""
    """Reference date for the dated tier: the assembly's date, or the catalogue's latest price."""

    @property
    def confidence(self) -> str:
        """Display tier (convention agreed with the UI spec): placeholder (estimate or
        quote-required), market (secondhand or rental), unverified (seen only in a search
        snippet), dated (a published price over a year old), else published."""
        if self.basis in {"estimate", "quote-required"}:
            return "placeholder"
        if self.basis in {"secondhand", "rental"}:
            return "market"
        if "snippet" in (self.src + self.note).lower():
            return "unverified"
        if _age_days(self.date, self.as_of) > STALE_DAYS:
            return "dated"
        return "published"

    def to_dict(self) -> dict[str, Any]:
        return {
            "point_usd": self.point,
            "low_usd": self.low,
            "high_usd": self.high,
            "basis": self.basis,
            "src": self.src,
            "note": self.note,
            "unit": self.unit,
            "range_rule": self.range_rule,
            "date": self.date,
            "confidence": self.confidence,
            "as_of": self.as_of,
        }


def load_catalog(files: dict[str, Path] | None = None) -> dict[str, Product]:
    """Every catalogue entry keyed by id. Ids are unique across all three files."""
    out: dict[str, Product] = {}
    for kind, path in (files or CATALOG_FILES).items():
        if not Path(path).exists():
            continue
        with open(path, "rb") as f:
            data = tomllib.load(f)
        for e in data.get(kind, []):
            pid = e.get("id")
            if not pid:
                raise CatalogError(f"{path}: {kind} entry without id")
            if pid in out:
                raise CatalogError(f"duplicate catalogue id {pid!r}")
            out[pid] = Product(pid, kind, e)
    return out


def form_price(raw: dict[str, Any] | None, where: str, as_of: str = "") -> tuple[Price | None, str]:
    """A catalogue or assembly price table -> Price, or (None, reason)."""
    if not raw:
        return None, f"{where}: no price in the catalogue"
    basis = str(raw.get("basis", ""))
    if "point_usd" not in raw:
        return None, f"{where}: basis {basis!r} with no number"
    pt = float(raw["point_usd"])
    src = str(raw.get("src", ""))
    note = str(raw.get("note", ""))
    lo, hi = raw.get("low_usd"), raw.get("high_usd")
    rule = "catalogue"
    if lo is None or hi is None:
        snippet = "snippet" in (src + note).lower()
        spread = SNIPPET_SPREAD if snippet else DEFAULT_SPREAD.get(basis, 0.30)
        rule = f"+/-{round(spread * 100)} % ({'snippet' if snippet else basis})"
        lo = round(pt * (1 - spread), 2) if lo is None else lo
        hi = round(pt * (1 + spread), 2) if hi is None else hi
    lo, hi = float(lo), float(hi)
    if not lo <= pt <= hi:
        raise CatalogError(f"{where}: price low <= point <= high violated")
    unit = str(raw.get("unit", "each"))
    date = str(raw.get("date", ""))
    return Price(pt, lo, hi, basis, src, note, unit, rule, date, as_of), ""


CATALOG_SCHEMA = "hsc.catalog/1"
IDENTITY_KEYS = (
    "make",
    "model",
    "status",
    "why",
    "roles",
    "counts_toward_20",
    "product_url",
    "datasheet",
    "model_3d",
    "image",
    "notes",
    "gaps",
    "compat",
    "derate",
)


def latest_price_date(catalog: dict[str, Product]) -> str:
    """The newest price date in the catalogue: the as-of date for catalogue-wide tiers."""
    dates = [str((p.entry.get("price") or {}).get("date", "")) for p in catalog.values()]
    return max((d for d in dates if _date(d)), default="")


def product_dict(p: Product, as_of: str = "") -> dict[str, Any]:
    """One product for a viewer: identity, every graded value, condition rows, and the BOM
    unit price formed by the same rules the BOM uses."""
    e = p.entry
    price, issue = form_price(e.get("price"), p.id, as_of)
    values = {k: v for k, v in e.items() if isinstance(v, dict) and "v" in v}
    rows = {
        k: v
        for k, v in e.items()
        if isinstance(v, list) and v and all(isinstance(x, dict) for x in v)
    }
    return {
        "id": p.id,
        "kind": p.kind,
        "subtype": p.subtype,
        **{k: e[k] for k in IDENTITY_KEYS if k in e},
        "values": values,
        "rows": rows,
        "price_raw": e.get("price"),
        "price": price.to_dict() if price else None,
        "price_issue": issue,
    }


def catalog_export(catalog: dict[str, Product]) -> dict[str, Any]:
    """The whole catalogue as one JSON-ready dict (hsc.catalog/1)."""
    as_of = latest_price_date(catalog)
    return {
        "schema": CATALOG_SCHEMA,
        "grades": ["spec", "vendor", "third-party", "derived", "assumption", "measured"],
        "as_of": as_of,
        "products": [product_dict(p, as_of) for p in catalog.values()],
    }
