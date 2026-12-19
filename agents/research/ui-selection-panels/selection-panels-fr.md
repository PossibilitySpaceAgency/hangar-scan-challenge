# Selection panels: functional requirements (proposal)

Status: **proposal for Corey's review**, 2026-12-17. Not law. Nothing here is a Decisions row.
Owner of the design: Claude (selection-panel thread). Implementer: Codex (owns `ui/`, `src/hangar/ui/`).
Data contract: hardware lead (catalog/BOM thread), `hsc.catalog/1`, `hsc.bom/1`, `hsc.bom-index/1`, `hsc.compliance/1` as of c50b3a5.
Mockup: [mockup.html](mockup.html) (real catalogue and BOM data, open in any browser). The hardware lead's BOM view mock ([bom-view-mockup.html](bom-view-mockup.html)) is the second input to §7; the ideas taken from it are marked *(BOM mock)*. Current screenshots: [current/](current/).

Proposed repo home once accepted: the panel specs go into module READMEs, each under the 120-line RS3 budget:
`ui/src/panels/shared/selection/README.md` (inspector + consistency rules), `ui/src/panels/shared/product/README.md` (product card), `ui/src/chrome/bom/README.md` (BOM topbar and drawer), and the endpoint rows in `src/hangar/ui/README.md`.

## 1. What is wrong today (observed on main dc25b2c, demo data)

| # | Where | Defect |
|---|---|---|
| D1 | Sensors › "Lens and mode" | Shows the whole product as a field dump titled "Lens and mode". Field names are raw keys ("pixel pitch um", "frame rate hz"); the unit sits in the name, not beside the value. |
| D2 | Sensors › trade table | Prices wrap mid-number ("$7,36 / 8", "48.7 / 8"). Ids instead of names. No price confidence. "—" means both "not applicable" and "unknown". |
| D3 | Sensors | Only `spec` and `assumed` are mapped; `vendor`, `third-party`, `derived`, `measured` show raw. Grade has no link to its source, condition (`cond`) text is never shown. |
| D4 | Sensors | No make, no datasheet link, no 3D-model status, no gaps, no notes, no BOM usage. "BOM comparison pending · 32 platforms in catalog" names no producer. |
| D5 | Selection › camera | "Product" shows the optics id (`axis-q1809-le-41mp`) or `assumed:demo` as if it were a product. A fixture looks like a commercial sensor (AGENTS.md forbids this). No link to the product, no price, no BOM line. |
| D6 | Selection › camera | Values computed in the browser (FOV, GSD at 20/50/100 m) look identical to datasheet values. |
| D7 | Placement › coverage | Raw keys on screen ("frac ge1", "sep60 frac"). |
| D8 | Everywhere | No BOM anywhere. Layout comparison says "Cost: no BOM". |

## 2. Consistency rules (apply to every selection panel)

- **CR1 One inspector.** Every selection type (product, camera, cell, BOM line, later: region, platform unit) renders in the right-hand Selection panel with the same order: breadcrumb → header (human name, qualifier line, status pills, id in mono) → one-line *why* → grouped sections (collapsible) → price → usage → sources → gaps → notes. Sections with nothing to show are omitted, never empty.
- **CR2 Names and units from one dictionary.** A single `ui/src/fields.js` maps every catalogue field to a display name, unit and group. No raw key reaches the screen; the raw key is the row's tooltip. Unknown fields fall into "Other fields" so nothing is silently dropped.
- **CR3 Unit beside value.** Value then unit in smaller dim text (`2.315 µm`). The unit never sits in the label. Units come from the field suffix (`config/README.md` § Value shape).
- **CR3a Row structure (FR-R1)** (Corey, mockup comment 2026-12-17: the data column needs prominence and finality; source links badly placed; value and unit in aligned subcolumns). Every value row is four aligned columns: `[source marker 18 px] [label, dim, ellipsis] [value, ink, semibold, right-aligned, tabular] [unit, dim, left-aligned, fixed ~3.4em]`. The value is the last strong thing on the row; the marker sits at the row start, before the label. Long text values (> ~24 chars) drop to a second line under the label, spanning label to unit columns. A denominator ("of 19,608") goes in the unit column.
- **CR3c Same row grammar in tables and source lists** (Corey: "get consistency"). Condition tables (accuracy, settings, footprint) put the source marker in the first column (no header), values semibold right-aligned, units in their own column or in the header ("Width, m"); no trailing "Source" column. The Sources section is rows too: link-out icon, label (Datasheet, Product page, Price source, 3D model), retrieved date or licence as the value; long titles go to the tooltip.
- **CR3b Data earns its prominence** (Corey, mockup comment 2026-12-17: "data has to earn its prominence, cards are okay only if best presentation mode"). No tiles, cards or boxed "key facts" for their own sake. Each fact appears once, in its row. Emphasis (size, weight, a container) goes only to the one or two numbers the panel exists to answer, e.g. the BOM total. A container is allowed only when it does something a row can't: a chart, a range bar, a sensor meter. Summary strips are flat, separated by rules, not boxed.
- **CR4 Numbers.** Tabular figures, right-aligned, `white-space: nowrap`. Keep the catalogue's precision; never pad decimals. Thousands separators. Rates ≥ 10 kHz use k/M (`2 M Hz`). Prices: `$7,368` in tables, `$420k` only in the topbar.
- **CR5 Every product reference is a link** to the same product card: a camera's product pill, a BOM line, a shortlist row, an "In assemblies" row. The card shows a back link to where you came from.
- **CR6 Name first, id second.** Make + short model as the title (text before the first " (" or ", MPN"); the rest becomes the qualifier line). The id is shown in mono and is copyable.
- **CR7 No unexplained "pending".** An empty state names what produces the missing data (a command, a module, a thread).
- **CR8 Firewall.** The panels read files the server serves. Anything computed in the browser is display-only and marked `calc` (§3).
- **CR9 Same colours mean the same thing** across panels and both themes: grade colours (§3) and tier colours (§4) are tokens in `theme.css`, contrast ≥ 4.5:1 in light and dark.

