Verdict: FAIL — 812187a..a9805a8

`uv run --locked sh tools/check.sh` exited 1 at repo_lint after 14 import contracts passed and both graphs checked clean. Review stopped at the first gate error.

| Finding | Location | Grade | Severity | Fix |
|---|---|---|---|---|
| Engineering evidence exceeds the RS3 budget of 400 lines by four. | docs/engineering.md:404 | Observed | block | Fold the calibration evidence link into the existing scan paragraph and remove the four added lines. Rerun the gate. |
