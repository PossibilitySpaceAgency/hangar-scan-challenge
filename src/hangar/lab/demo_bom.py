"""Tiny synthetic price and compliance examples for the offline viewer."""

import json
from pathlib import Path


def write_bom(root: Path) -> None:
    root.mkdir(exist_ok=True, parents=True)
    price = dict(
        point_usd=100,
        low_usd=80,
        high_usd=120,
        confidence="placeholder",
        basis="estimate",
        note="Synthetic cost fixture",
    )
    product = dict(
        id="fixture-camera",
        model="Fixture camera",
        make="Synthetic",
        kind="sensor",
        subtype="area-camera",
        status="fixture",
        why="Synthetic viewer test only",
        values={},
        rows={},
        price=price,
    )
    (root / "catalog.json").write_text(json.dumps(dict(schema="hsc.catalog/1", products=[product])))
    entries = []
    for qty in (2, 4):
        folder = root / f"fixture-{qty}"
        folder.mkdir(exist_ok=True)
        total = dict(point=100 * qty, low=80 * qty, high=120 * qty)
        line = dict(
            item="Fixture camera",
            ref=product["id"],
            qty=qty,
            price=price,
            extended_usd=total,
            premium=True,
            justification="Synthetic premium line",
        )
        extra = dict(
            item="Fixture mount",
            qty=1,
            price=None,
            ref=None,
            premium=False,
            price_issue="Not priced",
        )
        group = dict(
            id="fixture", title="Fixture hardware", lines=[line, extra], subtotal_usd=total
        )
        entry = dict(
            id=folder.name,
            title=f"Synthetic fixture × {qty}",
            stage="fixture",
            total_usd=total,
            sensor_count={"yes": qty, "unclear": 0},
            line_count=2,
            unpriced=1,
        )
        entries.append(entry)
        bom = dict(
            **entry,
            schema="hsc.bom/1",
            assembly=folder.name,
            groups=[group],
            confidence_usd={"placeholder": 100 * qty, "unpriced_lines": 1},
            unpriced_lines=["Fixture mount"],
        )
        (folder / "bom.json").write_text(json.dumps(bom))
        (folder / "compliance.json").write_text(json.dumps(dict(status="warn", checks=[])))
        (folder / "bom.csv").write_text(f"item,qty\nFixture camera,{qty}\nFixture mount,1\n")
    (root / "index.json").write_text(json.dumps(dict(schema="hsc.bom-index/1", assemblies=entries)))
