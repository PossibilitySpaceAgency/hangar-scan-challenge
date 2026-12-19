"""Validate the hardware catalogue.

Usage: python3 config/validate.py config/sensors.toml config/platforms.toml config/components.toml [--table]
Exit 1 on any schema or grading error. Warnings (unverified prices, declared gaps)
do not fail. --table prints a rough summary; the first matching row per column, not a ranking.
Stdlib only. Schema: config/README.md.
"""

import re
import sys
import tomllib
from collections import Counter

GRADES = {"spec", "vendor", "third-party", "derived", "assumption", "measured"}
MODALITIES = {
    "tls",
    "stereo-depth",
    "area-camera",
    "mobile-lidar",
    "spinning-lidar",
    "structured-light",
    "line-profiler",
    "total-station",
    "laser-tracker",
    "distance-laser",
    "imu",
    "safety-scanner",
    "encoder",
    "target",
    "uwb",
    "tracking-camera",
    "photogrammetry-camera",
}
KINDS = {
    "pan-tilt",
    "amr",
    "legged",
    "arm",
    "track",
    "lift",
    "mast",
    "gantry",
    "crane-addition",
    "drone",
    "humanoid",
    "mobile-manipulator",
}
COMPONENT_KINDS = {
    "mount",
    "compute",
    "network",
    "power",
    "battery",
    "charger",
    "dock",
    "fiducial",
    "structure",
    "safety",
    "calibration",
    "cable",
    "software",
    "service",
    "localization",
}
STATUS = {"candidate", "selected", "rejected"}
COUNTS = {"yes", "no", "unclear"}
BASIS = {"list", "distributor", "secondhand", "rental", "quote-required", "estimate"}
IDENTITY = {
    "id",
    "make",
    "model",
    "modality",
    "kind",
    "roles",
    "status",
    "why",
    "counts_toward_20",
    "notes",
    "gaps",
    "product_url",
    "datasheet",
    "model_3d",
    "price",
    "derate",
    "compat",
    "image",
}
# Rule 3 battery kinds; must equal hangar.catalog.bom.BATTERY_KINDS (tests/test_bom.py).
BATTERY_KINDS = {"amr", "legged", "drone", "lift", "humanoid", "mobile-manipulator"}
PAGE = re.compile(r"\bp\.\s?\d+")


def check_graded(where, val, errs, grades):
    grade = val.get("grade")
    src = str(val.get("src", "")).strip()
    if grade not in GRADES:
        errs.append(f"{where}: grade {grade!r}")
        return
    grades[grade] += 1
    if not src:
        errs.append(f"{where}: no src")
    elif grade == "spec" and not (PAGE.search(src) or "http" in src):
        errs.append(f"{where}: spec src should be a page (p.N) or URL, got {src!r}")


def check_entry(e, kind_key, errs, grades, warns):
    eid = e.get("id", "?")
    for field in ("id", "make", "model", "status", "why"):
        if not e.get(field):
            errs.append(f"{eid}: missing {field}")
    if e.get("status") not in STATUS:
        errs.append(f"{eid}: status {e.get('status')!r}")
    if kind_key == "sensor":
        if e.get("modality") not in MODALITIES:
            errs.append(f"{eid}: modality {e.get('modality')!r}")
        if e.get("counts_toward_20") not in COUNTS:
            errs.append(f"{eid}: counts_toward_20 {e.get('counts_toward_20')!r}")
        if not (e.get("datasheet") or {}).get("url") and e.get("modality") != "target":
            errs.append(f"{eid}: no datasheet url")
    elif kind_key == "component":
        if e.get("kind") not in COMPONENT_KINDS:
            errs.append(f"{eid}: component kind {e.get('kind')!r}")
        has_url = e.get("product_url") or (e.get("datasheet") or {}).get("url")
        if not has_url and (e.get("price") or {}).get("basis") != "estimate":
            errs.append(f"{eid}: no product_url or datasheet url")
    else:
        if e.get("kind") not in KINDS:
            errs.append(f"{eid}: kind {e.get('kind')!r}")
        stub = e.get("kind") == "drone" and "battery_h" not in e and "payload_kg" not in e
        if e.get("kind") in BATTERY_KINDS and not stub:
            for f in ("battery_h", "charge_h"):
                if f not in e:
                    msg = f"{eid}: battery-powered, missing {f} (Rule 3)"
                    if f in e.get("gaps", []) and e.get("status") != "selected":
                        warns.append(msg + " [declared gap]")
                    else:
                        errs.append(msg)
    for k, v in e.items():
        if k in IDENTITY:
            continue
        if isinstance(v, dict) and "v" in v:
            check_graded(f"{eid}.{k}", v, errs, grades)
        elif isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
            for i, row in enumerate(v):
                check_graded(f"{eid}.{k}[{i}]", row, errs, grades)
        else:
            errs.append(f"{eid}.{k}: ungraded value; use {{ v = ..., grade, src }}")
    check_media_and_price(eid, e, errs, warns)


