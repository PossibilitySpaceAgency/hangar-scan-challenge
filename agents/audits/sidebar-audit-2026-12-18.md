# Sidebar audit, 2026-12-18 (Claude SB, thread "Declutter UI sidebars for legibility")

Corey, 12/18 08:12 PT: "there's a lot of redundant or useless text/data that either needs to be removed or buried in drilldowns. Need a cleanup pass targeted at legibility and organization and focus."

**Method.** On the live preview (5174, b787 / a, multiview8c03, ground-drone BOM), JS clicked every superstage and sub-stage, opened every section and captured the text of both sidebars. Then each element was sorted into keep, drilldown or remove by one test: does a reader need it to decide or trust the stage's main number? Sizes are characters of sidebar text with every section open.

## Rules applied (conventions, not law)

1. A section leads with its answer (hero or a short kv). Lists show the worst 4, the rest is a drilldown.
2. Method, denominators, sources and "stated vs recounted" tables are a drilldown or a hover hint, never body text. A mismatch or failure stays in view.
3. Say a thing once. A notice or run picker repeated in several sections shows in the first one; the others fold to their title marked "no data".
4. Roadmap rows with nothing to render are not UI: one folded "Planned · n" footer per panel.
5. One chip per output (gate lock, else top score weight). The right head drops "ranked"; the hint moved to the title.
6. Nothing selected, no inspector.

## Findings, ranked, and state

| # | Where | Finding | State |
|---|---|---|---|
| 1 | All stages | Planned placeholders ("Pending: X / module names", "planned · P2") as full sections, 2–5 per stage | Done: Planned footer (sides.js) |
| 2 | Scan › Cloud, Motion, Score (both panels) | Same "No scan of b787 yet…" and the same 6-run picker in up to 7 sections | Done generically (sides.js dedupe). Better fix in source: render the picker and notice once per stage (scan.js, UI thread) |
| 3 | Submit › Write-up (left, ~10k chars open) | Already folded per section | Kept |
| 4 | Submit › Readiness (right) | 32 rows plus legend | Done: must-pass counts, then only gates to close; all 32 in a drilldown |
| 5 | Envelope › Coverage (left 1.8k) | 11 part bars + 8 camera bars + 2 method notes + truth camera bars | Done: worst 4 parts; per-camera and method in drilldowns (camera bars stay out when One camera mode is on) |
| 6 | Envelope › Coverage (right) | Layout, camera count and "unseen" (= 100 − seen) repeat elsewhere | Done: removed |
| 7 | Envelope › Placement (right) | Method paragraph + 13-row "Stated / Value" table repeating the hero figures | Done: drilldown; recount mismatch stays in view |
| 8 | Envelope › Placement › Layout | Source tag under every row, Active/Cameras rows repeat the table, footnote | Done: source in row hover, rows and note removed |
| 9 | Scene | Search volume (legacy) repeated layout, cells, pitch and crane x; 11 part rows; source note | Done: legacy body dropped, worst 4 parts, sources drilldown |
| 10 | Envelope › Sensors, Scan › Sensors (right) | Product card opens on a default product (Basler, in no assembly) and is the same 1.2k block on two stages; "Not recorded" spec rows | Done (618d66f, review fix): card only for a picked or chosen product; rule-required rows still always show, optional unresearched fields listed once under Provenance |
| 10b | Envelope › Placement › Compare layouts | Rows identical for every compared layout (Required views, Denominator, Crane x) | Done (66fe2b1, review fix): one "Same for all" line; cost rows always show |
| 11 | Scan › Sensors › Shortlist (left 2k) | Whole catalogue (44 products in 8 groups) under the configured 13 | Done by Claude UI (0449d3a): configured first, catalogue in a drill |
| 12 | Scan › Platforms (left 1.9k) | Fixed TLS, Ground mobile and Drone each list the whole catalogue group (12 + 17 + 9); "Planner and sim are experiments (not served to the UI yet)" is stale | Done by Claude UI (0449d3a): assembly picks first, catalogue in a drill, stale note gone |
| 13 | Envelope › Run › Scan targets (right) | Gap rows each say "contact not recorded" | Done by Claude UI (0449d3a) |
| 14 | Score › Envelope quality | Verbatim copy of Envelope › Run › Envelope vs truth | Done by Claude UI (0449d3a): two headline numbers and a link to Run |
| 15 | Score › Cost | Price-confidence split (4 rows) under the total | Kept: already one stacked bar (Claude UI) |

**Sizes** (characters, left / right, 5174 at 3d9b929 + 0449d3a, b787 / a). "All open" opens every section and drilldown, so it is like-for-like with the before capture and shows text removed; "default" is what a reader sees on arrival and shows text buried.

| Stage | Before, all open | After, all open | After, default |
|---|---|---|---|
| Scene | 763 / 239 | 609 / 240 | 417 / 80 |
| Envelope › Sensors | 749 / 1,730 | 604 / 518 | 568 / 504 |
| Envelope › Placement | 851 / 1,319 | 591 / 1,263 | 569 / 670 |
| Envelope › Coverage | 1,763 / 204 | 1,803 / 145 | 421 / 145 |
| Envelope › Run | 360 / 1,210 | 360 / 1,088 | 360 / 768 |
| Scan › Sensors | 1,982 / 1,260 | 2,025 / 89 | 535 / 89 |
| Scan › Platforms | 2,659 / 73 | 2,553 / 83 | 1,066 / 66 |
| Scan › Motion | 536 / 288 | 421 / 33 | 421 / 33 |
| Scan › Cloud | 881 / 796 | 431 / 43 | 397 / 43 |
| Score | 43 / 1,440 | 43 / 833 | 43 / 255 |
| Submit | 12,645 / 1,762 | 12,507 / 1,938 | 762 / 538 |

Submit's left is the write-up, already folded per section before this pass.

**Next check.** Re-run the capture after the UI thread's items 11–15 and compare per-stage sizes; any section whose default view is over ~600 characters is the next candidate.
