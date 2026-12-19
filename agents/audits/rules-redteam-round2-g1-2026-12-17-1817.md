Verdict: AT RISK — backend round 2 G1 at bc1e1a9

G1 misses a low hangar obstruction directly on its path. The selected drone still lacks a registered stage (src/hangar/pipeline/stages.py:49–61).

## Disqualifying paths

**Observed, R7/R10/R12.** No G1 truth reads or case-keyed branches found. Sim writes noisy target and range records and returns true poses separately (src/hangar/sim/ground/execute.py:209–223). System reads the envelope, target margin and observations, resects each stop, then samples measured returns (src/hangar/system/acquire/ground.py:95–112,139–176,186–228). Extend the envelope-only denial test (tests/test_scan_pipeline.py:248–290) to all G1 child steps. Keep partial.

## Rule gaps

- **Observed, R11/R17.** src/hangar/sim/ground/execute.py:119–153 discards low body samples for all hangar geometry. I ran _collisions with G1 Body(0.6, 1.2, 0.15), route [(-1,0),(1,0)], head (1,0,1) and a box from (-0.05,-0.05,0) to (0.05,0.05,0.10) in metres. Put a distant box in the other scene. Swapping labels gave 13 object contacts and zero hangar contacts. Exclude support-floor triangles from the collision scene and require a logged event for either label. Add this failure to tools/submission/rules.toml:166–171.
- **Observed, R2/R8/B2.** src/hangar/sim/platforms/ground.py:41–51 loads X9 scan noise but inherits target assumptions from src/hangar/sim/ground/execute.py:42–47,165–172, including a different instrument's target noise. Record the assumption and sweep range and noise against registration rejection and pose error. Keep partial.
- **Observed, R4/R9/B1/B3.** Ground admission checks one X9 (src/hangar/pipeline/scan.py:90–103). tests/test_ground_stage.py:25–48 checks one stop at 0.8 mrad while the CLI requires 0.3. Cite a scored default-mode G1 run for tools/submission/rules.toml:105,241. The pair is still mocked (tests/test_stage_sequence.py:13–18,52–58). Keep partial pending joint admission and a real paired datum-shift run.

## Hygiene and checks

The [prior review](rules-redteam-round2-2026-12-17-1759.md) covers unchanged submission evidence. No new G1 manifest breach found. No held-out placement opened.

Started at bc1e1a9 on shared main. Drone experiment files changed during review. `uv run --locked python tools/submission/rules_audit.py --run` passed 34 tests in 62.62 s, with 26 rules, 0 met, 21 partial, 5 gap, 0 not applicable and 0 broken references. `.venv/bin/lint-imports` kept 15 contracts.
