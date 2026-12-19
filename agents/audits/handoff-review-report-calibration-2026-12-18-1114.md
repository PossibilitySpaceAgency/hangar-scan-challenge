Verdict: FAIL — 812187a..384de4a

`uv run --locked sh tools/check.sh` cleared repo_lint with zero errors and nine warnings. Pytest exited 2 during collection. Review stopped at the first gate error.

| Finding | Location | Grade | Severity | Fix |
|---|---|---|---|---|
| Pytest imported the floor trial scratch copy of test_ground_plan before collecting the tracked module of the same name. | runs/floor-trial/tests/test_ground_plan.py:1 and tests/test_ground_plan.py:1 | Observed | block | Have the floor trial owner move the scratch tests outside discovery or restrict pytest discovery to the tracked tests directory. Rerun the gate. |
