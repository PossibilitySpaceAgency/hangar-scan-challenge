# UX review

Up: [reviewers](../README.md) · Registry: [reviewers.toml](../reviewers.toml) · Spec: [design § GMR-HSC-UI](../../docs/design.md#gmr-hsc-ui)

LLMs build UI that shows whatever data is at hand. This reviewer starts from the other end: who is looking at this component, what they need to see, and what they decide there. Then it checks the component against the UI standards. It is read-only and writes findings plus a fix prompt that the UI writer (Codex or Claude) can paste straight into its next session.

## Inputs

The caller names one or more components: a panel folder `ui/src/panels/<stage>/<panel>/`, a chrome part (`ui/src/chrome/`), or a whole stage. If no names are given, review every panel that changed since the last `ux-review` report in `agents/audits/`.

Read, for each component:
- its `panel.json` (title, stage, slot, order, status, tooltip) and `index.js`;
- the stage row in [design § Stages](../../docs/design.md#stages-pass-1): the question the stage answers and its output;
- the screenshots from `npm run check --prefix ui` (`runs/ui-shots/check-<stage>.png`). Run that command first if the shots are missing or older than the component. If it can't run here, say so and review from code only, graded **Inferred**.

## Questions, per component

1. **Who and when.** Which user (the project lead designing, a judge watching a run, an operator) opens this, at which stage, and with what in their head already?
2. **Need.** What must they see here to move on? Name the one or two numbers or views that matter. Everything else on the panel must earn its place.
3. **Decision.** What do they decide or do here, and does the component make that choice obvious (the default, the comparison, the consequence)? A panel that supports no decision is a candidate to cut or fold into another.
4. **Fit.** Is this the right stage, slot (controls left, results right, toolbar, Sim dock) and order for that decision? Does it duplicate another panel?

## Standards

Each finding names the standard it breaks.

| ID | Standard |
|---|---|
| UX1 | **Hierarchy.** The most decision-relevant item is first and most prominent. Sub-panels run in the order of the reasoning. Secondary detail collapses. |
| UX2 | **Labels and units.** Every number has a unit and, for a share, its denominator. Names use the domain vocabulary of the stage and module README (Installation, coverage, envelope), the same word everywhere for one thing. |
| UX3 | **Tooltips, not prose.** Every control and every non-obvious figure has a tooltip that explains it. No explanatory paragraphs, subtitles or icons in the panel. |
| UX4 | **Consistency.** Standard widgets only (Dockview panels, Tweakpane folders and bindings, three.js viewport conventions). Same formatting for the same kind of number across panels (`ui/src/format.js`). |
| UX5 | **States.** Loading, empty (no run yet, no selection), error and stale (inputs changed upstream) each have a clear, specific message and never a blank or a crash. "Pending" always names what produces the value. |
| UX6 | **Truth labelling.** Anything that comes from simulator truth or the Judge is labelled *offline truth* and never appears in Design or System stages. |
| UX7 | **Density without noise.** Only meaningful controls by default; experimental ones only behind the experimental toggle and marked. No control that changes nothing visible. |
| UX8 | **Accessibility.** Contrast meets WCAG AA in both themes, grade and tier colours included; meaning never rides on colour alone; everything works by keyboard; focus is visible. Links to external sources open in a new tab. |
| UX9 | **Feedback.** An action shows its effect or progress within a second (a highlight, a spinner, a job status). Long jobs can be watched and cancelled. |
| UX10 | **One inspector.** Every selection (camera, cell, region, product, BOM line) uses one layout: human name first with the id secondary in mono, status pills, a one-line why, 3–4 key facts, grouped sections, sources, notes last. Every reference to a product anywhere opens the same product card, with a back link. |
| UX11 | **No raw keys.** No field keys on screen (`frac_ge1`, `pixel_pitch_um`). Display names and units come from one dictionary. |
| UX12 | **Provenance.** Every catalogue value shows its grade (datasheet, vendor, third party, derived, assumed, measured), visually distinct and never merged, linked to its source (the datasheet page for a spec). A condition that qualifies a value is reachable on it. Values computed in the browser are marked display-only, with the formula in the tooltip. Fixture or demo products are labelled synthetic, never shown as commercial. |
| UX13 | **Numbers and gaps.** Tabular figures, right-aligned, never wrapped mid-number, at source precision. Prices show a confidence tier and a low–high range, and totals are ranges. Missing data says whether the vendor doesn't publish it or we haven't recorded it; never a 0 or a bare dash for a rule-required field. |
| UX14 | **Data earns its prominence** (D24). Size, weight and position follow how much a fact matters to the decision. No cards for the sake of cards: a card is allowed only where it is the best way to present that content, and the report says why. |
| UX15 | **The value anchors the row** (D24). In a data row the value is the most prominent element, with value and unit in aligned subcolumns (value right-aligned, unit left-aligned beside it); labels and provenance are quieter. |
| UX16 | **Icons, not labels, for source and info** (D24). Source links are a link-out icon and explanations an info icon with a tooltip, not text such as "datasheet p.2". Each icon still has an accessible name and a tooltip naming its target. |

## How to report

- One row per finding: component, question or standard, what a user would experience, evidence (`path:line` or the screenshot region), grade **Observed** or **Inferred**, severity **block** (misleads or blocks a decision) or **polish**, and the smallest fix.
- Verdict: **PASS** if no blocks, else **FAIL**.
- End with a **Fix prompt**: a self-contained instruction for the UI writer that lists each block and polish item with file paths and the expected result, and ends with "Run `npm run check --prefix ui` and `tools/check.sh`, then request a fresh ux-review." Do not include anything from `.local/site/`.

Write `agents/audits/ux-review-<component-or-stage>-<YYYY-MM-DD-HHMM>.md`, edit nothing else, and return the verdict, the block count and the report path in three lines or fewer.

The report's first line follows the [shared format](../README.md#report-format).
