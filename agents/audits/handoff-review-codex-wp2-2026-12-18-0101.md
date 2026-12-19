Verdict: PASS — WP2 f088132..5723995

Shared `uv run --locked sh tools/check.sh` passed. 242 tests passed and 15 import contracts held. The revised RS3 correctly reports three Python length warnings under D28. Documentation budgets remain enforced. Review covers this package and lead integrations, excluding concurrent Claude changes.

**Lab, service and admission.** Reviewed lab and service adapters, map checks, sensor admission, submission rule references and integrated adapter tests. Both UI launchers use lab. The shim removal and UI documentation fixes are in scope.

| Finding | Location | Grade | Severity | Fix |
|---|---|---|---|---|
| The stage projection expects the full revision and scenario for each artifact. Subset provenance for a future map-only study would show unknown. | src/hangar/lab/projection.py:23 | Observed | Note | Define the expected inputs for each new study before exposing it here. |
| Handoff awaits this gate. | agents/COLLAB.md:470 | Observed | Note | Record results, next experiment and ownership at handoff. |
