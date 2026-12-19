Verdict: FAIL — codex-ui

Reviewed 1138674 plus working BOM changes and the 13:16 PT real-data check screenshots. Five blocks. No live interaction or dark-theme verification. Placement comparison was below the screenshot fold. Acquire and Cloud follow the stage strip and panel specs because the design stage table covers pass 1.

| Component | User, need and decision | Fit |
|---|---|---|
| Acquire | Operator reviewing a saved scan checks round time and station activity to investigate delays. | Right results first, beside estimated poses. |
| Cloud | Operator checks the preview against fused point count before downloading. | Right results first. Playback adds no information here. |
| Score | Judge compares surface coverage and error before investigating missed components. | Right results first, offline truth clearly marked. |
| Sim transport | Operator scrubs instrument seconds to find active stations. | Footer near Run, where playback changes the view. |
| Placement | Corey compares coverage and total cost before freezing a layout. | Left selection and right comparison fit. Comparison follows detail below the fold. |

| Component | Standard | Experience | Evidence | Grade | Severity | Smallest fix |
|---|---|---|---|---|---|---|
| Acquire | UX1, UX2 | All stations look idle during 180 seconds of calibration. | check-acquire.png round 1, runs/scan/60dea4cf3d9f047d0178/sim-log.json low-0 has 28 targets in 84 seconds | Observed | polish | Show target counts and hide empty battery column. |
| Sim transport | UX7, UX9 | Cloud offers playback while the final cloud stays static. | check-cloud.png footer, ui/src/viewport/layers/depth.js:60 | Observed | block | Hide playback in Cloud and identify the final preview. |
| Acquire, Cloud, Score | UX5 | A failed report resembles an empty selection, preview failure reads as zero points displayed and failed Judge fetch leaves an indefinite wait. | ui/src/scan.js:13–35, ui/src/panels/cloud/fusion/index.js:14, ui/src/panels/score/cloud/index.js:9 | Inferred | block | Distinguish loading, absent and failed artifacts and point to Load latest. |
| Score | UX2, UX3 | RMS appears to include every point. Coverage headers omit the sampled surface denominator. | check-score.png top table, src/hangar/judge/cloud/score.py:98,169 | Observed | block | Explain sample shares and 100 mm RMS inclusion limit on headers. |
| Score | UX13 | Component 128 has zero 3 mm coverage and appears to have zero area despite 255 samples over 0.002308 m². | check-score.png first component, runs/scan/60dea4cf3d9f047d0178/summary.json | Observed | block | Use adaptive area precision. |
| Placement | UX5, UX13 | Failed layouts disappear, partial arrays can break the table, and an empty set can claim equal grids. Unavailable BOMs mix with unmapped layouts. | ui/src/panels/placement/compare/index.js:6–20,28–35, ui/src/panels/placement/coverage-stats/index.js:10–13 | Inferred | block | Name unavailable columns and validate inputs before recount or equality claims. |
| Placement | UX12, UX13 | Whole-dollar rounding loses cents and recounted shares lack formulas. | ui/src/panels/placement/compare/index.js:14–20,36–42 | Inferred | polish | Format USD to cents and explain display-only shares. |
| Sim | UX5 | The object beside Run can look like the identity of the displayed saved scan. | check-cloud.png footer and saved run selector | Observed | polish | Label the input group Next run. |

## Fix prompt

In ui/src/panels/acquire/stations/index.js show targets and omit empty battery columns. In ui/src/panels/sim/transport/timeline.js suppress static Cloud playback and in ui/src/panels/cloud/fusion/index.js label the final preview. Label Sim inputs Next run in the Sim dock. Track loading and failures separately in ui/src/scan.js and surface retry guidance in those Acquire and Cloud panels and ui/src/panels/score/cloud/index.js. In that Score panel explain surface sample coverage and RMS over points within 100 mm, and preserve nonzero small areas. In ui/src/panels/placement/compare/index.js validate installation, arrays and positive denominator, identify unavailable layouts and failed versus unmapped BOMs, suppress unsupported equality statements, preserve cents and add display-only share formulas to tooltips. Test partial artifacts and the saved run with component 128. Run `npm run check --prefix ui` and `tools/check.sh`, then request a fresh ux-review.
