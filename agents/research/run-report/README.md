# Run report (operator, engineering replay, evaluator)

Corey, 2026-12-18 09:42 PT: "Shouldn't this report be part of the main product? A run should get a modal maybe, and the option to print to pdf."

- Producer: `hangar.artifacts.run_report` (CLI `tools/run_report.py <run dir>`; service and lab jobs run it after each scan) writes `<run>/run-report.json` (hsc.run_report.operator/2). System side only: reads `public/` and the non-truth summary keys, never `private/`, `score.json` or `pose_error` (tests/test_run_report.py). Seconds on the small part.
- Lab: `/api/scans/<id>/run-report.json`; the top-bar report button, the Score › Coverage "Run report" link, or any `[data-report]` element opens `ui/src/shell/report/`. Renderer `ui/src/report/render.js` is pure (no lab imports) so the hosted page can reuse it.
- Views: Operator (verdict, one recommended action, six proposed acceptance checks, tiles of measured surface with predicted sigma and 3 mm-grade share, unverified zones, contacts); Engineering replay (timing, registration quality, cloud, reproduce commands); Evaluator (Judge truth, D25). Print / PDF prints all three, one per page.
- Acceptance rules are ours, not challenge law: fail on any contact (Rule 17), no surface found or a mission overrun; everything else asks for review.

