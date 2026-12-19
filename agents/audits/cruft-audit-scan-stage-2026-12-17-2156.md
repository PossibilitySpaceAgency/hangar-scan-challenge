Verdict: FINDINGS — scan stage

**Scope.** Scan-stage code only (drone, ground mobile, fixed-TLS fallback, run service, framed planning/platform/calibration modules) at origin/main 032b3f2, judged against the Envelope milestone Corey set ("pick any object and evaluate model coverage and envelope performance"; CE claim, agents/COLLAB.md:387) and his reversal allowing truth on test objects for evaluation. Read-only; nothing but this file written.

## Verdict

None of the scan-stage code is on the Envelope milestone path. The milestone path is `tools/run_case.py` → `sim.cameras`, `system.envelope`, `judge`, `site`, `artifacts` (tools/run_case.py:20-24), and no scan unit is imported by it, by `hangar.judge`, by `hangar.artifacts/__init__`, or by the Envelope/Score UI panels (Observed, grep). The drone and ground-mobile threads are finished Phase A experiments: ~1,950 py lines of code plus tools and tests that only their own runner and test import, with `status: experimental` and no `track:`. Drone's result is recorded in docs/engineering.md § Drone scan. Ground mobile's result is **not** in engineering.md, only in its module README and the ledger. Fixed-TLS (F1) is different. It is the hosted default (`DEFAULT_PIPELINE = "fixed-tls"`, src/hangar/service/contract.py:116), it is wired into the UI's Acquire/Cloud stages (src/hangar/ui/jobs.py:105-123, src/hangar/ui/scans.py, tests/test_ui_server.py:236-273), and `tools/submission/rules.toml` cites its tests as rule evidence. So it is core-adjacent, not cruft, but it sits off the Envelope milestone. The steering risk is that two finished experiments look like live components on the system map: they show up as eight `experimental` modules beside the core ones, and nothing labels them "done, result recorded".

## Ranked findings

| # | Finding | Location | Evidence | Grade | Action |
|---|---|---|---|---|---|
| 1 | No truth-boundary leak found in System-side scan code. Drone `truth` variant feeds truth poses to fusion but is labelled a ceiling. Sim and System run in one process in both runners (no subprocess isolation) | tools/drone_scan.py:10,141; tools/mobile_run.py:8 | System modules import only kernel/site/artifacts/recon (grep); contract "System cannot read scene truth" covers them. The runner is a tool, so the in-process mix is allowed, but it is weaker than F1's subprocess split | Observed (imports); Inferred (no runtime leak) | keep; note in the README if moved |
| 2 | Drone stack is a finished experiment with a recorded result and verdict ("not feasible by Friday; plausible as recovery tool") | src/hangar/sim/drone, src/hangar/system/aerial, tools/drone_scan.py, tests/test_drone_scan.py | Only inbound refs: its tool + test (grep). engineering.md:232-275 holds the tables and verdict. Thread released the paths (COLLAB "Handoff ~13:55 PT drone-scan") | Observed | demote: MOVE to experiments |
| 3 | Ground-mobile stack is finished but **its result is not in engineering.md** | src/hangar/system/mobile/README.md (comparison row lives here), engineering.md § Architecture comparison (no A/B/C row) | grep "mobile" docs/engineering.md: no hits. Ledger GM handoff: A 56.1 / B 76.8 / A+B+C 92.1 % @3 mm | Observed | correct (copy row to engineering.md), then MOVE |
| 4 | Both experiments depend on frozen legacy code slated for deletion | src/hangar/system/mobile/fuse.py imports `hangar.recon.fixed`; tools/mobile_run.py:28-30 and tools/drone_scan.py:31 import `hangar.evaluation` | Ledger: held PLY path (`recon/`, `evaluation/`) is frozen, "H1 deletes originals after ports pass" | Observed | if kept, port to `judge.cloud`; otherwise this blocks the legacy deletion. Another reason to move or cut |
| 5 | F1 fixed-TLS (sim.scanners, system.{acquire,localization,fusion}, pipeline, artifacts/scans.py, config/stations, tools/run_scan.py, tests/test_scan_pipeline.py) is live, off the milestone | service/contract.py:85-116; ui/jobs.py:105-123; ui/scans.py; rules.toml:32,33,85,97,118,157; README.md:13 | Hosted default, UI Acquire/Cloud stages, rule evidence; `track: fallback` | Observed | keep in place |
| 6 | `artifacts/scans.py` (342 lines) sits in the core shared-types package but only F1 uses it. The stage docstring says drones "can reuse" it; neither drone nor mobile does | src/hangar/pipeline/stages.py:24-26; system/aerial uses dict observations (ledger drone handoff) | grep: inbound only from pipeline, sim.scanners, system.{acquire,localization,fusion}, test_scan_pipeline | Observed | keep; correct the docstring claim |
| 7 | Run service is core (track: core, hosting D20/D21) and doesn't need the envelope; it launches `tools/run_scan.py` | src/hangar/service/contract.py:88; deploy/cloudflare/src/index.ts | import-linter contract keeps it subprocess-only | Observed | keep |
| 8 | `tests/test_pipeline.py` was listed in scope but is the held legacy PLY path, not the scan pipeline | tests/test_pipeline.py:9-12 imports `hangar.contracts`, `recon.replay`, `sim.fixtures`, `sim.scene` | Name collides with `hangar.pipeline` | Observed | goes with the held-path decision; rename or delete with it |
| 9 | Framed modules sim.platforms and system.planning are README-only `planned/explore`. design.md cites them as owners of readiness rows | src/hangar/sim/platforms/README.md, src/hangar/system/planning/README.md; design.md:165-166,238,245 | No code; 25–27 lines each | Observed | keep (zero cost) or move with the experiments if the scan roadmap is parked |
| 10 | system.calibration is envelope-stage (`stage: envelope`, `track: optional`), not scan | src/hangar/system/calibration/README.md; design.md:267; design/patterns/README.md:21 | README only | Observed | keep; it belongs to the Envelope milestone's backlog |
| 11 | Phase A tables in design.md still present drone and ground as open threads; the 18:00 gate and the Envelope refocus aren't reflected | docs/design.md:176-202 | Ledger 14:00 PT: Envelope milestone, "scan-stage work: brainstorm only" | Inferred (owner may update after the gate) | correct (roadmap owner) |