## 2a. Information architecture inside a card (FR-IA)

Corey, mockup comment 2026-12-17: sections need another abstraction layer, collapsible groups by use (e.g. Specifications, Performance, Cost), agreed with the stage-IA thread ("Improve camera placement and envelope evaluation", which owns the stage tree; this spec owns what sits inside a panel).

- **FR-IA1 Five top-level groups, always in this order,** each collapsible, omitted when empty: **Specifications** · **Performance** · **Cost and sourcing** · **Integration** · **Provenance**. Sub-sections (Imaging, Physical, Accuracy and noise …) sit inside them as quiet, smaller collapsible headings.
- **FR-IA2 Group header aside:** a group may show one fact on its header line only if it is that group's answer: the unit price on Cost and sourcing; a scope note ("datasheet-rated", "this installation") in faint small text on Performance.
- **FR-IA3 Product card mapping:** Specifications = kind-specific groups, Endurance (Rule 3), Physical, Other fields. Performance (datasheet-rated) = accuracy and noise, footprint at distance, scan settings. Cost and sourcing = price, in assemblies. Integration = power, interfaces, mounting, host compute. Provenance (collapsed) = sources, 3D model, not published by vendor, research notes.
- **FR-IA4 Camera card mapping:** Specifications = optics in this installation, product summary line. **Performance here** = what this unit adds in this installation: cells seen, and from the camera-eval thread painted area m², overlap share, top-down floor share, views lost to hangar parts (`runs/design/<layout>/{multiview,painted,occlusion}.*`, `hsc.multiview/1`, `hsc.painted/1`, `hsc.occlusion/1`). Cost and sourcing = BOM lines. Integration = pose, aim, mount, clearance.
- **FR-IA5** Open/closed state of each group persists per selection type in local state.

## 2b. Type, colour and pill roles (FR-T)

Corey asked for better use of colour, opacity, pills and sans/serif/mono to separate kinds of content. One role per treatment:

| Content | Treatment |
|---|---|
| Measured or specified values | Sans (Inter), tabular, semibold, full ink |
| Labels, headings, controls | Sans; labels dim; sub-section heads faint 11 px |
| Narrative written by people (why, justification, price note, research notes) | **Serif** (Source Serif 4, Georgia fallback), regular |
| Identifiers, versions, dates, file paths, URLs as text | **Mono**, small, faint |
| Units, denominators | Sans small, faint |
| Missing values | Italic, 60 % opacity |
| Categorical state (status) | Filled pill tinted by meaning (selected good, rejected bad, candidate neutral) |
| Descriptive tags (kind, role, Rule 4 count, mode, mount) | Outline pill, 85 % opacity |
| Source grade | Icon colour only (§3) |
| Price confidence | Text colour of the tier word only |

Pills are only for state and tags, never for values. Colour carries meaning only (grade, tier, state, warnings); no decorative colour.

