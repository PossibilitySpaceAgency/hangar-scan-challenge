# tools/submission

Up: [tools](../README.md) · Spec: [design § Submission readiness](../../docs/design.md#submission-readiness) · Owner: Codex backend (released by submission engineering, 2a7a42b)

**Purpose.** Build and check the public submission (D21): `export_repo.py` writes the clean public repo from a ref using the exclusions in `export.toml`; `rules_audit.py` checks that every challenge rule in `rules.toml` has evidence that resolves (a test, an import contract or a file).

**Test.** `uv run --locked pytest -q tests/test_submission.py`; `python tools/submission/rules_audit.py`.
