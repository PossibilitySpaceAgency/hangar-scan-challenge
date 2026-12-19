"""BOM, sensor config and compliance report from one assembly.

Everything here is a pure function of the catalogue and the assembly (price tiers age
against the assembly's own date, not today), so changing a product
in an assembly changes its cost, sensor count and sensor config together.
"""

from __future__ import annotations

import csv
import io
from typing import Any

from hangar.catalog.assembly import Assembly, Line
from hangar.catalog.products import Product

BOM_SCHEMA = "hsc.bom/1"
SENSOR_CONFIG_SCHEMA = "hsc.sensor-config/1"
COMPLIANCE_SCHEMA = "hsc.compliance/1"
SENSOR_LIMIT = 20
PREMIUM_USD = 10_000.0
"""Convention (hardware lead): a line at or above this unit or extended price is premium and
needs a justification (challenge Rule 13 asks for justifications without a threshold)."""
IMAGING = {"area-camera", "photogrammetry-camera", "tracking-camera"}
"""Image sensors state resolution and pixel pitch; their noise model lives in the sim profile."""
BATTERY_KINDS = {"amr", "legged", "drone", "lift", "humanoid", "mobile-manipulator"}
"""Rule 3 battery kinds; must equal config/validate.py BATTERY_KINDS (tests/test_bom.py)."""

# Values copied into the sensor config when present (Rule 2: FoV, range, resolution, noise).
SENSOR_FIELDS = (
    "range_min_m",
    "range_max_m",
    "fov_h_deg",
    "fov_v_deg",
    "resolution",
    "pixel_pitch_um",
    "point_rate_hz",
    "frame_rate_hz",
    "channels",
    "ang_res_h_deg",
    "ang_res_v_deg",
    "beam_divergence_mrad",
    "wavelength_nm",
    "work_min_m",
    "work_max_m",
    "capture_s",
    "mass_kg",
    "power_w",
    "battery_h",
    "charge_h",
    "mounting",
    "interface",
)
SENSOR_ROWS = ("noise", "accuracy", "setting", "footprint")
PLATFORM_FIELDS = (
    "payload_kg",
    "reach_m",
    "speed_max_mps",
    "max_accel_mps2",
    "mass_kg",
    "footprint_l_m",
    "footprint_w_m",
    "footprint_h_m",
    "height_min_m",
    "height_max_m",
    "battery_h",
    "charge_h",
    "battery_wh",
    "flight_time_h",
    "hover_time_h",
    "tether_length_m",
    "indoor_positioning",
    "min_obstacle_distance_m",
    "nav_accuracy_mm",
    "repeatability_mm",
    "step_max_m",
    "slope_max_deg",
    "interface",
)


def _ext(ln: Line) -> tuple[float, float, float] | None:
    if ln.price is None:
        return None
    p = ln.price
    return p.point * ln.qty, p.low * ln.qty, p.high * ln.qty


def _source_domain(src: str) -> str:
    if "://" not in src:
        return "estimate, see note" if src else ""
    host = src.split("://", 1)[1].split("/", 1)[0]
    return host.removeprefix("www.")


def line_dict(ln: Line) -> dict[str, Any]:
    make, model = ln.make_model
    ext = _ext(ln)
    d: dict[str, Any] = {
        "group": ln.group,
        "item": ln.item,
        "ref": ln.ref,
        "catalog_kind": ln.product.kind if ln.product else "custom",
        "subtype": ln.product.subtype if ln.product else "",
        "make": make,
        "model": model,
        "qty": ln.qty,
        "role": ln.role,
        "vehicle": ln.vehicle,
        "counts_toward_20": ln.product.counts_toward_20 if ln.product else "no",
        "price": ln.price.to_dict() if ln.price else None,
        "price_issue": ln.price_issue,
        "extended_usd": None,
        "source": _source_domain(ln.price.src) if ln.price else "",
        "premium": False,
        "justification": ln.justification,
        "note": ln.note,
    }
    if ext:
        d["extended_usd"] = {"point": ext[0], "low": ext[1], "high": ext[2]}
        d["premium"] = ln.price is not None and max(ln.price.point, ext[0]) >= PREMIUM_USD
    return d


def _sum(lines: list[dict[str, Any]]) -> dict[str, float]:
    tot = {"point": 0.0, "low": 0.0, "high": 0.0}
    for d in lines:
        if d["extended_usd"]:
            for k in tot:
                tot[k] += d["extended_usd"][k]
    return tot