## 3. Provenance: datasheet vs derived vs assumption

Each value row is `marker · name · value · unit` (CR3a). **The marker is an icon, not a text label** (Corey, comment on the mockup, 2026-12-17: "Remove labels, convert to icons for either link out or info/tooltip"). This overrides design.md § GMR-HSC-UI "No icons" for this marker only; that line is not a Decisions row, so the hygiene lead should reword it.

- **Shape says what a click does:** a link-out arrow when the marker opens a source (datasheet page, vendor or third-party URL); an info circle when the detail is a tooltip only (formula, reason, run id, or a datasheet with no URL).
- **Colour says the grade.** The key is a one-line footnote at the end of the card, faint 10 px, with the full explanation in its tooltip (Corey: the legend was too prominent).
- **The grade word is in the tooltip and `aria-label`**, so a screen reader or a colour-blind reader still gets it.

| Grade | Colour token | Icon | Tooltip |
|---|---|---|---|
| `spec` | good | link-out to `datasheet.url#page=N` (info if no URL) | "Datasheet p.N: opens the PDF" + title, version |
| `vendor` | blue | link-out to `src` | "Vendor source: opens" + URL |
| `third-party` | blue | link-out to `src` | "3rd party source: opens" + URL |
| `derived` | violet | info | "Derived" + formula from `src` |
| `assumption` | warn | info | "Assumed" + reason from `src` |
| `measured` | good | info | "Measured" + run/commit id |
| browser `calc` | violet, dashed circle | info | "Calc: computed in the UI for display only. Not written to any artifact." + formula |

- **FR-P1** Grades are never merged, re-ranked or hidden. A lower grade never renders like a higher one: vendor and datasheet differ in colour, and derived/assumed differ from both. Icons are 13 px in an 18 px hit area, colours meet 3:1 (non-text) against `--panel` in both themes.
- **FR-P2** `cond` text is reachable on the value it qualifies: dotted underline + tooltip ("Condition: 41 MP mode, 12 mm wide end; 90° in 8K mode").
- **FR-P3** Condition-dependent arrays (`noise`, `accuracy`, `setting`, `footprint`, `joint`) render as small tables, one row per published statement, each with its own chip. Under the accuracy table: "Datasheet values are best case. Simulation derates live in the Sim profile."
- **FR-P4** Installation-derived values on a camera (resolution after crop, back-solved focal) carry `derived` with the optics note as tooltip; browser-computed FOV and mm/px carry `calc`.

## 4. Price and price confidence

- **FR-C1 Tier.** Every price shows one confidence tier, derived from `price.basis`, `src`/`note` and age:

| Tier | Rule | Colour |
|---|---|---|
| Published | `list` or `distributor`, page opened, price date ≤ 12 months | good |
| Market / Dated / Unverified | `secondhand` or `rental` (Market); published but date > 12 months (Dated); "snippet" in src/note/range_rule (Unverified) | blue |
| Placeholder | `estimate` or `quote-required` with a number | warn |
| Unpriced | no `point_usd` | bad |

Since aa9a08d the hardware lead emits `price.confidence` (`published | dated | unverified | market | placeholder`) and `price.date` on every price in `catalog.json` and `bom.json`; `price: null` means Unpriced. `bom.json` also has `confidence_usd` (point value per tier plus `unpriced_lines`) for the total's stack bar. The UI reads these and derives nothing.
- **FR-C2 Price block** (product card and BOM line, flat, no box): point price + unit (`/ each`, `/ m`, `/ year`), tier, a range bar (low–high with point marker), the range rule (`±15 % (distributor)` or "catalogue range"), basis · date · source domain link, then the price note behind a disclosure when long. On a BOM line, add "Extended ×qty" with its range.
- **FR-C3 Totals are ranges.** Every total shows point and low–high, with the tooltip "Sum of line lows and highs. Not a confidence interval."
- **FR-C4** A price on a placeholder or unpriced line is never shown in the same weight as a published one in comparisons (shortlist dot, BOM tier column).

## 5. Product card (FR-PC)

Opened from the Sensors shortlist, a camera's product pill, a BOM line, or an "In assemblies" row. Source: `GET /api/catalog/<product>` (catalog.json entry).

