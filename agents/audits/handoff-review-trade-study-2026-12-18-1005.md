Verdict: FAIL — trade-study thread c584947, a0aaeb6, ecaea64, 3ac7485, 7a4ca96, 377858a (combined diff of these six commits only)

Reviewer: handoff-review (Claude subagent, read-only). Scope as given by the caller: the six commits above and the claimed paths `config/trades.toml`, `src/hangar/catalog/trade.py`, `tools/trade.py`, `tests/test_trade.py`, `ui/src/shell/trade/**`, `agents/research/trade-study/**`, plus the one-line hooks.

## Gate

`uv run --locked --python /usr/bin/python3.12 sh tools/check.sh` **exit 1** at `ruff format --check`: 2 files would be reformatted, 227 already formatted. The two files are `tools/run_report.py` and `tests/test_run_report.py` (commit 423053f, the run-report thread, still in flight per agents/COLLAB.md:724,731). Neither file is in this thread's range. Under the rubric this is a FAIL, and it is not this thread's fault.

The caller asked for specific content checks, so I did not stop at the gate. I ran the remaining check.sh steps by hand (Observed):
- `ruff check` with those two files excluded: clean.
- `ruff format --check` on trade.py, tools/trade.py and tests/test_trade.py: clean.
- pyright: 0 errors.
- lint-imports: 14 kept, 0 broken.
- arch_graph and system_map `--check`: up to date.
- repo_lint: 0 errors, 7 warnings, 0 debts.
- reviews.py: 0 errors.
- pytest: **311 passed, 1 skipped**.
- config/validate.py: one declared-gap warning (not this thread).
- `tools/trade.py --check`: fresh.
- `npx eslint` on the four touched UI JS files: clean.

## Independent maths checks (Observed)

- **Python sensitivity vs brute force.** For every trade × weight set × criterion I swept the weight from 0 to 200 in 0.01 steps. The holds-from and holds-to bounds, and who wins past each end, match `_sensitivity` with **0 mismatches**.
- **JS twin vs Python.** I ran `totals()` and `sensitivity()` from ui/src/shell/trade/index.js:38-56 under node against the committed trades.json. Totals, winner and every sensitivity bound and successor match the Python output with **0 mismatches**. The JS drops the unreachable `d == 0 && r < 0` branch (trade.py:155-159), which is harmless.
- **Write-up table vs trades.json.** The winners per trade and weight set all match. Two textual claims do not match (B3 and B4 below).

## Source checks of config/trades.toml (Observed unless marked)

These values match their sources:
- **GP v2 means** (recommendation.md:9-13):
  - VZ-600i: 61.3 %, 26.2 min, 2.43 mm.
  - X9: 49.75 %, 1.08 mm.
  - 787: 34.1 %, 30.8 min, 3.7 mm.
- **G1/A/G2** (recommendation.md:28-30): 76.5, 77.2 and 49.4 %; 27, 34 and 33 min; 1.44, 1.33 and 1.34 mm.
- **Joint runs, two Spirits** (joint-runs/README.md:11-17): mean 68.65 % (written as 68.6), 25.6 min, 1.88 mm. The 787 values are 36.0 %, 30.3 min and 2.17 mm.
- **One-Spirit coverage** (bracketed column): 68.3 %.
- **F1** (engineering.md:290,347-349): 85.2 / 58.2 %, 33 min to 17 h.
- **Drone sensor table** (drone-platform/README.md:118-120): every value.
- **Spirit endurance** (platforms.toml:545): 53 min empty, 32 min at 3 kg; linear interpolation at 2.1 kg gives 38 min.
- **M400** (platforms.toml:478): hover_time_1p5kg_h, about 46 min at 2.0 kg.
- **Astro Max**: 39 min (platforms.toml:581) and 1.407 m span (platforms.toml:592).
- **Elios 3**: 9:10 (platforms.toml:503).
- **Spirit vs M400 on the concave machine**: 43.4 vs 42.5 % (drone-platform/README.md:38,40).
- **Score card**: 30/25/20/10/15 (.local/site/challenge-digest.md:61).
- **Catalogue and BOM prices**: resolved by the engine (VZ-600i $111k estimate at ground-drone.toml:100; air group $120,831).

