Verdict: FAIL — hosted speed 61eafaa..fe9b3f0

`UV_CACHE_DIR=/tmp/uv-cache uv run --locked sh tools/check.sh` exited 2 during pytest collection. Review stopped at the first gate failure.

| Finding | Location | Grade | Severity | Fix |
|---|---|---|---|---|
| Pytest imported the scratch trial copy of test_ground_plan before the repository test of the same name. | runs/floor-trial/tests/test_ground_plan.py:1 and tests/test_ground_plan.py:1 | Observed | block | Exclude runs/ from discovery with PYTEST_ADDOPTS=--ignore=runs and rerun the gate. |
