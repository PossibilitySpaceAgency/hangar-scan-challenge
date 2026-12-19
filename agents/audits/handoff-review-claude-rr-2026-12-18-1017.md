Verdict: FAIL — Claude RR (run report), commits 423053f, f001fb7, 6c3060a, efa548c (HEAD efa548c)

Reviewer: handoff-review (Claude, read-only), 2026-12-18 10:17 PT. Only the four RR commits were reviewed; other writers' commits that sit between them were not.

## Gate

`uv run --locked sh tools/check.sh` at efa548c: **exit 0**. Ruff clean, pyright clean, 14 contracts kept, arch_graph and system_map up to date, repo_lint 0 errors / 7 RS3 warnings / 0 debts, reviews 0 errors, pytest **314 passed, 1 skipped**.

The UI style gate, which check.sh does not run, fails on this thread's file. `node -e "require('./scripts/design.cjs').checkStyles()"` gives "Use theme.css colour and font tokens in ui/src/report/report.css". The Codex stages entry (agents/COLLAB.md:746) already reported this as RR's.

## Truth claim (the key question)

The claim is that the operator report reads no truth. **It does not hold in full.** Here is what I confirmed:
- `build()` reads only `public/` and `summary.json`. It never opens `private/`, `score.json` or `offline-truth.json`.
- Both tests remove `pose_error` and `score`, and they pass.

What breaks it:
- `SUMMARY_KEYS` includes `object` (`src/hangar/artifacts/run_report.py:44`), and it is copied into the report (`:235`).
- `summary["object"]` is the case path, taken from `private["object"]` (`src/hangar/pipeline/run.py:462`).
- The service lists `object` as a truth key and strips it from `out/run.json` (`src/hangar/service/contract.py:120,133`). `out/run-report.json` puts it straight back.
- The renderer uses it as the heading of the operator view (`ui/src/report/render.js:154-156`). In the lab, the heading is the case name (for example "small-part").
- AGENTS.md and the rubric both say that nothing outside Sim and the Judge reads case identity.

The other summary keys are System-side or fuser outputs: `envelope_m3` (public/envelope.json), `points` (fuse.json), `stage` and `scan_time_s`. These are acceptable.

**Contacts.** `summary.collisions` comes from Sim contact checks against the true object (`pipeline/run.py:186-199`). Each contact carries `with: "object"` and an exact contact point `p`.

A real operator would have onboard contact or bump detection and the robot's own pose, so a contact count and an approximate place are a fair stand-in. Two things are not fair:
- The "object vs other" label and the exact contact point on the object's surface are Sim truth.
- The action text "Inspect the object for damage at (x, y, z)" (`run_report.py:326-328`) states that truth to the operator.

The service already ships `collisions` in `run.json`, so the label is not a new leak. It is acceptable for the demo if it is labelled as a Sim stand-in. I graded it a note and recommend `rules-redteam`.

Separately, the lab modal's operator view merges contacts from `motion.json` (`ui/src/shell/report/index.js:64` → `ui/src/contacts.js`). `src/hangar/lab/scans.py:193` labels `motion.json` as evaluation-side (D25).

## Findings