0. **Top section (FR-PC0)**, Corey's mockup comment: links and a thumbnail that enlarges on hover. In order:
   - **Thumbnail** 56 px left of the title; hover or keyboard focus shows a ~200 px preview beside the panel. Source: catalogue field `image = { url, license, src }` (on main at dc73b0c, passed through to catalog.json; no product has one yet, so the line-drawing fallback is the normal case for now). The server caches it under `runs/` so the UI loads it locally. Vendor photos are fine for local use; the public submission needs licensed images or our own renders from the 3D model. No image: a neutral line drawing by kind, never a stock photo.
   - **Quick links** row: Datasheet ↗ · Product page ↗ · 3D model ↗ · Price source ↗. A missing one shows dim and not clickable, tooltip says what is missing (Rule 16 for the model). Version and retrieved date in the tooltip. These replace the old Sources sub-section.
   - **Answer line:** unit price (the one large number) + confidence tier · "in N assemblies" · "n flags" in warn (no 3D model, dated/unverified/placeholder price, fields not published) with the list in the tooltip.
   - **Actions** (sensors, not rejected): "+ Shortlist" and "Select for Placement", the Sensors stage output (ux-review B1).
   - **Why** in serif.
1. **Header.** `make short-model`; qualifier line; pills: status (`candidate` / `selected` good / `rejected` bad), `kind · subtype`, roles, `counts toward 20` / `does not count` / `20-count unclear` (warn, Rule 4); id in mono. Rejected: the *why* renders as a red banner.
2. **Why.** The catalogue `why`, one paragraph.
3. **No key-fact tiles** (CR3b). Where a product is summarised inside another card (camera, BOM line), use one plain line of 3–4 facts by kind (camera: resolution · FOV · IFOV · price; TLS: range max · rate · accuracy · price; platform: payload · runtime · speed · price), no boxes.
4. **Grouped specs** in this order, each a collapsible section: kind-specific groups (camera: Imaging, Range; TLS: Range and rate, Beam; other sensors: Measurement, Beam; platform: Motion and payload) then Endurance (Rule 3), Physical, Integration, then Other fields (collapsed).
5. **Rule-required rows always show** even when missing: Rule 2 (camera resolution, FOV, min range; range sensors range max, FOV, noise/accuracy), Rule 3 (battery and charge time for battery platforms).
6. **Tables** per FR-P3: Accuracy and noise (open), Scan settings (collapsed), Footprint at distance (open), Joints (collapsed).
7. **Price** per FR-C2.
8. **In assemblies:** assembly title, group · line item, qty, extended. Row opens the BOM drawer with that line selected.
9. **Sources** moved to the header quick links (item 0). Provenance keeps gaps and notes.
10. **Not published by vendor** (`gaps`, display names), collapsed. **Research notes** (`notes`, pre-wrapped, scrolls), collapsed.

## 6. Camera selection (FR-CI)

Replaces today's camera table. Source: installation camera + optics + catalog product + coverage + mounts.

1. Header: compass name + id (`SW camera low--`). Pills: product link (`Axis Q1809-LE ›`), optics mode (`mode: 41 MP`, tooltip = optics note), mount kind.
2. No key-fact tiles (CR3b); height, FOV, sampling and cells seen live in their rows below.
3. **Installation:** position, aim point, nearest structure + clearance (`mount check` chip from mounts.json), mount flags as a warn banner.
4. **Optics in this installation:** resolution (`installation` chip), focal (`derived`, back-solved), pixel pitch (datasheet chip from the product), FOV and sampling at 20/50/100 m (`calc`).
5. **Coverage contribution:** cells seen of denominator (`coverage` chip).
6. **Bill of materials:** each assembly that contains this product: assembly, line item, qty, unit price + tier. Row opens the BOM drawer at that line.
7. Product summary (collapsed): the product's key facts + "Full product card ›".
8. `product_id` resolution: optics id → `optics.product` → catalogue id. If unresolved: **fixture** (`assumed:*`, demo) → warn banner "Synthetic fixture. Not a commercial sensor." and no price/BOM; **unknown** id → bad banner "Not in the catalogue".

Cell selection keeps its content but follows CR1–CR4 (display names, units, no raw keys).

## 7. BOM in the top bar (FR-B)

