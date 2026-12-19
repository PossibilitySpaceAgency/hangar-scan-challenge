Verdict: PASS — viewport 6286d65..435e834

`uv run --locked sh tools/check.sh` passed after the concurrent drone fix b80498e. 282 tests passed, 15 import contracts held and catalog validation completed with warnings. This run included the browser regression pending commit at the time. I reviewed the subsequent docs, removed wrapper and stronger disabled-button assertion by diff. The shell gate does not exercise Chromium.

| Finding | Location | Grade | Block or note | Fix |
|---|---|---|---|---|
| The initial Pyright gate failed on drone test types. The rerun passed after the drone owner narrowed them. | tests/test_drone_scan.py:110–112 | Observed | note | Resolved by b80498e. |
| The claimed viewport, lab, docs and test changes stay within the thread's scope. The handoff records the measurements, limits, release and next experiment. | agents/COLLAB.md:543–545,590,597 | Observed | note | Cite this report in the final entry. |
| The evaluation pose and mesh stay in the browser overlay under D25. Run selection matches the scenario and installation and the API uses the selected run ID. | ui/src/viewport/layers/ghost.js:10–51, src/hangar/lab/viewport.py:38–72, ui/src/data.js:59–83 | Observed | note | Keep the proposed two-layout browser comparison as the next test. |
