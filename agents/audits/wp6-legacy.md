# WP6 held-path removal checklist

**Decision pending.** D13 holds the original path. Keep it until Corey approves removal. See [the ledger](../COLLAB.md) for ownership and the request. The service registry now selects fixed-tls. The active mobile writer and reader use [artifacts.ply](../../src/hangar/artifacts/ply.py), preserving the 13-byte XYZ and sensor layout. The scan-stage PLY additionally carries scan and ray indices and must keep its own format.

## Remaining callers

The audit searched direct imports, from-imports and command invocations under src, tools and tests. The remaining executable references are within the held set below. Importing mobile fusion in a clean Python process loaded none of recon, evaluation, geometry or contracts.

| Caller | Dependency |
|---|---|
| pyproject.toml console script, tools/smoke.sh | hangar.cli, simulate and replay |
| cli.py | contracts, sim.scene, sim.fixed, sim.fixtures, recon.fixed, recon.replay, evaluation |
| recon/{calibration,fixed,replay}.py | contracts, geometry and other held recon modules |
| sim/{fixed,scene}.py | contracts, geometry, sim.scene |
| tests/test_fixed.py and tests/test_pipeline.py | held capture, sweep, reconstruction, replay, fixtures and CLI |
| tests/test_objects.py and tests/test_evaluation.py | held scene, fixtures and evaluation |

The negative assertion in tests/test_system_carve.py is a firewall check, not an import. Historical benchmark references to the prior evaluator retain their original meaning.

## After approval only

1. Verify [the smoke script](../../tools/smoke.sh) on the held version with the local assets. Retain the result. Run the fixed TLS HTTP/CLI parity test on the replacement. Preserve any still-needed analytic checks from the four legacy test files before removal.
2. Remove src/hangar/{cli.py,contracts.py,geometry.py,recon/,evaluation/,sim/fixed.py,sim/scene.py,sim/fixtures.py}, tools/smoke.sh and those four tests together. Preserve tests/test_scan_pipeline.py, shared artifacts and the new Judge.
3. In pyproject.toml remove the hangar.cli console entry, held Ruff exemptions and the observation-reader contract whose source modules disappear. Prune only the deleted names from the other forbidden-module lists. Keep System, Design, Sim and adapter boundaries intact. Review tools/repo_lint.py HELD for obsolete exceptions. Update active run instructions and regenerate both architecture maps.
4. Recheck imports and commands, run the locked repository gate, rules-redteam and handoff-review. The gate must still exercise both local and HTTP fixed TLS. No deletion or hosting changes are authorized by this checklist.