Confidence: high on the import and dependency facts (grep-verified). Medium on "no value beyond the recorded result" for drone and mobile, since the drone code is the likely seed of architecture F.

## Recommendation per unit

| Unit | Envelope milestone depends? | Result recorded? | Recommendation | Move cost |
|---|---|---|---|---|
| drone (sim.drone, system.aerial, drone_scan.py, test) | No | Yes (engineering.md § Drone scan) | MOVE to experiments | Low: 2 packages, 1 tool, 1 test; no contract names them; update 2 manifest paths, engineering.md links (2), arch/ regen |
| ground mobile (system.mobile, sim.mobile, mobile_run.py, test) | No | No, only in module README and ledger | Record row in engineering.md, then MOVE | Low: same as drone, plus the `recon.fixed` dependency (port or break at legacy deletion) |
| fixed-TLS F1 (sim.scanners, system.{acquire,localization,fusion}, pipeline, artifacts/scans.py, config/stations, run_scan.py, test_scan_pipeline.py) | No | Yes (engineering.md § Fixed-TLS) | KEEP (hosted default, UI Acquire/Cloud, rules evidence) | High if moved: 3 import contracts, service argv, UI jobs/scans and tests, rules.toml, README:13 |
| run service | No | n/a (infrastructure) | KEEP | n/a |
| sim.platforms, system.planning (README only) | No | n/a | KEEP framed (or park with experiments) | Trivial |
| system.calibration | Envelope backlog | n/a | KEEP | n/a |

**What a MOVE takes (drone, mobile).** Keep the Sim/System split inside the move so the firewall contracts still apply. For example, use `src/hangar/sim/experiments/{drone,mobile}` and `src/hangar/system/experiments/{aerial,mobile}`, or a top-level `experiments/` with its own contracts. A top-level folder outside `hangar.sim` and `hangar.system` would escape "System cannot read scene truth", so it needs new contract rows in pyproject.toml. Also:
- Move tools to `experiments/tools/` or keep their names with new import paths.
- Move tests to `tests/experiments/`, or keep them with a marker so check.sh still runs them.
- Update the manifests' `id:` fields, `tools/system_map.py` (scans `src/hangar` by walk, so in-package moves are picked up automatically) and the `arch/` regen.
- Update the links in engineering.md:234 and in `agents/research/{drone-scan,ground-mobile}.md`.
- Update the ledger ownership rows.

## Safe to delete now

None. Every scan-stage path has at least its own test or tool inbound, and F1 has live consumers. `src/hangar/*/__pycache__` is generated (untracked). CUT is defensible for drone and mobile only after finding 3 is fixed. It costs one engineering.md row, and the trade-off is losing a Level-3 drone registration harness that architecture F would reuse.

## Ask Corey

1. Drone and ground-mobile code: park under an experiments area (keeps the harness for architecture F), or cut now that the numbers are recorded?
2. Should the hosted default and the UI Acquire/Cloud stages stay on F1 while the focus is Envelope, or should the UI hide them behind the experimental toggle until the scan stage resumes?
