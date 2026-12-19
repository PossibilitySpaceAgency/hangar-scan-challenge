Verdict: FAIL — sensors

# ux-review: Sensors stage

Reviewer: ux-review rubric ([review/ux-review/README.md](../../review/ux-review/README.md)), read-only pass, 2026-12-17 21:03 UTC.

**Scope.** `ui/src/panels/sensors/shortlist/` (controls), `ui/src/panels/sensors/trade/` (results), the shared results panels rendered in Sensors (`ui/src/panels/shared/selection/`, `ui/src/panels/shared/roadmap/`), `ui/src/format.js`, and the Sensors entry in `ui/src/chrome/strip.js`.

**Spec.** In [design § Stages](../../docs/design.md#stages-pass-1) the Sensors row asks "Which products could do this job?" Its sub-panels are Modality · Shortlist (3–5 products) · Lens and mode. Its results are a trade table with price, resolution at range, FOV, frame time, weighted score and the weights used. Its output is a sensor shortlist with one selection. Decisions consulted: D9 (familiar parts, not law), D12 (Corey uses the UI live), D23 (fixed floating panels that grow to fit).

**Evidence.**
- `runs/ui-shots/check-sensors.png`: default state, area-camera, light theme.
- Extra states scripted against a `--demo` server, all kept under `/tmp/uxr/` and untracked:
  - `sensors-tls.png`, `sensors-spinning-lidar.png` and `sensors-imu.png`: the Modality control switched to each.
  - `sensors-dark.png`: dark theme.
  - `sensors-focus.png`: keyboard focus.
  - `sensors-click.png`: a camera selected in Sensors.
- The server I started has been stopped.

## Questions

1. **Who and when.** This is Corey designing (D12), and later a judge reading the design rationale. They arrive from Scene knowing the search volume, the smallest object and the budget. They want to know which product family and model can resolve that object at hangar ranges within the budget.
2. **Need.** Two things:
   - A short ranked comparison: resolution at the working range against the smallest object, FOV, frame or scan time, and price as a range with a tier.
   - The weighted score that ranks the candidates.

   The per-field spec dump of one product is secondary. It belongs in a product card.
3. **Decision.** Shortlist 3–5 products and pick one for Placement. **The panel supports neither.**
   - The controls only filter and inspect. `shortlist/README.md:5` says the panel inspects without altering the installation.
   - Nothing is shortlisted, nothing is selected, and nothing reaches Placement.
   - Both the stage output ("shortlist with one selection") and the stage question are unmet.
4. **Fit.**
   - The results panel is titled "Lens and mode", but the spec puts Lens and mode as a *controls* sub-panel, and no lens or mode control exists.
   - In Sensors, the shared Selection panel sits first and shows "Click a camera or a coverage cell." That is a Placement concern, and it pushes the trade table down.
   - The Planned modules panel is clipped at the bottom of the results panel.

## Findings

| # | Component | Question / standard | What the user experiences | Evidence | Grade | Severity | Smallest fix |
|---|---|---|---|---|---|---|---|
| B1 | sensors/shortlist | Q3 Decision, UX1 | Corey can browse but cannot shortlist or select a product. The stage has no output, so Placement keeps the fixture cameras whatever is chosen here. The strip tooltip promises "optics of the installed cameras". The panel tooltip says it does not alter the installation. | `shortlist/index.js:13-18` (filter, inspect and range only); `shortlist/README.md:5`; `chrome/strip.js:7` | Observed | block | Add a per-product shortlist toggle (3–5 cap) and a single "selected" choice, stored in state and shown as the stage output. Make the strip tooltip and the panel tooltip agree. |
| B2 | sensors/trade | Q2 Need, Q3 | The trade table compares only USD, mm/px and ms. It has no FOV, no weighted score and no weights. mm/px is computed only for area cameras, so for TLS, lidar, IMU and the other 13 modalities every comparison cell is "—". The user cannot compare a 270 m TLS with a 40 m lidar. | `trade/index.js:20-23`; `/tmp/uxr/sensors-tls.png` (11 rows, mm/px and ms all "—") | Observed | block | Add columns per the stage row: resolution at range (angular step × range for scanners, IFOV × range for cameras), FOV h × v, frame or scan time, price range, weighted score. Show the weights as editable controls. Sort by score, and highlight the selected product. |
| B3 | sensors/trade | UX13 | Numbers wrap mid-figure in a 352 px panel: "$7,36 / 8", "48.7 / 8", "66.6 / 7", "$2,69 / 0". They read as different values. | `runs/ui-shots/check-sensors.png` trade table; `style.css:38` (td has no `white-space:nowrap`) | Observed | block | Add `white-space:nowrap` to numeric `td` and `th`, and let the name column wrap or truncate with a tooltip. Use a fixed panel width (D23 allows it) that fits the columns. |
| B4 | sensors/trade, sensors/shortlist | UX11, UX2 | Raw keys are on screen:<br>• fields: "pixel pitch um", "point rate hz", "beam divergence mrad";<br>• product ids instead of names, in the dropdown (truncated to "basler-a2a2448-23…") and the trade rows;<br>• modality slugs: "tls", "area-camera", "photogrammetry-camera".<br>For TLS the field table is unreadable: keys break mid-word ("diverge nce", "diamet er mm"), grades too ("datas heet"), and the 150-character interface and mounting strings run down the panel. | `trade/index.js:16-17`; `shortlist/index.js:13,15`; `/tmp/uxr/sensors-tls.png` | Observed | block | Add one display dictionary (e.g. `ui/src/fields.js`) holding label, unit and format per catalogue key, plus modality display names. Show `make + model` as the product name, with the id secondary in mono. Clamp long string values to one line, with the full text in a tooltip. |
| B5 | sensors/trade | UX12 | Grades are plain text in the same style ("vendor" and "datasheet" look identical), with no link to the datasheet or the page (`src = "p.2"`). Conditions are dropped. "range max m 270 datasheet" hides "32 % albedo; 130 m at 8 %; 85 m at 3.5 %", which is decision-critical for a dark aircraft skin. | `trade/index.js:13-17` (reads `v` and `grade` only, ignores `src`, `cond` and `datasheet.url`); `config/sensors.toml` leica-rtc700 `range_max_m` | Observed | block | Render the grade as a distinct pill (colour plus text) and link it to `datasheet.url` with the page, opening in a new tab. Show a marker on any value that has `cond`, with the condition in its tooltip. |
| B6 | sensors/trade | UX13, UX5 | Price shows as a single point ("$80,992"), with no confidence tier and no low–high range. Missing prices and missing mm/px show as a bare "—". 5 of 11 TLS rows have no price, and the user can't tell whether the vendor doesn't publish one or we haven't recorded it. For Basler, mm/px is "—" because no lens is chosen, but nothing says so. | `trade/index.js:5,21`; `/tmp/uxr/sensors-tls.png`; `check-sensors.png` (basler and optitrack rows) | Observed | block | Format prices as a tier plus a low–high range from the catalogue (or "point only, tier unknown"). Replace "—" with a specific reason ("not published", "not recorded", "needs lens"), set in the dim style with a tooltip. |
| B7 | sensors/trade | UX12 | mm/px and ms are computed in the browser from IFOV (itself graded *derived*) and frame rate. They look like catalogue values, with the formula only in a prose note below the table. | `trade/index.js:21-24` | Observed | block | Mark the browser-computed columns *display-only* (header style or pill), with the formula and the upstream grade in the header tooltip. |
| B8 | shared/selection + sensors/trade | UX10, UX1 | Sensors has no product inspector. Product detail is an ad-hoc block in "Lens and mode", under an empty camera/cell Selection panel. Selecting a camera in Sensors shows "Product assumed:demo" as raw text that opens nothing, and there is no back link. | `shared/selection/index.js:13,32`; `/tmp/uxr/sensors-click.png`; `check-sensors.png` (Selection first, empty) | Observed | block | Make a product card in the one inspector layout: name, mono id, status and grade pills, the one-line `why`, 3–4 key facts, grouped specs, sources, notes. Open it from the dropdown, from a trade row click and from the camera inspector's Product field, with a back link. In Sensors, show Selection only when something is selected. |
| P1 | sensors/trade | Q4 Fit | The results panel is titled "Lens and mode", but it is the trade table plus a product dump. The real Lens and mode control is missing, and the optics record appears only as a note line. | `trade/panel.json`; `trade/index.js:11,15`; design § Stages | Observed | polish | Rename the results panel "Trade". Add a "Lens and mode" controls sub-panel (order 2) that picks an optics record for the selected product and feeds the IFOV used by B2. |
| P2 | sensors/trade | UX3, UX5, UX7 | Prose paragraphs sit in the panel: "Derived at 50 m…", the price-basis paragraph, and "Viewport · Synthetic fixture. BOM comparison pending · 32 platforms in catalog." The platform count does nothing in Sensors. "Pending" does not name what produces the BOM comparison. | `trade/index.js:18-19,24-26` | Observed | polish | Move the explanations into header and value tooltips. Drop the platform count. Keep the one-line synthetic-viewport label, and name the producer of the pending value (e.g. "BOM comparison: Placement › Compare"). |
| P3 | sensors/trade | UX3 | No table header or figure has a tooltip (0 tooltips in the results panel). "ms" is ambiguous: frame interval, exposure or latency? | `/tmp/uxr` probe: tooltips on `.res th, .res td` = 0 | Observed | polish | Add tooltips to the headers. Rename "ms" to "Frame time (ms)". |
| P4 | chrome/strip | UX2, UX5 | The Sensors chevron shows "71 products" in the good colour. It counts the whole catalogue, including the 5 rejected entries, IMUs, targets and encoders. It says nothing about the shortlist or the selection. | `chrome/strip.js:33` | Observed | polish | Show "n shortlisted · <selected model>", or "no selection" in the warning colour until B1 exists. |
| P5 | shared/roadmap | UX11, D23 | Planned modules shows raw ids ("design.patterns · placement") and is clipped at the bottom of the results panel, below the fold. | `shared/roadmap/index.js:12`; `check-sensors.png` bottom right | Observed | polish | Use display names from the module manifest. Let the panel scroll inside its own fold, or collapse it by default. |
| P6 | sensors/trade | UX2 | Vocabulary drifts: "catalog" in the UI, "catalogue" in config and docs. The grade map key `assumed` never matches the catalogue value `assumption`, which is dead code. "candidate" is shown lowercase, as a raw status. | `trade/index.js:4,14`; `shortlist/index.js:12-15`; `config/sensors.toml` header | Observed | polish | Use one word (catalogue) and one grade dictionary covering spec, vendor, third-party, derived, assumption and measured. Show status as a pill. |
| P7 | sensors/trade | UX13 | "point rate hz 2000000": no thousands separator and no scaled unit. | `/tmp/uxr/sensors-tls.png` | Observed | polish | Format through the B4 dictionary (e.g. "2.0 Mpts/s"). |
| P8 | sensors/shortlist, sensors/trade | UX8 | Focus on the Tweakpane select is a faint grey fill. Trade rows cannot be reached or activated by keyboard. Grade text has no contrast issue today, but grade colours added for B5 must meet AA in both themes. | `/tmp/uxr/sensors-focus.png` | Observed (focus), Inferred (contrast) | polish | Add a visible `:focus-visible` outline. Make trade rows buttons or `tabindex=0` with Enter opening the product card. Check pill contrast in light and dark. |
| P9 | sensors/shortlist | UX5 | When a modality has no non-rejected product, the Product control silently disappears, and the results panel says only "No matching product." | `shortlist/index.js:15`; `trade/index.js:10` | Inferred | polish | Keep the control disabled with "No candidates for <modality>". Say in the results panel how many products were rejected and why. |
| P10 | sensors/shortlist | UX3 | The Range tooltip "Use a common distance for nominal angular sampling, without a focus or range guarantee" is hard to parse. The range is not tied to the Scene search volume, which spans about 1–110 m. | `shortlist/index.js:17` | Inferred | polish | Change the tooltip to "Distance at which resolution is compared. Focus and maximum range are not checked." Consider defaulting it to the Scene's median or worst-case range. |

UX6 (truth labelling) and UX9 (feedback): no issues. Sensors reads no Sim or Judge data, and every control re-renders immediately.

## Fix prompt

You are the UI writer for GMR-HSC-UI in `/home/claude/GMR` (branch main; follow AGENTS.md: claim paths in `agents/COLLAB.md`, commit small, push). Fix the Sensors stage so it answers "Which products could do this job?" and produces its output, a shortlist of 3–5 with one selection (docs/design.md § Stages, Sensors row). Panels are `ui/src/panels/sensors/shortlist/` (controls) and `ui/src/panels/sensors/trade/` (results); shared parts are `ui/src/panels/shared/selection/`, `ui/src/panels/shared/roadmap/`, `ui/src/format.js`, `ui/src/style.css` and `ui/src/chrome/strip.js`. Catalogue data: `config/sensors.toml` (fields carry `v`, `grade`, `src`, `cond`; products carry `make`, `model`, `why`, `datasheet.url`, `price`).

Blocks (all required):
1. **Shortlist and selection (B1).**
   - In `shortlist/index.js`, let the user add or remove products on a shortlist (cap 5) and mark exactly one as selected. Persist both in `state` (`ui/src/state.js` persist list).
   - Expose them as the stage output that Placement can read.
   - Make the Sensors tooltip in `chrome/strip.js:7` and the panel tooltip in `shortlist/panel.json` agree about what the panel changes.
2. **Real trade table (B2).**
   - In `trade/index.js`, build columns per modality:
     - resolution at the Range control: mm per sample, from IFOV × range for cameras and angular step × range for scanners;
     - FOV h × v (°);
     - frame or scan time;
     - price range;
     - a weighted score.
   - Show the weights as controls (Tweakpane bindings in a "Weights" folder) and sort by score.
   - Highlight the selected product and mark shortlisted ones.
   - TLS, lidar and IMU rows must not be all "—".
3. **No mid-number wraps (B3).** Add `white-space:nowrap` to numeric table cells in `ui/src/style.css`. Let the product-name column truncate with a tooltip, or give the results panel a fixed width that fits (D23 allows it). Expected: no figure is split across lines in `runs/ui-shots/check-sensors.png` or in the TLS modality.
4. **No raw keys (B4).**
   - Create one display dictionary (e.g. `ui/src/fields.js`) holding label, unit and formatter per catalogue field key, plus modality display names. Use it in both Sensors panels.
   - Name products as `make model`, with the id secondary in mono. That applies to the dropdown and the trade rows.
   - Clamp long string values (interface, mounting) to one line, with the full text in a tooltip.
5. **Provenance (B5).**
   - Render each grade as a visually distinct pill: spec/datasheet, vendor, third-party, derived, assumption, measured.
   - Link the pill to `datasheet.url` plus the `src` page, opening in a new tab (`target="_blank" rel="noopener"`).
   - Mark values that carry `cond`, and show the condition in their tooltip.
6. **Prices and gaps (B6).**
   - Show price as a confidence tier and a low–high range. If only a point exists, say "point, tier unknown".
   - Replace every bare "—" with a specific reason: "not published", "not recorded" or "needs lens", dim and with a tooltip.
7. **Display-only marking (B7).** Mark browser-computed columns (mm per sample, frame time) display-only, with the formula and the upstream grade (e.g. IFOV *derived*) in the header tooltip.
8. **One product card (B8).**
   - Build a product card in the one inspector layout:
     - human name, with the mono id;
     - status and grade pills;
     - the `why` line;
     - 3–4 key facts;
     - grouped specs;
     - sources;
     - notes last.
   - Open it from the shortlist dropdown, from a trade row click (keyboard too) and from the camera inspector's Product field (`shared/selection/index.js:13`), with a back link.
   - In Sensors, hide the empty "Click a camera or a coverage cell" Selection panel when nothing is selected, so Trade comes first.

Polish:
- **P1.** Rename the results panel to "Trade" (`trade/panel.json`, README). Add a "Lens and mode" controls sub-panel (order 2) that picks an optics record and feeds the IFOV used in item 2.
- **P2.** Move the prose notes in `trade/index.js:18-26` into tooltips. Drop "32 platforms in catalog". Have "pending" name its producer.
- **P3.** Add header tooltips. Rename "ms" to "Frame time (ms)".
- **P4.** Change the Sensors chevron status in `chrome/strip.js:33` to "n shortlisted · <selected>", or "no selection" in the warning colour.
- **P5.** Give Planned modules (`shared/roadmap/index.js`) display names, and stop it clipping. Collapse it by default or let it scroll.
- **P6.** Use "catalogue" everywhere. Replace the `grade` map at `trade/index.js:4` (the `assumed` key is dead) with the dictionary from item 4. Show status as a pill.
- **P7.** Format large rates with a separator or a scaled unit ("2.0 Mpts/s").
- **P8.** Give controls and trade rows a visible `:focus-visible` outline. Check that the grade and tier pill colours meet WCAG AA in light and dark.
- **P9.** When a modality has no candidates, keep a disabled Product control that reads "No candidates for <modality>", and give the rejected count in the results.
- **P10.** Reword the Range tooltip to "Distance at which resolution is compared. Focus and maximum range are not checked." Consider defaulting the range from the Scene search volume.

Expected result: in Sensors, Corey can pick a modality, compare 3–5 products on resolution at range, FOV, time, price range and score, shortlist them, select one, open its product card with graded and sourced specs, and see the selection named on the stage strip. Run `npm run check --prefix ui` and `tools/check.sh`, then request a fresh ux-review.
