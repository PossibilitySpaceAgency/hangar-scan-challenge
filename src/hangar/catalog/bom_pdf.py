"""Render a BOM dict (hangar.catalog.bom.build_bom) as the challenge's BOM PDF.

Layout follows the sample BOM's format: summary boxes, grouped lines with subtotals,
premium justifications in the Notes column, assumptions and exclusions, then the system
write-up. Presentation only; every number comes from the BOM dict.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

INK = colors.HexColor("#1d2433")
MUTED = colors.HexColor("#5b6475")
RULE = colors.HexColor("#c9ced8")
BAND = colors.HexColor("#eef1f6")
COLS = (
    ("ITEM", 34),
    ("MAKE AND MODEL", 44),
    ("QTY", 11),
    ("UNIT PRICE", 27),
    ("EXTENDED", 21),
    ("BASIS", 18),
    ("SOURCE", 26),
    ("NOTES", 78),
)


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()["BodyText"]

    def mk(name: str, **kw: Any) -> ParagraphStyle:
        kw.setdefault("textColor", INK)
        return ParagraphStyle(name, parent=base, **kw)

    return {
        "title": mk("title", fontName="Helvetica-Bold", fontSize=15, leading=19),
        "intro": mk("intro", fontSize=8.5, leading=11, textColor=MUTED),
        "cell": mk("cell", fontSize=7, leading=8.6),
        "small": mk("small", fontSize=6.3, leading=7.6, textColor=MUTED),
        "num": mk("num", fontSize=7, leading=8.6, alignment=2),
        "head": mk("head", fontName="Helvetica-Bold", fontSize=6.5, leading=8, textColor=MUTED),
        "group": mk("group", fontName="Helvetica-Bold", fontSize=8, leading=10),
        "h2": mk("h2", fontName="Helvetica-Bold", fontSize=11, leading=14, spaceBefore=8),
        "body": mk("body", fontSize=8.5, leading=11.5),
        "boxlabel": mk("boxlabel", fontName="Helvetica-Bold", fontSize=6.5, textColor=MUTED),
        "boxvalue": mk("boxvalue", fontName="Helvetica-Bold", fontSize=13, leading=16),
    }


def usd(x: float | None) -> str:
    return "" if x is None else f"${x:,.0f}"


def _p(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(text).replace("\n", "<br/>"), style)


def _summary_boxes(bom: dict[str, Any], st: dict[str, ParagraphStyle]) -> Table:
    t = bom["total_usd"]
    npp = bom["no_public_price"]
    n = bom["sensor_count"]
    cells = [
        ("POINT ESTIMATE", usd(t["point"])),
        ("RANGE", f"{usd(t['low'])} to {usd(t['high'])}"),
        ("LINE ITEMS", str(bom["line_count"])),
        ("NO PUBLIC PRICE", f"{npp['lines']} lines, {npp['share_of_value']:.0%} of the value"),
        (
            "PERCEPTION SENSORS",
            f"{n['yes']:g} of 20" + (f" (+{n['unclear']:g} unclear)" if n["unclear"] else ""),
        ),
    ]
    row = [[_p(label, st["boxlabel"]), _p(value, st["boxvalue"])] for label, value in cells]
    tbl = Table([row], colWidths=[52 * mm] * len(cells))
    tbl.setStyle(
        TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)])
    )
    return tbl


def _notes(d: dict[str, Any]) -> str:
    parts = []
    if d["justification"]:
        parts.append(f"Justification: {d['justification']}")
    if d["note"]:
        parts.append(d["note"])
    pr = d["price"]
    if pr and pr.get("note"):
        parts.append(f"Price: {pr['note']}")
    if pr and pr.get("range_rule", "catalogue") != "catalogue":
        parts.append(f"Range: {pr['range_rule']}.")
    if not pr:
        parts.append(f"UNPRICED: {d['price_issue']}")
    return "\n\n".join(parts)


def _line_row(d: dict[str, Any], st: dict[str, ParagraphStyle]) -> list[Any]:
    pr = d["price"]
    unit = ""
    if pr:
        per = "" if pr["unit"] == "each" else f" {pr['unit']}"
        unit = f"{usd(pr['point_usd'])}{per}\n{usd(pr['low_usd'])} to {usd(pr['high_usd'])}"
    ext = usd(d["extended_usd"]["point"]) if d["extended_usd"] else "-"
    return [
        _p(d["item"], st["cell"]),
        _p(f"{d['make']}\n{d['model']}", st["cell"]),
        _p(f"{d['qty']:g}", st["num"]),
        _p(unit, st["num"]),
        _p(ext, st["num"]),
        _p(pr["basis"] if pr else "unpriced", st["cell"]),
        _p(d["source"], st["small"]),
        _p(_notes(d), st["small"]),
    ]


def _bom_table(bom: dict[str, Any], st: dict[str, ParagraphStyle]) -> Table:
    rows: list[list[Any]] = [[_p(h, st["head"]) for h, _ in COLS]]
    style = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, INK),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
    ]
    for g in bom["groups"]:
        if not g["lines"]:
            continue
        rows.append([_p(g["title"].upper(), st["group"])] + [""] * (len(COLS) - 1))
        style += [
            ("SPAN", (0, len(rows) - 1), (-1, len(rows) - 1)),
            ("BACKGROUND", (0, len(rows) - 1), (-1, len(rows) - 1), BAND),
        ]
        for d in g["lines"]:
            rows.append(_line_row(d, st))
            style.append(("LINEBELOW", (0, len(rows) - 1), (-1, len(rows) - 1), 0.3, RULE))
        s = g["subtotal_usd"]
        rows.append(
            [
                _p(f"Subtotal, {g['title'].lower()}", st["group"]),
                "",
                "",
                "",
                _p(usd(s["point"]), st["num"]),
                _p(f"Range {usd(s['low'])} to {usd(s['high'])}", st["cell"]),
                "",
                "",
            ]
        )
        style += [
            ("SPAN", (0, len(rows) - 1), (3, len(rows) - 1)),
            ("SPAN", (5, len(rows) - 1), (-1, len(rows) - 1)),
            ("LINEBELOW", (0, len(rows) - 1), (-1, len(rows) - 1), 0.8, INK),
        ]
    t = bom["total_usd"]
    rows.append(
        [
            _p("TOTAL", st["group"]),
            "",
            "",
            "",
            _p(usd(t["point"]), st["num"]),
            _p(f"Range {usd(t['low'])} to {usd(t['high'])}", st["cell"]),
            "",
            "",
        ]
    )
    style += [
        ("SPAN", (0, len(rows) - 1), (3, len(rows) - 1)),
        ("SPAN", (5, len(rows) - 1), (-1, len(rows) - 1)),
        ("BACKGROUND", (0, len(rows) - 1), (-1, len(rows) - 1), BAND),
    ]
    tbl = Table(rows, colWidths=[w * mm for _, w in COLS], repeatRows=1)
    tbl.setStyle(TableStyle(style))
    return tbl


def _section(heading: str, paras: list[str], st: dict[str, ParagraphStyle]) -> list[Any]:
    out: list[Any] = [_p(heading, st["h2"])]
    out += [_p(t, st["body"]) for t in paras]
    return out


def _footer(bom: dict[str, Any]) -> Callable[[Any, Any], None]:
    text = f"Hangar Scan Challenge BOM: {bom['title']} ({bom['assembly']}). Prices are estimates, not quotes."

    def draw(canvas: Any, doc: Any) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 6.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(12 * mm, 8 * mm, text)
        canvas.drawRightString(doc.pagesize[0] - 12 * mm, 8 * mm, f"Page {doc.page}")
        canvas.restoreState()

    return draw


def render_pdf(bom: dict[str, Any], out: Path) -> Path:
    """Write the BOM PDF and return its path."""
    st = _styles()
    doc = SimpleDocTemplate(
        str(out),
        pagesize=landscape(letter),
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=11 * mm,
        bottomMargin=14 * mm,
        title=f"BOM: {bom['title']}",
    )
    story: list[Any] = [
        _p(f"Hangar Scan Challenge: bill of materials. {bom['title']}", st["title"]),
        _p(
            f"{bom['summary']} Prices are in USD, estimates from public sources, not quotes. "
            f"Premium items give their justification in the Notes column. The system write-up is at "
            f"the end. Date: {bom['date']}. Stage: {bom['stage']}.",
            st["intro"],
        ),
        Spacer(0, 4 * mm),
        _summary_boxes(bom, st),
        Spacer(0, 4 * mm),
        _bom_table(bom, st),
    ]
    if bom["unpriced_lines"]:
        story += _section("Unpriced lines", [", ".join(bom["unpriced_lines"])], st)
    story += _section("Assumptions", bom["assumptions"] or ["None stated."], st)
    story += _section("Exclusions", bom["exclusions"] or ["None stated."], st)
    if bom["writeup"]:
        story.append(_p("System write-up", st["title"]))
        for sec in bom["writeup"]:
            story.append(KeepTogether(_section(sec["heading"], sec["body"].split("\n\n"), st)))
    footer = _footer(bom)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out