- **FR-B1 Topbar item** left of "GMR-HSC-UI": `BOM $420k $331k–$548k · 10/20 [warn]` for the active assembly: total, range, sensor count of 20 *(BOM mock)*, compliance status pill. It is not a stage: the BOM is about the hardware definition, not a step in the viewport's reasoning. Click toggles a right-side drawer (≈1180 px, over the viewport); Esc closes.
- **FR-B2 Drawer header:** stage pill, id · date · schema, Export (bom.csv, bom.pdf), Close.
- **FR-B2a Assembly rail** *(BOM mock)*: a narrow left column listing every assembly from `/api/bom` with its point total and a low–high bar on one shared scale, sensors n/20 and compliance pill. Click selects the active assembly. This is the cross-architecture cost comparison; it replaces a dropdown.
- **FR-B3 Summary strip** (flat, rule-separated, CR3b): total (the one large number; range; stacked bar of value share by confidence from `confidence_usd`, with legend), perception sensors `10 of 20` with a meter (+`n?` unclear in warn, bad above 20), no-public-price share. Line and group counts go in the header's id line.
- **FR-B4 Compliance strip:** one pill per check (`R4-count pass`, `R16-models warn` …); tooltip = rule text + offending ids.
- **FR-B5a Filter** *(BOM mock)*: a text filter over item/make/model/ref and toggles for premium-only and non-published-price-only.
- **FR-B5 Lines table** grouped by `groups`, group rows with subtotal + range: item (+`premium`, +`sensor` tags), make + short model (ellipsis, full in tooltip), qty (+unit if not each), unit, extended, tier + basis, source domain link. Total row at the bottom.
- **FR-B6 Line inspector** (right column, same inspector component): item, make · model, pills (kind, role, vehicle/unit names, premium), price block with extended, `price_issue` as warn banner, justification (premium without one → bad banner, Rule 13), note, product key facts + "Full product card ›".
- **FR-B7** Assumptions and exclusions as collapsed lists under the table.
- **FR-B8** Layout comparison's "Cost" row reads the BOM total of the assembly linked to that layout once the link exists (open question Q2); until then it says "no assembly linked".

## 8. Empty and edge states

| State | Shows |
|---|---|
| Nothing selected | Breadcrumb "Selection" + one line naming what can be clicked. |
| Field missing, in `gaps` | `not published` (dim italic), tooltip "vendor does not publish it". |
| Field missing, not in `gaps`, rule-required | `not recorded` (dim italic), tooltip "not researched yet". Non-required missing fields are hidden. |
| Never | `0`, `NaN`, `null`, bare `–` for a rule-required field. |
| Product unpriced | Price block shows tier "Unpriced" and the price note. |
| Rejected product | Viewable; red banner with *why*; excluded from shortlist defaults. |
| Fixture / unknown product id | §6.8 banners. |
| No `runs/bom/index.json` | Topbar `BOM –`; drawer: "No BOM written. Run `python tools/bom.py --all`." |
| Server unreachable | Existing message. |

## 9. Server additions (Codex, `src/hangar/ui/`)

Files are written by `python tools/bom.py --all` (hardware lead). The UI must not import `hangar.catalog`.

| Endpoint | Source |
|---|---|
| `GET /api/bom` | `runs/bom/index.json` (`hsc.bom-index/1`), `null` when absent |
| `GET /api/bom/<assembly>` | `runs/bom/<id>/bom.json` with `compliance.json` merged under `compliance` |
| `GET /api/bom/<assembly>/bom.pdf`, `/bom.csv` | static files |
| `GET /api/catalog/<product>` | one entry of `runs/bom/catalog.json` (`hsc.catalog/1`) |

Existing `/api/catalog` (raw TOML) can stay for the shortlist until it moves to `catalog.json`.

## 10. Acceptance checks (add to `npm run check`)

- A1 No selection-panel text matches a raw catalogue key or `/_(m|mm|um|deg|hz|kg|w)$/` pattern.
- A2 Every value row has exactly one provenance marker with an `aria-label` naming its grade; every `spec` marker with a datasheet URL is a link-out to the page.
- A3 No table cell's number wraps (`scrollHeight` of numeric cells ≤ one line).
- A4 Every price shows a tier; every total shows a range.
- A5 Demo data: the fixture camera shows the synthetic banner and no price.
- A6 Clicking a BOM line → product card → back returns to the same line.
- A7 Both themes: tier and grade colours meet 4.5:1 against `--panel`.

## 11. Open questions for Corey

- Q1 BOM as a topbar drawer (proposed) or a sixth stage? The drawer keeps it reachable from every stage.
- Q2 Which assembly is "active"? Proposal: chosen in the assembly rail, remembered in local state; later the installation names its assembly (`installation.bom` is empty today).
- Q3 Should the shortlist on the left become the trade table (price, mm/px at range, frame time) with the product card on the right, replacing today's two-table layout? The mock assumes yes.