## Findings

| # | Finding | Location | Grade | Severity | Fix |
|---|---|---|---|---|---|
| B1 | **Fixed TLS RMS 2.6 mm is not a measured value.** The source gives 2.30 mm for the 2.5 mm plan, which is the plan whose 85.2 % coverage this row uses, and 2.87 mm for the 12 mm plan. 2.6 is an unmarked midpoint graded `measured`. With the source-consistent 2.30 mm, the **score-card winner of the architecture trade flips from "Spot alone" to "12 fixed TLS"** (7.40 vs 7.36, rerun on a temp copy). The customer winner is unchanged. | config/trades.toml:144; engineering.md:347,349 | Observed | block | Set `quality = { v = 2.30, lo = 2.30, hi = 2.87, ... }` so it pairs with the 85.2 % plan. Regenerate trades.json and update the README row (B4). |
| B2 | **The one-Spirit time and RMS are graded `measured` but were never measured.** joint-runs/README.md records only one-Spirit 3 mm coverage, at 58531aa. The 25.6 min and 1.9 mm values are the two-Spirit c72d0dd figures reused; the src text even cites c72d0dd for the RMS. The trade note (line 90) also says the drone rows are c72d0dd, but the spot-1 coverage is from 58531aa. | config/trades.toml:109-110, 90 | Observed | block | Grade both values `estimate`, with src "assumed equal to the two-Spirit run; one-Spirit time and RMS not recorded at 58531aa". Make the note say the spot-1 coverage is 58531aa. |
| B3 | **"within 0.7 pp of total stations" has no source.** The cited README says the nav camera is +1.1 and −0.3 points on the two feature-rich objects and **2.9 points behind on this very 787 slab**. | config/trades.toml:362; drone-platform/README.md:62-67 | Observed | block | Replace it with "the nav camera lands 2.9 pp below total stations on this slab (drone-platform README § nav camera)". |
| B4 | **The write-up miscounts disagreements, and one row is wrong after B1.** "The matrix disagrees with four of six picks under the score-card weights": trades.json has **five** of six (fleet, architecture, ground-platform, drone-platform, drone-sensor; only ground-scanner agrees). Under the customer weights it is two of six. Line 30 ("Spot alone, 0.1 ahead of 12 fixed TLS") becomes wrong once B1 is fixed. The PDF and screens carry the same numbers. | agents/research/trade-study/README.md:36, 30 | Observed | block | Say "five of six (two of six under customer weights)". Regenerate the architecture row, trade-studies.pdf and any affected screen after B1. |
| B5 | **Dead weight: unused exports.** `tradeButton` and `TRADES` are never imported. The two hooks inline the same button markup instead (showcase/content.js and chrome/bom/summary.js). | ui/src/shell/trade/index.js:198-199 | Observed | block | Delete both exports, or use `tradeButton` in the two hooks. |
| N1 | **Gate failure is foreign.** ruff format fails on tools/run_report.py and tests/test_run_report.py (run-report thread, COLLAB.md:724,731). | tools/run_report.py, tests/test_run_report.py | Observed | note (counts as FAIL under the rubric) | The run-report owner runs `ruff format` on the two files, then rerun check.sh. |
| N2 | **Scope beyond the written claim.** The claim (COLLAB.md:708) lists main.js, showcase/content.js and `chrome/bom/index.js`, and asked Codex to add the topbar chip. The thread instead edited ui/index.html itself (ecaea64, 09:52 PT, before Codex released the header at 09:53). It also edited `chrome/bom/summary.js` rather than index.js, added the SHELL.trade row to agents/plan/workflow.csv, regenerated arch/* (Codex holds that claim, COLLAB.md:726) and edited src/hangar/catalog/README.md. Owners appear to accept this: Codex checked header width "with Trade studies present" (COLLAB.md:720), and the showcase thread agreed to a BOM header hook (COLLAB.md:718). | ui/index.html; ui/src/chrome/bom/summary.js; agents/plan/workflow.csv; arch/*; src/hangar/catalog/README.md | Observed | note | List these exact paths in the handoff entry, with the owner acks, and release them. |
| N3 | **Must tagged `law = true` rests on a Preference row.** The sortie must cites D37 (Law) and D39, but design.md:337 classes D39 as **Preference**, and the one-sortie limit comes from D39. The UI tag "rule" (hint "A rule or a Decisions row") is technically accurate. The field name `law` overstates it. | config/trades.toml:367-371; ui/src/shell/trade/index.js:80 | Observed | note | Set `law = true` only for Law-status rows or challenge rules, or rename the field to `rule`. |
| N4 | **Decision eyebrows cite Corey picks that are not Decisions rows.** "two Spirits per Corey 12/17 20:07 PT" is a real quote ("2+ ascent spirits then", drone-platform/README.md:11), but no design.md row records it. "timing per Corey 12/18 09:33 PT" refers to the 10 s timing card (COLLAB.md:692), which the GP v2 numbers in this trade predate. Neither is described as law, so this is acceptable under AGENTS.md. Both could mislead. | config/trades.toml:86, 236 | Observed | note | Say "Corey's pick (drone-platform README), not a Decisions row". Drop "timing per Corey 09:33", or say the numbers predate it. |
| N5 | **"Spot's scanner timing changed in between" looks wrong.** GP v2 (12/17 19:35) and c72d0dd both used the 60 s setup. The timing change came later, at fc1d42d (scanner-speed/README.md:56). The real differences are the drone and the commit, not the scanner timing. | config/trades.toml:90 | Inferred | note | Reword to "different commits and planners" or cite the actual change. |
| N6 | **Ground-scanner trade is decided by a preference screen.** The X9 fails `windows` (`law = false`), so only one alternative survives and the matrix is trivially 10.0. The write-up says so (README.md:32), and the X9's measured accuracy lead is never scored. | config/trades.toml:240-246 | Observed | note | Optional: show the X9 scored with the screen waived, so the price of the preference is visible. |
| N7 | **Newer evidence is not used.** The fleet and architecture trades use c72d0dd, but scanner-speed/README.md:52-56 has the post-fc1d42d gate numbers (787 32.8 %). The lo value of 32.8 is cited to joint-runs/README.md, which does not contain it. engineering.md:380 records "A second Spirit adds nothing there (59.9 %)" on concave in the fleet study, which bears directly on the fleet trade and isn't mentioned. | config/trades.toml:163, 90 | Observed | note | Fix the 32.8 citation to scanner-speed/README.md. Mention the fleet-study result in the fleet note. |
| N8 | **One home per fact.** The method paragraph is restated in the trades.toml header, the trade.py docstring, the catalog README, the write-up, the index.js header and the `method` string in the JSON. | config/trades.toml:1-19; trade.py:1-20; catalog/README.md; trade-study/README.md:5-15 | Observed | note | Keep it in the catalog README and point to it from the others. |
| N9 | **Untracked scaffolding.** `ui/trade-preview.html` (17:51 UTC, imports openTrade) is untracked in the checkout. It was not committed, so it is not in the range. | ui/trade-preview.html | Observed | note | Delete it, or move it under .local/. |
| N10 | **Minor code issues.** `HARD_GRADES` lists `published`, which no value uses. `_score` divides by `v` for lower-is-better criteria, so a zero value would raise. | src/hangar/catalog/trade.py:34, 112 | Observed | note | Drop `published`; guard `v == 0`. |
| N11 | **No handoff entry yet.** This review runs before the handoff. | agents/COLLAB.md | Observed | note | The entry must name: who; the last passing command; the current failure (foreign ruff format); the measured result (the corrected winners table); the next experiment (README.md:40-42); and the release of each claimed path and hook (N2). |

Law check: apart from N3 and N4, no text says Corey ruled something without a Decisions row. The D27 and D32 citations match design.md:325,330 (Observed). Truth check: trade.py reads only config, the catalogue and the BOM, and no object geometry, poses or private.json (Observed). Debt ratchet: no changes to pyproject.toml or repo_lint DEBT in the range (Observed).

**Blocks: 5 (B1–B5), plus the foreign gate failure.**