def _by_confidence(lines: list[dict[str, Any]]) -> dict[str, float]:
    """Point value per price-confidence tier, plus the number of unpriced lines."""
    tiers = ("published", "dated", "unverified", "market", "placeholder", "unpriced_lines")
    out: dict[str, float] = dict.fromkeys(tiers, 0.0)
    for d in lines:
        if d["price"] is None:
            out["unpriced_lines"] += 1
        else:
            out[d["price"]["confidence"]] += d["extended_usd"]["point"]
    return out


def sensor_count(asm: Assembly) -> dict[str, float]:
    out = {"yes": 0.0, "unclear": 0.0, "no": 0.0}
    for ln in asm.lines:
        if ln.product and ln.product.kind == "sensor":
            out[ln.product.counts_toward_20] = out.get(ln.product.counts_toward_20, 0) + ln.qty
    return out


def build_bom(asm: Assembly) -> dict[str, Any]:
    """The BOM as one JSON-ready dict: groups with lines and subtotals, then totals."""
    lines = [line_dict(ln) for ln in asm.lines]
    groups = []
    for gid, title in asm.groups:
        gl = [d for d in lines if d["group"] == gid]
        groups.append({"id": gid, "title": title, "lines": gl, "subtotal_usd": _sum(gl)})
    unpriced = [d for d in lines if d["price"] is None]
    total = _sum(lines)
    no_public = [
        d
        for d in lines
        if d["price"]
        and d["price"]["basis"] in {"estimate", "quote-required"}
        and d["extended_usd"]
    ]
    no_public_value = sum(d["extended_usd"]["point"] for d in no_public)
    return {
        "schema": BOM_SCHEMA,
        "assembly": asm.id,
        "title": asm.title,
        "stage": asm.stage,
        "date": asm.date,
        "summary": asm.summary,
        "installation": asm.installation,
        "groups": groups,
        "total_usd": total,
        "line_count": len(lines),
        "unpriced_lines": [d["item"] for d in unpriced],
        "no_public_price": {
            "lines": len(no_public),
            "share_of_value": (no_public_value / total["point"]) if total["point"] else 0.0,
        },
        "confidence_usd": _by_confidence(lines),
        "sensor_count": sensor_count(asm),
        "assumptions": asm.assumptions,
        "exclusions": asm.exclusions,
        "writeup": [{"heading": h, "body": b} for h, b in asm.writeup],
    }


CSV_COLUMNS = (
    "group",
    "item",
    "make",
    "model",
    "ref",
    "qty",
    "unit_price_usd",
    "unit_low_usd",
    "unit_high_usd",
    "extended_usd",
    "basis",
    "source",
    "notes",
)


def bom_csv(bom: dict[str, Any]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_COLUMNS)
    for g in bom["groups"]:
        for d in g["lines"]:
            p = d["price"] or {}
            notes = " ".join(x for x in (d["justification"], d["note"], p.get("note", "")) if x)
            ext = d["extended_usd"]["point"] if d["extended_usd"] else ""
            w.writerow(
                (
                    g["title"],
                    d["item"],
                    d["make"],
                    d["model"],
                    d["ref"],
                    d["qty"],
                    p.get("point_usd", ""),
                    p.get("low_usd", ""),
                    p.get("high_usd", ""),
                    ext,
                    p.get("basis", "unpriced"),
                    p.get("src", ""),
                    notes,
                )
            )
    return buf.getvalue()


def _pick(entry: dict[str, Any], keys: tuple[str, ...]) -> dict[str, Any]:
    return {k: entry[k] for k in keys if k in entry}


def sensor_config(asm: Assembly) -> dict[str, Any]:
    """Rule 2 file: every sensor's FoV, range, resolution and noise with a datasheet link,
    plus the platforms that carry them, with graded values as the catalogue holds them."""
    sensors, platforms = [], []
    for ln in asm.lines:
        if not ln.product or ln.product.kind not in {"sensor", "platform"}:
            continue
        e = ln.product.entry
        base = {
            "ref": ln.ref,
            "make": e.get("make"),
            "model": e.get("model"),
            "qty": ln.qty,
            "vehicle": ln.vehicle,
            "role": ln.role,
            "datasheet": e.get("datasheet", {}).get("url") or e.get("product_url"),
            "model_3d": e.get("model_3d"),
        }
        if ln.product.kind == "sensor":
            base |= {
                "modality": e.get("modality"),
                "counts_toward_20": e.get("counts_toward_20"),
                "values": _pick(e, SENSOR_FIELDS),
                "rows": {k: e[k] for k in SENSOR_ROWS if k in e},
                "derate": e.get("derate"),
            }
            sensors.append(base)
        else:
            base |= {
                "kind": e.get("kind"),
                "values": _pick(e, PLATFORM_FIELDS),
                "joints": e.get("joint", []),
            }
            platforms.append(base)
    return {
        "schema": SENSOR_CONFIG_SCHEMA,
        "assembly": asm.id,
        "note": "Values are graded as in config/README.md: spec = datasheet, vendor = maker page, "
        "third-party, derived (formula in src) or assumption. Datasheet values are best case; "
        "simulation derates live in the sim profiles, keyed by ref.",
        "sensor_count": sensor_count(asm),
        "sensors": sensors,
        "platforms": platforms,
    }


