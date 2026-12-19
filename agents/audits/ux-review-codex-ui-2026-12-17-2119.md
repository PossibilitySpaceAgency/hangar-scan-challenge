Verdict: PASS — codex-ui

Rechecked the five blocks from the 21:16 UTC review on afc7abb plus working changes. Zero blocks remain in scope. Screenshots are from the 13:18–19 PT real-data check. Missing artifacts and below-fold comparison were reviewed in code only. No dark-theme or live interaction testing.

| Component and decision | Standard | Resolution | Evidence | Grade |
|---|---|---|---|---|
| Sim transport and Cloud, operator reviewing final output | UX7, UX9 | The footer now omits playback for the static final cloud. | check-cloud.png footer and right heading | Observed |
| Acquire, Cloud and Score, operator recovering a saved run | UX5 | Failed telemetry, preview and Judge requests now identify the unavailable artifact. An empty Judge score prompts selection of another run. | ui/src/scan.js:12–54 and ui/src/panels/score/cloud/index.js:9–12 | Inferred |
| Score, judge interpreting error | UX2 | The results specify surface sample coverage and the 100 mm RMS cutoff. | check-score.png above first table | Observed |
| Score, judge investigating missed components | UX13 | Component 128 shows 0.00231 m² alongside 0% coverage within 3 mm. | check-score.png first component | Observed |
| Placement, designer comparing coverage and price | UX5, UX13 | Unavailable layouts are named. Recount checks arrays and nonzero included cells. Grid comparison requires multiple usable layouts. Missing assembly IDs and unavailable BOMs have distinct labels. | ui/src/panels/placement/compare/index.js:6–21,33–53 and ui/src/panels/placement/coverage-stats/index.js:5–20 | Inferred |

Acquire also shows targets beside station time and the Sim inputs are labelled Next run in check-acquire.png.

| Component | Standard | Experience | Evidence | Grade | Severity | Smallest fix |
|---|---|---|---|---|---|---|
| Score | UX13 | Suite percentage signs wrap onto separate lines. | check-score.png suite | Observed | polish | Keep each number and unit together, allowing run IDs to wrap. |
| Score | UX3 | The definition of each metric occupies a paragraph above the table. | check-score.png top | Observed | polish | Put definitions on focusable header tooltips. |
| Placement | UX12, UX13 | Rounded dollars lose cents and computed shares lack formulas. | ui/src/panels/placement/compare/index.js:18,44–47 | Inferred | polish | Preserve cents and add formula tooltips. |

## Fix prompt

In ui/src/panels/score/cloud/index.js keep percentages together while allowing long run IDs to wrap and put the coverage denominator and RMS inclusion rule in keyboard-accessible header tooltips. In ui/src/panels/placement/compare/index.js preserve USD cents and mark recounted shares as display-only with formulas on their labels. Run `npm run check --prefix ui` and `tools/check.sh`, then request a fresh ux-review.
