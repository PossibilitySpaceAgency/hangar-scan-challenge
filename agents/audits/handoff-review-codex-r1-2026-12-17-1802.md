Verdict: PASS — Codex R1 615237e..4b7fe4a

Shared `uv run --locked sh tools/check.sh` passed on the live checkout after b74b335 with 275 tests and again during G1 integration with 276 tests, 15 import contracts and zero lint debts. Legacy manifests, size guidance and catalog warnings remain.

Scope follows the Codex round-two claims in agents/COLLAB.md. Concurrent Claude work is excluded. The lead will record results, next experiment and ownership after this pre-handoff review. The final ledger entry remains unchecked.

| Finding | Location | Grade | Severity | Smallest fix |
|---|---|---|---|---|
| The largest component is exempt from downgrades. The smaller ghost test covers this assumption in one direction. | src/hangar/system/envelope/carve/carve.py:286–309 | Observed | note | Repeat with a larger ghost and check retained truth and candidate count separately. |
