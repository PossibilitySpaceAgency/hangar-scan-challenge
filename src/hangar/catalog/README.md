---
id: catalog
part: catalog
stage: sensors
status: experimental
track: core
owner: claude
inputs: [config/trades.toml, config/sensors.toml, config/platforms.toml, config/components.toml, config/optics.toml, config/assemblies/*.toml]
outputs: [camera optics with graded values, bom.json, bom.csv, bom.pdf, sensor-config.json, compliance.json, runs/bom/index.json, runs/bom/catalog.json, ui/src/shell/trade/trades.json]
depends_on: [kernel]
spec: ../../../docs/design.md#stages-pass-1
serves: [SHELL.bom, SHELL.trade, SCENE.assume.budget, ENV.SEN, ENV.SEN.mod, ENV.SEN.short, ENV.SEN.lens, ENV.SEN.card, ENV.SEN.trade, ENV.SEN.cmp, SCAN.SEN, SCAN.SEN.cfg, SCAN.SEN.short, SCAN.SEN.card, SCAN.PLT.fleet, SCAN.PLT.card, SCORE.cost, SCORE.curve, SUBMIT.bom, SUBMIT.cfg]
tests: [tests/test_catalog.py]
---
# Catalog

Up: [hangar](../) · Spec: [design § Stages (Sensors)](../../../docs/design.md#stages-pass-1) · [catalog data rules](../../../config/README.md) · [assemblies](../../../config/assemblies/README.md)

**Purpose.** Hold every commercial product we may use, with the grade and source of every number, and turn a chosen set of products (an assembly) into what the simulator, the BOM and the judges read. One hardware definition feeds all three, so changing a product changes its cost, sensor count and sensor config together.

**Contract.**
- `products.load_catalog()`: every `[[sensor]]`, `[[platform]]` and `[[component]]` keyed by id (unique across files). `form_price` turns a catalogue price into a USD unit price with a low/high range.
- `assembly.load_assembly(id)`: reads `config/assemblies/<id>.toml`, applies `extends`, resolves every line to a catalogue product (or a custom priced item) and fails on an unknown id, an unknown group or a product marked `rejected`.
- `bom.build_bom`, `bom_csv`, `sensor_config`, `compliance`: JSON-ready dicts (`hsc.bom/1`, `hsc.sensor-config/1`, `hsc.compliance/1`). `bom_pdf.render_pdf` draws the BOM PDF in the sample BOM's layout.
- `sensors.camera_optics`: an area camera plus a lens/mode choice → kernel `Intrinsics`.
- `products.catalog_export`: the whole catalogue as `hsc.catalog/1` for viewers (identity, graded values, condition rows, formed price).
- `trade.build()`: the engineering trade studies in `config/trades.toml` as `hsc.trades/1` (NASA SE Handbook § 6.8 / INCOSE decision analysis: Kepner-Tregoe musts, weighted matrix with ratio scaling, exact one-at-a-time weight sensitivity, lo/hi uncertainty check). Prices come from the catalogue or the assembly's BOM, so a price change moves the trades. `python tools/trade.py` writes the UI copy; `--check` fails when it is stale.
- CLI: `python tools/bom.py [<assembly> ... | --all] [--no-pdf]` writes `runs/bom/<id>/`, plus `runs/bom/index.json` (`hsc.bom-index/1`, one row per assembly) and `runs/bom/catalog.json`. The UI reads these files; it never imports this package.

**Behavior.**
- Missing values are never filled in. A product with no price is reported unpriced; an assembly line may supply a price with basis `estimate` and a note, as the sample BOM does for quote-only items.
- Price ranges: the catalogue's low/high when given, else ±10 % (list), ±15 % (one distributor), ±20 % (search snippet), ±30 % (secondhand, estimate). These are conventions, after GMR's sample BOM. Each price also carries its `date` and a display `confidence`: `placeholder` (estimate, quote-required), `market` (secondhand, rental), `unverified` (search snippet only), `dated` (over a year before the as-of date: the assembly's `date`, or the catalogue's newest price date in catalog.json) or `published`; `bom.json` sums value per tier in `confidence_usd`.
- Compliance checks Rules 2, 3, 4, 13 and 16 on the hardware definition. `stage = "research"` reports gaps as warnings; `stage = "submission"` fails them. The 20-sensor limit always fails. A line at or above $10,000 (unit or extended) is premium and needs a justification.
- The sensor config copies graded values as the catalogue holds them. Performance derates for simulation stay in the Sim's profiles, keyed by the same ids.

**Limits.** No distortion model in `camera_optics`. Quote-only products carry placeholder prices. Product 3D models are recorded as links and licences only; the viewer loads them. Assemblies do not yet carry poses for mobile units; fixed cameras take theirs from `installation`.