Screens from the small-part ground-drone run (ef640b1…, Corey's Mac): [operator](modal-operator.png), [evaluator](modal-evaluator.png), [hosted page](hosted-operator.png), [PDF](small-part-report.pdf). Hosted: `<link>/replay/report.html#<job>`, linked from the results page.

## Operator uncertainty calibration, 2026-12-18

The original small-part [Judge summary](../joint-runs/small-a/summary.json) has **66.61% surface coverage**, **90.17% of returned points within 3 mm** (863,991 / 958,182), and **1.69 mm RMS**. The old 37% measured a third quantity, the share of returned points with predicted σ ≤ 3 mm. The original PLY was unavailable for rescoring. The screenshots above predate calibration.

[calibrate.py](calibrate.py) runs offline with the Judge's Open3D point-to-triangle distances and 100 mm RMS cutoff. Run `.venv/bin/python agents/research/run-report/calibrate.py RUN --cloud CLOUD` with the saved public data, placement, mesh and score. For a removed PLY, repeat only System fusion in a scratch copy of public with the saved poses and observations (`hangar.pipeline.system_side fuse`, stage `hangar.system.acquire.drone:SystemStage`). Both full replays matched saved counts within 3 mm and RMS to six decimals. The 787 uses every 41st point in its existing PLY (`--stride 41`, 1,684,125 points, sample RMS 2.155 vs full 2.156 mm).

For each robot and run, divide measured RMS by RMS of fused σ on even scan IDs. Use the highest ratio across runs rounded up to 0.01 so easy geometry cannot dominate. Spot uses 0.63, Spirit 1 uses 0.75 and Spirit 2 uses 0.55. Odd scans check transfer within these same objects. All seven absolute RMS errors decreased. These are simulated results with shared poses and overlapping views. They cannot establish performance on a new object.

| Run | Robot | Even ratio | Odd raw RMS mm | Odd scaled RMS mm | Odd Judge RMS mm |
|---|---|---:|---:|---:|---:|
| Battery tray 9c4dd5cd6ecb05251e90 | Spot | .6271 | 4.26 | 2.68 | 2.80 |
| routes/mast | Spot | .5611 | 4.73 | 2.98 | 2.87 |
| routes/mast | Spirit 1 | .2765 | 3.34 | 2.50 | .91 |
| routes/mast | Spirit 2 | .3090 | 3.48 | 1.92 | 1.21 |
| routes/b787 | Spot | .3907 | 4.68 | 2.95 | 2.28 |
| routes/b787 | Spirit 1 | .7475 | 3.71 | 2.78 | 2.59 |
| routes/b787 | Spirit 2 | .5451 | 3.80 | 2.09 | 2.40 |

Only report aggregation changes. The best fused contributor determines the robot, using public capture metadata for the two Spirits. Unsupported sensors, missing provenance and unanchored drone scans retain raw σ. The operator reads no Judge results. A grade describes predicted RMS. Individual errors can exceed it. The tray illustrates threshold sensitivity with 100% graded but 73.5% actually within 3 mm. The mast remains conservative at 53.6% graded vs 80.1% within. No acceptance changes. Test next on independent placements and low-overlap captures before treating the factors as general.

## Verdicts that track the Judge, 2026-12-18 (Claude)

Corey, 2026-12-18 14:17 PT: "Why not fix the reporting code?" Nearly every run said Review. With σ already scaled per robot (above), three report-side causes remained. No scan code, scan default or acceptance threshold changed.

1. **3 mm share.** "3 mm-grade" counted points with σ ≤ 3 mm. A point at σ = 3 mm lands within 3 mm only 68 % of the time, and one at 3.1 mm 67 %, so the cut threw away most good points. It is now the expected share, mean of erf(3 / (σ√2)).
2. **Empty envelope faces.** A flagged face with no surface nearby stayed unverified even when the scanner looked straight through it. Each point's ray, from the System's own pose estimate (`public/ground/poses.json`, `public/poses.json`) to the return, now marks the envelope cells it crossed. A face whose inner cell 3 or more rays crossed is seen empty and cleared (`seen_empty` in the report).
3. **Gaps.** A gap counts only if measured surface lies within 1 m of its box (`away` otherwise) and fewer than 90 % of its cells were seen empty.

Fresh ground-drone scans in the cloud container (12 placements no fit has seen; σ scales came from other runs, the ray and gap parameters were set on battery tray and the small part before the rest ran). Before = the report at fdede95. [verdicts.json](verdicts.json), [compare.py](compare.py); per-point residuals on the same runs: [residuals.py](residuals.py).

| Run | Judge 3 mm | Before | 3 mm share before | After | 3 mm share after | Still open after |
|---|---:|---|---:|---|---:|---|
| Marine propeller | 91.5 % | review | 36 % | **pass** | 80 % | |
| Air compressor | 78.9 % | review | 33 % | **pass** | 79 % | |
| Small part | 73.1 % | review | 25 % | **pass** | 78 % | |
| Industrial arm | 72.0 % | review | 37 % | review | 81 % | 1 m³ floor gap beside the arm |
| Concave machine | 69.2 % | review | 25 % | review | 76 % | 6 m³ floor gap |
| Small part (Mac run) | 66.8 % | review | 37 % | **pass** | 74 % | |
| Battery tray | 64.6 % | review | 21 % | **pass** | 75 % | |
| Truck cap | 63.9 % | review | 34 % | **pass** | 79 % | |
| Near wall (concave) | 59.7 % | review | 33 % | review | 81 % | 16 % of face area unverified |
| Flat plate | 39.5 % | fail | 30 % | fail | 77 % | 3 contacts (Spot drives onto it) |
| Truss bridge | 0.8 % | review | 8 % | **fail** | 76 % | 99 % of face area unverified |
| Corner small part | 0 % | fail | n/a | fail | n/a | nothing measured |
| Tiny bracket | 0 % | fail | n/a | fail | n/a | nothing measured |

On the nine runs the Judge puts above 50 %, the self-estimated share is now 9.5 points from the Judge on average (worst 21, the near wall, where it reads high); before it was 26 to 55 points low. It still describes the points measured, not surface coverage: the truss bridge's few points are accurate (76 %), and its unverified faces carry the verdict. Per-robot truth residuals on the fresh runs: Spot scale median 0.64 (0.44 to 0.91) against the fitted 0.63; drone 0.24 to 0.82 against 0.55 to 0.75, so drone σ stays conservative.

Two report bugs found on the way: station-style contact logs (`against`/`at`) read as "robot hit something at (0, 0, 0)", and the `found` check failed a scan that measured 42 M points of a flat plate the cameras missed. It now warns (review) in that case and still fails with no points; this softens one of our proposed rules. "Before" is today's code with the four changes patched out (compare.py), so the plate's contacts count in both.

Corey, decision card 12/18 15:22 PT: "Yes, fail above 50 %". A run with more than half its flagged face area unverified now fails (`UNVERIFIED_FAIL`); only the truss bridge changed.

Memory: the cell pass runs in 4 M-point chunks and rays are traced from at most 4 M points in 2 M-sample batches. A 42 M-point cloud peaked at 7.4 GB before; an 85 M-point cloud (plate doubled, larger than the full 787) now peaks at 2.4 GB in 19 s (`/usr/bin/time -v tools/run_report.py`). Verdicts and shares on all 13 runs are unchanged by the chunking.
