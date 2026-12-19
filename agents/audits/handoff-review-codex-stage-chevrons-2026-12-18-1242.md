Verdict: FAIL — f060c65..95acc29

The nonblocking checkout lease probe returned BlockingIOError 35. Local playback held the checkout, so the conditional `uv run --locked sh tools/check.sh` did not start. Playback continued undisturbed. The scoped diff passed `git diff --check`. The owner reported 18 UI screenshots, 11 map tests and mocked play-stop-play checks passing.

| Finding | Location | Grade | Block or note | Fix |
|---|---|---|---|---|
| The required full gate is outstanding. The probe could not acquire the checkout while tools/local_playback.py and its child had it open. | src/hangar/runs/retention.py:38, docs/design.md:114 | Observed | block | Run one full gate when playback releases the checkout. |
| All 18 paths are covered by the stage chevron claims and shared ledger. The workflow retains ENV.RUN as the Overview identifier. No backend or artifact changes. | agents/COLLAB.md:936–938, agents/plan/workflow.csv:106 | Observed | note | None |
| Play handles saved matches and fresh work. Removing standalone Run removes its force-refresh path. The stage strip preserves keyboard focus across redraws and the browser suite guards against reintroducing Run. | ui/src/panels/sim/run/index.js:148–160, ui/src/shell/topbar.js:84–93, ui/scripts/check.cjs:127 | Observed | note | None for the requested design. |
