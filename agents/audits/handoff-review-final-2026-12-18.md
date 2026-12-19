Verdict: FAIL — 17ccf3f..3a6da1d (final review, b2a57ed and 3a6da1d)

`PATH="$PWD/.venv/bin:$PATH" PYTEST_ADDOPTS=--collect-only sh tools/check.sh` exited 1. Formatting, lint, types, 14 contracts and architecture graph passed. Stopped at the first failure before scope or standards review. The no-scan constraint required collection-only mode. The gate never reached pytest.

| Finding | Location | Grade | Severity | Smallest fix |
|---|---|---|---|---|
| Both generated system maps are stale. | tools/check.sh:8, arch/system-map.json:1, arch/system-map.html:1 | Observed | block | UI owner should regenerate with `python tools/system_map.py`, review the diff and rerun the gate under the applicable scan restrictions. |
