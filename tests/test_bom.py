"""Assemblies, BOM totals, sensor config and compliance, from the catalogue alone."""

import csv
import io

import pytest

from hangar.catalog import (
    CatalogError,
    bom_csv,
    build_bom,
    compliance,
    list_assemblies,
    load_assembly,
    load_catalog,
    sensor_config,
)
from hangar.catalog.products import form_price


def write(tmp_path, name, body):
    p = tmp_path / f"{name}.toml"
    p.write_text('schema = "hsc.assembly/1"\n' + body)
    return str(p)


BASE = """
id = "t"
[[group]]
id = "g"
title = "Group"
"""


def test_catalogue_ids_unique_and_assemblies_load():
    cat = load_catalog()
    assert len(cat) > 150
    names = list_assemblies()
    assert names and not any(n.startswith("_") for n in names)
    for n in names:
        asm = load_assembly(n, cat)
        bom = build_bom(asm)
        assert bom["line_count"] == len(asm.lines)
        assert compliance(asm)["status"] != "fail", n


def test_extends_merges_groups_and_lines():
    asm = load_assembly("hybrid-drone-ground")
    groups = [g for g, _ in asm.groups]
    assert "discovery" in groups and "ground" in groups and "air" in groups
    refs = {ln.ref for ln in asm.lines}
    assert {"axis-q1809-le", "trimble-x7", "dji-zenmuse-p1"} <= refs
    assert [h for h, _ in asm.writeup] == ["Architecture (draft)"]  # child write-up wins


def test_totals_add_up(tmp_path):
    path = write(
        tmp_path,
        "t",
        BASE
        + """
[[line]]
group = "g"
ref = "realsense-d455"
qty = 3
[[line]]
group = "g"
make = "Acme"
model = "Bracket"
qty = 2
price = { point_usd = 100, low_usd = 50, high_usd = 200, basis = "estimate", src = "estimate, see note" }
""",
    )
    bom = build_bom(load_assembly(path))
    d455 = bom["groups"][0]["lines"][0]
    pt = d455["price"]["point_usd"]
    assert bom["total_usd"]["point"] == pytest.approx(3 * pt + 200)
    assert bom["total_usd"]["low"] == pytest.approx(3 * pt * 0.9 + 100)  # list: +/-10 %
    assert bom["sensor_count"]["yes"] == 3
    rows = list(csv.DictReader(io.StringIO(bom_csv(bom))))
    assert [r["item"] for r in rows][1] == "Bracket"


def test_unpriced_and_unjustified_premium_fail_only_at_submission(tmp_path):
    body = """
[[line]]
group = "g"
ref = "leica-blk-arc"
qty = 1
[[line]]
group = "g"
ref = "boston-dynamics-spot"
qty = 1
"""
    research = compliance(load_assembly(write(tmp_path, "r", BASE + body)))
    status = {c["id"]: c["status"] for c in research["checks"]}
    assert status["R13-priced"] == "warn" and status["R13-premium"] == "warn"
    sub = compliance(load_assembly(write(tmp_path, "s", 'stage = "submission"\n' + BASE + body)))
    status = {c["id"]: c["status"] for c in sub["checks"]}
    assert sub["status"] == "fail" and status["R13-priced"] == "fail"


def test_sensor_limit_always_fails(tmp_path):
    body = '\n[[line]]\ngroup = "g"\nref = "realsense-d455"\nqty = 21\n'
    c = compliance(load_assembly(write(tmp_path, "x", BASE + body)))
    assert c["status"] == "fail"


def test_bad_lines_raise(tmp_path):
    for body in (
        '\n[[line]]\ngroup = "g"\nref = "no-such-product"\nqty = 1\n',
        '\n[[line]]\ngroup = "g"\nref = "leica-rtc360"\nqty = 1\n',  # rejected in the catalogue
        '\n[[line]]\ngroup = "nope"\nref = "realsense-d455"\nqty = 1\n',
    ):
        with pytest.raises(CatalogError):
            load_assembly(write(tmp_path, "b", BASE + body))


