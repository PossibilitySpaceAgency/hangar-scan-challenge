"""Check the physical units in a fixed TLS scan against Catalog before queuing."""

import json
import sys
import tomllib
from pathlib import Path

from hangar.catalog.assembly import Assembly, Line
from hangar.catalog.bom import compliance
from hangar.catalog.products import load_catalog
from hangar.pipeline.stages import ROOT


def check_installation(installation: Path, stations: Path) -> None:
    """Resolve each installed optic or scanner to a commercial sensor, counting repeats."""
    optics = tomllib.loads((ROOT / "config/optics.toml").read_text())["optics"]
    products = {item["id"]: item["product"] for item in optics}
    cameras = json.loads(installation.read_text())["cameras"]
    scanners = json.loads(stations.read_text())["stations"]
    catalog = load_catalog()
    units = [c["product_id"] for c in cameras] + [s["product"] for s in scanners]
    lines = []
    for unit in units:
        product = catalog.get(products.get(unit, unit))
        if not product or product.kind != "sensor" or product.counts_toward_20 != "yes":
            raise ValueError(f"unverified perception sensor: {unit}")
        lines.append(Line("scan", unit, 1, product, {}, None, "quantity check only"))
    assembly = Assembly("scan", "Scan", "research", "", "", [("scan", "Scan")], lines)
    for check in compliance(assembly)["checks"]:
        if check["id"] == "R4-count" and check["status"] == "fail":
            raise ValueError(f"{check['rule']}: {check['detail']}")


if __name__ == "__main__":
    try:
        check_installation(Path(sys.argv[1]), Path(sys.argv[2]))
    except (OSError, KeyError, TypeError, ValueError) as exc:
        sys.exit(str(exc))