def check_media_and_price(eid, e, errs, warns):
    img = e.get("image")
    if img is not None and not (isinstance(img, dict) and img.get("url") and img.get("license")):
        errs.append(f"{eid}.image: needs url and license (and src: the page it came from)")
    price = e.get("price")
    if price is not None:
        if price.get("basis") not in BASIS:
            errs.append(f"{eid}.price: basis {price.get('basis')!r}")
        if not price.get("src"):
            errs.append(f"{eid}.price: no src")
        if "point_usd" not in price and price.get("basis") != "quote-required":
            warns.append(f"{eid}.price: basis {price.get('basis')!r} but no verified number")
        if (
            "point_usd" in price
            and "snippet" in (str(price.get("src", "")) + str(price.get("note", ""))).lower()
        ):
            warns.append(
                f"{eid}.price: rests partly on search snippets; verify on the page before BOM use"
            )
        lo, pt, hi = (price.get(k) for k in ("low_usd", "point_usd", "high_usd"))
        if None not in (lo, pt, hi) and not lo <= pt <= hi:
            errs.append(f"{eid}.price: low <= point <= high violated")


def val(e, k):
    x = e.get(k)
    return "" if x is None else f"{x['v']}"


def table(entries):
    print("| id | status | modality/kind | finest noise | angle | 3D / precision | price (basis) |")
    print("|---|---|---|---|---|---|---|")
    for e in entries:
        noise = min(e.get("noise", []), key=lambda r: r.get("at_m", 0), default=None)
        n = f"{noise['sigma_mm']} mm @ {noise.get('at_m', '?')} m" if noise else ""
        acc = e.get("accuracy", [])
        ang = next(
            (f"{a['arcsec']}″" for a in acc if a.get("kind") == "angle" and "arcsec" in a), ""
        )
        p3 = next(
            (
                f"{a.get('mm', a.get('um', '?'))}{' mm' if 'mm' in a else ' µm'} @ {a.get('at_m', '?')} m"
                for a in acc
                if a.get("kind") in ("point3d", "precision", "trueness")
            ),
            "",
        )
        pr = e.get("price") or {}
        price = (
            f"${pr['point_usd']:,} ({pr['basis']})" if "point_usd" in pr else pr.get("basis", "")
        )
        mk = e.get("modality", e.get("kind", ""))
        print(f"| {e['id']} | {e['status']} | {mk} | {n} | {ang} | {p3} | {price} |")


def main(argv):
    files = [a for a in argv if not a.startswith("--")]
    errs, warns, grades, seen, entries = [], [], Counter(), set(), []
    for path in files:
        with open(path, "rb") as f:
            data = tomllib.load(f)
        for kind_key in ("sensor", "platform", "component"):
            for e in data.get(kind_key, []):
                if e.get("id") in seen:
                    errs.append(f"{e.get('id')}: duplicate id")
                seen.add(e.get("id"))
                check_entry(e, kind_key, errs, grades, warns)
                entries.append(e)
    print(f"{len(entries)} entries, grades: {dict(grades)}")
    if "--table" in argv:
        table(entries)
    for w in warns:
        print("WARN ", w)
    for err in errs:
        print("ERROR", err)
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