def test_sensor_config_has_rule2_fields():
    cfg = sensor_config(load_assembly("ground-legged-tls"))
    x7 = next(s for s in cfg["sensors"] if s["ref"] == "trimble-x7")
    assert x7["datasheet"].startswith("http")
    assert x7["rows"].get("noise") or x7["rows"].get("accuracy")
    spot = next(p for p in cfg["platforms"] if p["ref"] == "boston-dynamics-spot")
    assert {"battery_h", "charge_h"} <= set(spot["values"])


def test_price_range_rules():
    p, _ = form_price({"point_usd": 100, "basis": "distributor", "src": "https://x"}, "t")
    assert p and (p.low, p.high) == (85, 115)
    p, _ = form_price({"point_usd": 100, "basis": "list", "src": "x", "note": "snippet"}, "t")
    assert p and (p.low, p.high) == (80, 120)
    p, why = form_price({"basis": "quote-required", "src": "x"}, "t")
    assert p is None and "no number" in why


def test_pdf_renders(tmp_path):
    pytest.importorskip("reportlab")
    from hangar.catalog.bom_pdf import render_pdf

    out = render_pdf(build_bom(load_assembly("drone-photogrammetry")), tmp_path / "bom.pdf")
    assert out.read_bytes()[:5] == b"%PDF-"


def test_catalog_export_keeps_grades_and_prices():
    from hangar.catalog.products import catalog_export

    out = catalog_export(load_catalog())
    by_id = {p["id"]: p for p in out["products"]}
    spot = by_id["boston-dynamics-spot"]
    assert spot["kind"] == "platform" and spot["values"]["battery_h"]["grade"] == "spec"
    assert spot["price"]["point_usd"] == 74500
    assert by_id["leica-blk-arc"]["price"] is None and by_id["leica-blk-arc"]["price_issue"]


def test_price_confidence_tiers():
    def tier(**kw):
        p, _ = form_price({"point_usd": 1, "src": "https://x", **kw}, "t", "2026-12-17")
        return p.confidence if p else None

    assert tier(basis="list") == "published"
    assert tier(basis="distributor", note="search snippet") == "unverified"
    assert tier(basis="list", date="2020-06-16") == "dated"
    assert tier(basis="secondhand") == "market"
    assert tier(basis="estimate") == "placeholder"
    bom = build_bom(load_assembly("ground-legged-tls"))
    c = bom["confidence_usd"]
    assert sum(v for k, v in c.items() if k != "unpriced_lines") == pytest.approx(
        bom["total_usd"]["point"]
    )


def test_battery_kinds_agree_with_validator():
    import importlib.util

    from hangar.catalog.bom import BATTERY_KINDS

    spec = importlib.util.spec_from_file_location("validate", "config/validate.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.BATTERY_KINDS == BATTERY_KINDS


def test_image_passes_through_to_export():
    from hangar.catalog.products import Product, product_dict

    img = {"url": "https://x/a.jpg", "license": "CC-BY-4.0", "src": "https://x"}
    p = Product("p", "component", {"make": "A", "model": "B", "image": img})
    assert product_dict(p)["image"] == img


def test_writeup_file_used_when_assembly_has_none(tmp_path):
    shared = tmp_path / "writeup.toml"
    shared.write_text('[[writeup]]\nheading = "Shared"\nbody = "From the shared file."\n')
    asm = load_assembly(write(tmp_path, "w", f'writeup_file = "{shared}"\n' + BASE))
    assert asm.writeup == [("Shared", "From the shared file.")]
    own = f'writeup_file = "{shared}"\n' + BASE + '[[writeup]]\nheading = "Own"\nbody = "x"\n'
    assert load_assembly(write(tmp_path, "o", own)).writeup == [("Own", "x")]
    missing = f'writeup_file = "{tmp_path / "none.toml"}"\n' + BASE
    assert load_assembly(write(tmp_path, "m", missing)).writeup == []
