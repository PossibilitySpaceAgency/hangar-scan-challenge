Verdict: FAIL — envelope split (3014590^..3014590, 4b44bed^..4b44bed, cc61860^..cc61860, 383a915^..383a915, f774426^..f774426, e309a88^..e309a88)

`OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 uv run --locked sh tools/check.sh` passed all checks before pytest, including 14 import contracts. The first run failed at test 154. The fresh run after 4c617c5 passed that point and first failed at test 239. Both runs were still executing subsequent tests when this report was requested. Test names follow pytest collection order. Review stops at step 1. The caller separately reports 31 focused tests passed in 18.68 s.

| Finding | Location | Grade | Severity | Smallest fix |
|---|---|---|---|---|
| Initial failure at test_job_runs_and_logs. The recheck passed this test after lab fixture isolation. | tests/test_lab_server.py:178–187 at 4c617c5^ | Observed | note | Keep 4c617c5. |
| The fresh run failed at test_adapter_child_can_enter_but_independent_process_must_wait. The caller separately reproduced a ten-second timeout when the independent child competed for the checkout lock. | tools/check.sh:11, tests/test_retention.py:30 | Observed failure, inferred cause | block | Give the lock test and its children one temporary lock path, then rerun the gate and request fresh review. |
