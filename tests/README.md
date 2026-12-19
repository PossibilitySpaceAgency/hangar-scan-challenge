# tests

Up: [README](../README.md) · Standard: [design § Repo standards](../docs/design.md#repo-standards) (RS5, RS12)

**Purpose.** The pytest suite that `tools/check.sh` runs. Flat by design: one `test_<module>.py` per module, named after the module id, and owned by that module's owner. Every module README lists its files under `tests:`; `tools/repo_lint.py` checks they exist.

**Conventions.** Fast and offline: small analytic scenes, no challenge meshes unless the test is skipped without them. A test that runs System checks it in a subprocess when it claims isolation (E1). Tools are tested by loading the script (see `test_repo_lint.py`).

**Run.** `uv run --locked pytest -q` (all) or `uv run --locked pytest -q tests/test_judge.py` (one module). Cloud sessions: see the root README for the Python pin.
