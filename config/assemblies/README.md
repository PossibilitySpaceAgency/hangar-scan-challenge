# Assemblies

An assembly is one candidate system written as catalogue products, quantities and groups. The BOM and the sensor config file are generated from it, and simulation threads are meant to load the same file (`hangar.catalog.load_assembly`; not wired into any sim yet), so the BOM can't drift from what was simulated. Code: [catalog](../../src/hangar/catalog/README.md). Products: [catalogue rules](../README.md).

```sh
python tools/bom.py --all                    # every assembly -> runs/bom/<id>/
python tools/bom.py drone-photogrammetry     # one
```

Each run writes `bom.json`, `bom.csv`, `bom.pdf`, `sensor-config.json` and `compliance.json` per assembly, plus `runs/bom/index.json` and `runs/bom/catalog.json` for the UI.

| File | What it is | Stage |
|---|---|---|
| `_site-base.toml` | Shared fit-out: network, compute, survey control, safety. Underscore files are bases only | research |
| `_cameras-best8.toml` | Site base + 8 corner Axis cameras (`recommended` layout) | research |
| `ground-drone.toml` | **Submission candidate (the current pick set):** multiview8c03 cameras, Spot + RIEGL VZ-600i, 2 × Ascent Spirit + MotionCam-3D L + nav camera; no total station (D34, D35) | research |
| `drone-photogrammetry.toml` | 2 × Matrice 400 + Zenmuse P1 | research |
| `ground-legged-tls.toml` | 2 × Spot + Trimble X7 | research |
| `hybrid-drone-ground.toml` | The two above together | research |

`ground-drone` is the current pick set; the others are alternatives kept as BOM fixtures. An architecture thread adds or edits its own assembly; the hardware lead reviews it.

## Format (`hsc.assembly/1`)

```toml
schema = "hsc.assembly/1"
extends = "_site-base"          # optional: parent groups and lines first; child scalars and write-up win
id = "my-system"
title = "Shown in the PDF"
stage = "research"              # research: gaps warn. submission: gaps fail
date = "2026-12-17"
summary = "One paragraph for the PDF header."
installation = "config/layouts/recommended.installation.json"   # optional: fixed-sensor layout; copied into bom.json
assumptions = ["..."]           # concatenated with the parent's
exclusions = ["..."]

[[group]]                       # BOM sections, in order
id = "air"
title = "Air system"

[[line]]
group = "air"
ref = "dji-matrice-400"         # catalogue id (sensor, platform or component)
qty = 2                         # in the product's price unit: each, per m, per m2, per day
item = "Industrial drone"       # optional display name
role = "carrier"                # optional: search | measure | carrier | pose | safety
vehicle = "drone-*"             # optional: which vehicle or fixed unit(s) the line is or rides on
justification = "..."           # required at submission for a premium line (>= $10,000)
note = "..."
price = { point_usd = 0, low_usd = 0, high_usd = 0, basis = "estimate", src = "...", note = "..." }
                                # optional: overrides the catalogue, for quote-only products

[[line]]                        # an item with no catalogue entry
group = "air"
make = "Various"
model = "..."
qty = 1
price = { ... }                 # required

[[writeup]]                     # appended to the BOM PDF; or top-level writeup_file = "config/writeup.toml" (used when no [[writeup]])
heading = "Architecture"
body = """Paragraphs separated by blank lines."""
```

**Rules.** A line may not use a product marked `rejected`. Move a product to `status = "selected"` in the catalogue only when an assembly is promoted to `submission`; the compliance check lists every product that isn't selected yet.
