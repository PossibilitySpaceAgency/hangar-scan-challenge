Verdict: AT RISK — backend round 2 at f2d3c1f

The selected ground and drone system has no executable registry entry at this revision. A judge can reproduce only the fallback through the scan CLI.

## Disqualifying paths

**Observed, R7/R10/R12.** No direct truth read or object-keyed decision found in the registered System path. The launcher limits environment and arguments (src/hangar/pipeline/run.py:40–50), runs in scratch before archival (:203–210), and keeps the datum injection on the Sim side (:226–237). Case metadata joins the folder after System exits (src/hangar/pipeline/cases.py:74–94). Targets come from the envelope (src/hangar/pipeline/system_side.py:35–45), and the lab route serves results (src/hangar/lab/server.py:362–371). The real denied-read probe exercises only envelope processing (tests/test_scan_pipeline.py:248–290). Keep partial. Repeat the probe for plan, localize and fuse on both platforms, comparing against an ordinary replay. Production file permissions remain unproven.

## Rule gaps

- **Observed, R9/B1/B3.** src/hangar/pipeline/stages.py:49–55 registers only fixed TLS. tests/test_stage_sequence.py:13–18,52–55 replaces both sides. tests/test_service.py:204–219 checks fallback byte parity and tests/test_scan_pipeline.py:79–88 checks fallback geometry. In tools/submission/rules.toml:99–108,234–244 scope both met claims to the fallback or mark partial for the intended submission. B3 (:254–260) cites a single-platform experiment. Mark gap until a controlled offset between two real stage outputs is measured before and after alignment.
- **Observed, R1/R2/R4/B2/S3.** src/hangar/pipeline/admission.py:14–27 counts cameras and stations. tests/test_bom.py:119–125 samples one scanner and one platform. tests/test_scan_pipeline.py:115–133 measures one wall. Keep partial. Check every installed unit in the joint config, including payloads, and test the count boundary and source fields on that config. src/hangar/pipeline/run.py:36–37 assumes camera duration. Verify acquisition and travel timing against selected product limits before quoting total time.
- **Observed, R8.** src/hangar/sim/cameras/capture.py:141–161 perturbs mounts and supplies matched landmarks. src/hangar/system/envelope/carve/registration.py:22–47,55–74 fits poses and rejects excessive movement. tests/test_system_carve.py:246–273 supports quarantine and persistent rotation. Keep partial pending survey and correspondence error trials.
- **Observed, R11/R17.** src/hangar/sim/scanners/tls.py:94–101 checks station-center clearance at setup. tests/test_scan_pipeline.py:153–159 passes a fabricated event to aggregation. Keep partial and add forced body contacts with the object, structure and second platform through to viewer logs.
- **Observed, R6/S4/S5 and R13/S1/S2.** Keep partial. tests/test_service.py:169–226 exercises local fallback delivery. tests/test_bom.py:137–142 checks a candidate PDF signature only. Require exported joint-run parity and check rendered item, source and justification columns against the final assembly.
- **Observed, B5.** tools/submission/rules.toml:271–276 already acknowledges exposure. tests/test_scan_pipeline.py:185–206 checks selection only. Reserve fresh placements before judging generalization.

## Hygiene and checks

**Observed.** README.md:30–33 describes obsolete case storage. src/hangar/pipeline/README.md:29 describes managed records. Point the root instructions there. No additional manifest breach found in the reviewed path.

At f2d3c1f, `uv run --locked python tools/submission/rules_audit.py --run` passed 29 tests in 60.04 s. Of 26 rules, 2 met, 19 partial, 5 gap, 0 not applicable and 0 broken references. `.venv/bin/lint-imports` kept all 15 contracts. No new held-out run, deployment or independent hardware validation performed. First retest a registered joint run on a synthetic asymmetric fixture with a known datum shift and denied private reads.
