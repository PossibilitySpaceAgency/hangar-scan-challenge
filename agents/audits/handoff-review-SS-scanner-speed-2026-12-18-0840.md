Verdict: FAIL — SS scanner-speed f42d5f5..a94fec5

Reviewer: handoff-review (Claude subagent), 2026-12-18 ~08:40 PT. Thread: Claude SS "Speed up Spot's scanner". Claimed paths: `agents/research/ground-platform/scanner-speed/**` and one appended SS entry in `agents/COLLAB.md`.

## Gate

`uv run --locked --python /usr/bin/python3.12 sh tools/check.sh` at a94fec5: rc 0, "All checks passed!", 281 passed, 1 skipped (Observed). There are only the usual declared-gap WARNs.

## Scope

The range has two parts. One is the thread's commit f38ea2e. The other is the merge a94fec5, which brings in origin/main work from PE and SB (deconflict.py, path-eval, UI, the SB audit). Those paths belong to their own threads and are not part of this review. `git diff --stat 3a681e9..a94fec5` shows that the thread itself changed only 5 files under `scanner-speed/` plus 1 line in `agents/COLLAB.md`, all inside its claim (Observed). The PE row edit at `agents/COLLAB.md:43` arrived through the merge from origin and was not written by SS (Observed). f38ea2e is on origin/main (Observed).

## Findings

| # | Finding | Location | Grade | Block/note | Fix |
|---|---|---|---|---|---|
| B1 | **Law.** "the accuracy thread already declined (Corey 12/18: no custom integration)" reads like a rule from Corey. No Decisions row in design.md quotes him. The source (`agents/research/accuracy/README.md:117`) records a preference: "I'd prefer for DFx to not have to do custom integration and add more complexity". The same table also says at line 40 that the kept VZ-600i is "already a custom integration", so the short version contradicts the recommendation it is meant to support. | `agents/research/ground-platform/scanner-speed/README.md:45` | Observed | block | Quote his words, call it a stated preference, and link `../../accuracy/README.md` instead of paraphrasing. |
| B2 | **Ledger entry is missing "current failure".** The rubric asks for who, last passing command, current failure, measured result and next experiment. The entry has every item except current failure. | `agents/COLLAB.md:676` | Observed | block | Add "Current failure: none known" (or the RMS rise that was not diagnosed, if SS counts it as one). |
| N1 | The ledger time "~09:40 PT" is about an hour later than the commit (f38ea2e at 16:35 UTC = 08:35 PT). It sits above the SB entry (08:45 PT), so the order looks wrong. | `agents/COLLAB.md:676` | Observed | note | Correct the time to ~08:35 PT. |
| N2 | **One home per fact.** The README table is a reformatted copy of the numbers in `results.md`. If one is rerun, the two can drift apart. | `scanner-speed/README.md:13-22`, `scanner-speed/results.md:3-14` | Observed | note | Keep the raw table in results.md and either link to it from the README or say in the README that its table is derived from results.md. |
| N3 | The README says the scan window takes "~20–40 s" per stop. Its own model (width × 120 s/360° + 10 s) and table give ~26–49 s: mast at 117° is 109−60 = 49 s. | `scanner-speed/README.md:5` | Observed | note | Change to "~25–50 s". |
| N4 | The drone's end time changes with Spot's setup_s (small 9.9→11.5 min, mast 18.0→20.4 min), but only Spot's timing changed. This is probably deconflict holds reacting to Spot's new schedule. The README does not mention it, yet line 28 ("drone becomes the slower robot") relies on it. | `scanner-speed/README.md:18,20,28` | Inferred | note | Add one line that names the cause, or mark it "not diagnosed", as the README already does for the RMS rise. |
| N5 | The usage comment in run.sh leaves out the optional third argument STAGE_CONFIG, which the README does document. The script calls `.venv/bin/python` rather than `uv run --locked`, the form the parent README uses. | `scanner-speed/run.sh:3,15` | Observed | note | Add `[STAGE_CONFIG]` to the comment, and optionally switch to `uv run --locked python`. |
| N6 | The parent folder README does not link to the new study, so it can only be found through the ledger. | `agents/research/ground-platform/README.md` | Observed | note | Add a one-line bullet for `scanner-speed/` (the parent belongs to the ground-platform owner, so ask them or have SS claim it briefly). |
| N7 | "The VZ-600i reads its inclination sensors and needs no levelling" has no citation. The LiDAR News link supports only the setups-per-hour figure. | `scanner-speed/README.md:5,34` | Inferred | note | Cite the datasheet page for the inclination sensors, or mark the claim assumed. |
| — | **Truth.** summarize.py reads `summary.json` scores (Evaluation, allowed by D25) and the public ground plan. The README describes Sim `_targets` (`src/hangar/sim/ground/execute.py:182`) without System reading it. No problem found. | `scanner-speed/summarize.py:11-12` | Observed | — | — |
| — | **Spot-checked claims.** These hold: `setup_s=60.0` in `VZ600I_3MM` (`src/hangar/system/ground/__init__.py:15`), `_greedy_budget` (`src/hangar/system/ground/plan.py:384`), the timing model (`config/sensors.toml:2565`), the baseline numbers matching the c72d0dd joint runs as listed in the ledger, and the headline deltas (−0.9 to +1.5 pp, 2–10 min, ~40 s per stop, +2.1 pp mast with a cap of 40). | — | Observed | — | — |

Blocks: 2 (B1, B2). Both are one-line text fixes. Nothing in code needs to change.