| # | Finding | Location | Grade | Block / note | Fix |
|---|---|---|---|---|---|
| 1 | The operator report carries case identity (`object` = case path from `private`), and the operator view uses it as its title. It is also re-exposed in the hosted `out/run-report.json`, although the service lists `object` as a truth key. The tests feed `object` in but never assert that it is absent. | `src/hangar/artifacts/run_report.py:44,235`; `ui/src/report/render.js:154-156`; `src/hangar/service/contract.py:120`; `tests/test_run_report.py:86-102`; `tests/test_service.py:81-93` | Observed | **block** | Drop `object` from `SUMMARY_KEYS` and from the output. Title the operator view from the run id (and stage). Add `assert "model.stl" not in text` to both tests. If the evaluator view wants the object name, read it from the Judge side. |
| 2 | Scope: the ledger claim (agents/COLLAB.md:724) covers only `tools/run_report.py`, `tests/test_run_report.py`, `ui/src/report/**`, `ui/src/shell/report/**` and hooks in main.js, index.html, sec/score.js and lab/scans.py. The commits also change files that are not in it (list below). No ledger amendment or owner acknowledgement exists. `service/` stays with the backend (S-eng) owner per agents/COLLAB.md:454. `arch/*` is shared regeneration and is fine. | `git diff --stat` of 6c3060a, efa548c, f001fb7 | Observed | **block** | Amend the RR claim in the ledger with these paths. Record Codex (service, artifacts, deploy, lab jobs) acknowledgement or ask for it in the handoff entry. |
| 3 | There is no handoff entry for RR: no who, last passing command, current failure, measured result, next experiment or release of paths. | agents/COLLAB.md (no RR entry after :724) | Observed | **block** | Add the entry. Report check.sh 314 passed / 1 skipped at efa548c and the open UI style failure (finding 4). Release or keep each path. |
| 4 | Literal print colours (`#fff`, `#000`) fail the UI design style check. This breaks `npm run check` and `check.cjs --real` for every UI writer, and Codex asked RR to fix it. | `ui/src/report/report.css:65,66,69` | Observed | **block** | Use theme tokens, or add print tokens in theme.css. Rerun `npm run check --prefix ui`. |
| 5 | The docstring and the ledger say "four non-truth keys (object, stage, scan time, logged contacts)", but the code reads seven, `object` among them. The caller's summary lists six plus `points`. | `run_report.py:4-5,42-50`; agents/COLLAB.md:724; agents/research/run-report/README.md:5 | Observed | note | After fix 1, list the actual keys once, in the artifacts README row, and point to it from the other places. |
| 6 | Contacts are Sim ground truth (`with: object`, exact `p`) and are shown to the operator as fact. The action names an exact damage point on the object. | `run_report.py:200-201,215-216,324-328`; `render.js:60,89-91` | Observed | note | Label them "Sim-reported contact (stands in for onboard contact detection)", or reduce them to the vehicle pose and a count. Run `rules-redteam` before submit. |
| 7 | The lab operator view merges `motion.json` contacts, which are evaluation-side per scans.py's own comment. In the hosted page it falls back to `run.collisions`. | `ui/src/shell/report/index.js:64`; `src/hangar/lab/scans.py:193` | Observed | note | Use only `op.contacts` in the operator view, and keep motion-derived contacts for engineering replay. |
| 8 | Vocabulary collision: "run report" now names two artifacts. `report.json` uses `hsc.run_report/1` (service, "Run report and Judge score"). `run-report.json` uses `hsc.run_report.operator/1` (`RunReport`). A judge reading the downloads list cannot tell them apart by name. | `src/hangar/service/contract.py:43-46`; `src/hangar/service/static/index.html:149-150`; `src/hangar/artifacts/README.md` RunReport row | Observed | note | Rename the new one "operator report" (`operator-report.json`, `hsc.operator_report/1`, `OperatorReport`), or rename consistently with the service owner. |
| 9 | Boundary: `hangar.artifacts` is the module for shared types and artifact files. This adds about 375 lines of System-side computation (tiling, acceptance rules, action ladder). The module manifest still says depends_on kernel and owner codex. Inferred: the producer belongs with System or the pipeline, with only the schema in artifacts. | `src/hangar/artifacts/run_report.py`; `src/hangar/artifacts/README.md:9` | Inferred | note | Move `build` and its helpers to a System or pipeline module and leave the schema and loader in artifacts. Or record the owner's agreement in the ledger. |
| 10 | The `area_m2` parameter is dead weight: it is always passed `1.0`, and the tile loop pops and recomputes `pts_per_m2`. The whole-cloud `pts_per_m2` (from area 1.0) is computed but never used. | `run_report.py:117-121,160-162,197` | Observed | note | Drop the parameter and compute `pts_per_m2` from `measured_m2` inside `stats`. |
| 11 | No README § State line mentions the run report. Inferred: it is now a product feature (modal plus hosted page). | `README.md` | Inferred | note | Add one line to § State if the README owner agrees. |

## Not in scope / limits

- I did not run the browser (`npm run check`) or the hosted page. I ran only `design.cjs` checkStyles.
- I did not regenerate the built replay bundle to confirm that `static/replay/**` matches the sources.
- I did not review interleaved commits by other threads that touched `workflow.csv` and `arch/*`. RR's own `workflow.csv` change is the single `SHELL.report` row (f001fb7). It cites Corey 12/18 09:42 PT as the row's origin, which matches his quoted words, and it does not claim a Decisions-row ruling.

## Follow-up (RR, 12/18 ~10:40 PT)

Blocks fixed after this review: 1 (no case path; absence asserted in both tests) and 4 (print colours on theme tokens) in 81eacea; 2 and 3 (widened claims with OL's OK, RR handoff entry) in agents/COLLAB.md at 81eacea. Contacts now all fail (OL, Rule 17); the empty-scan check landed in fdede95. check.sh is green (316 passed) and npm run check passes. Not re-reviewed.
