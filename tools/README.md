# tools

Up: [README](../README.md) · Standard: [design § Repo standards](../docs/design.md#repo-standards)

**Purpose.** Command-line entry points. The pipeline owns case and scan execution.

| Kind | Files | Owner |
|---|---|---|
| Repo gates | `check.sh`, `repo_lint.py`, `arch_graph.py`, `reviews.py`, `workflow.py`, `system_map.{py,html}`, [submission/](submission/README.md) | Claude hygiene lead; `workflow.py` and `submission/` Codex |
| Compatibility | `run_case.py` and `run_scan.py` are one-line launchers for `python -m hangar.pipeline`. The pipeline and the UI still call them, so they stay. | Codex |
| Run and study CLIs | `design_study.py`, `layout_search.py`, `kernel_coverage.py`, `exposure.py`, `bom.py`, `drone_scan.py`, `mobile_run.py` (the early ground-robot experiment, before it was promoted to `system.ground`) | The owner of the module each one drives (`bom.py`: hardware lead; the rest Codex) |
| Reports and pages | `run_report.py` (run report), `eval_paths.py` (per-platform marginal gain), `coverage_map.py` (per-sample distance map beside `score.json`), `local_playback.py` (local replay), `roi.{py,html}` (→ `arch/roi.html`, cost per scan vs today's process), `trade.py` (trade studies → UI) | The thread that wrote each; see its docstring |

**Rules.** A CLI stays thin: parse arguments, call a module, write under `runs/`. Logic goes in the module. Each CLI has a module docstring with its usage line.

**Test.** `uv run --locked sh tools/check.sh` runs every gate; `tests/test_repo_lint.py`, `test_arch_graph.py`, `test_workflow.py`, `test_system_map.py`, `test_reviews.py`, `test_submission.py` cover the gates.