def _check(cid: str, rule: str, offenders: list[str], *, severe: bool) -> dict[str, str]:
    status = "pass" if not offenders else ("fail" if severe else "warn")
    return {"id": cid, "rule": rule, "status": status, "detail": ", ".join(offenders)}


def _products(asm: Assembly, kind: str) -> list[Product]:
    return [ln.product for ln in asm.lines if ln.product and ln.product.kind == kind]


def _missing_battery(p: Product) -> bool:
    if p.subtype not in BATTERY_KINDS:
        return False
    runtime = any(k in p.entry for k in ("battery_h", "flight_time_h", "hover_time_h"))
    return not (runtime and "charge_h" in p.entry)


def _missing_noise(p: Product) -> bool:
    if p.counts_toward_20 == "no":
        return False
    if p.subtype in IMAGING:
        return "resolution" not in p.entry
    return not (p.entry.get("noise") or p.entry.get("accuracy"))


def _premium_unjustified(ln: Line) -> bool:
    if ln.price is None or ln.justification:
        return False
    return max(ln.price.point, ln.price.point * ln.qty) >= PREMIUM_USD


def compliance(asm: Assembly) -> dict[str, Any]:
    """Challenge-rule checks on the hardware definition. The research stage reports most
    failures as warnings; the submission stage fails them. Rule 4 always fails."""
    strict = asm.stage == "submission"
    n = sensor_count(asm)
    sens, plats = _products(asm, "sensor"), _products(asm, "platform")
    over = [f"{n['yes']:g} counted"] if n["yes"] > SENSOR_LIMIT else []
    over_unclear = (
        [f"{n['yes'] + n['unclear']:g} if unclear ones count"]
        if n["yes"] + n["unclear"] > SENSOR_LIMIT
        else []
    )
    checks = [
        _check("R4-count", "Rule 4: at most 20 perception sensors", over, severe=True),
        _check(
            "R4-unclear",
            "Rule 4: still at most 20 if unclear ones count",
            over_unclear,
            severe=False,
        ),
        _check(
            "R2-datasheet",
            "Rule 2: datasheet link per sensor",
            [p.id for p in sens if not p.entry.get("datasheet", {}).get("url")],
            severe=strict,
        ),
        _check(
            "R2-noise",
            "Rule 2: noise or accuracy per range sensor, resolution per camera",
            [p.id for p in sens if _missing_noise(p)],
            severe=strict,
        ),
        _check(
            "R3-battery",
            "Rule 3: runtime and charge time per battery platform",
            sorted({p.id for p in plats if _missing_battery(p)}),
            severe=strict,
        ),
        _check(
            "R13-priced",
            "Rule 13: every line priced with a source",
            [ln.item for ln in asm.lines if ln.price is None],
            severe=strict,
        ),
        _check(
            "R13-premium",
            f"Rule 13: premium lines (>= ${PREMIUM_USD:,.0f}) justified",
            [ln.item for ln in asm.lines if _premium_unjustified(ln)],
            severe=strict,
        ),
        _check(
            "R16-models",
            "Rule 16: product model (URDF/CAD) per sensor and platform",
            sorted({p.id for p in sens + plats if not p.entry.get("model_3d")}),
            severe=False,
        ),
        _check(
            "selected",
            "Every product is marked selected in the catalogue",
            sorted(
                {
                    ln.ref
                    for ln in asm.lines
                    if ln.product and ln.product.entry.get("status") != "selected"
                }
            ),
            severe=strict,
        ),
    ]
    statuses = {c["status"] for c in checks}
    worst = next(s for s in ("fail", "warn", "pass") if s in statuses or s == "pass")
    return {
        "schema": COMPLIANCE_SCHEMA,
        "assembly": asm.id,
        "stage": asm.stage,
        "status": worst,
        "sensor_count": n,
        "checks": checks,
    }
