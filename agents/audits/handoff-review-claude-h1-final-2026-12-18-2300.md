Verdict: PASS — claude-h1-final (non-merge commits 674c58e, 0a0e400, 5fffcd9, 31ad946)

**Range.** Only the four non-merge commits were reviewed with `git show`. Other threads committed between them, so `git diff` over the span would include work that isn't theirs. Claim: agents/COLLAB.md:985 (doc-only edits to top-level and folder READMEs, deletion of dead files, `agents/` tidy-up).

**Gate.** The full `tools/check.sh` was not rerun here, at the caller's request because of the time budget. The caller reports that `tools/submission/export_repo.py --out /tmp/sub --ref HEAD --check` passed at 05670b0 (371 passed, 14 contracts, repo_lint 0 errors). I did not observe that run. Run here (Observed) with `uv run --locked --python /usr/bin/python3.12`:
- `python tools/repo_lint.py`: 0 errors, 10 RS3 warnings, 0 debts
- `python tools/system_map.py --check`: up to date
- `python tools/arch_graph.py --check`: manifests valid, outputs up to date

## Claims checked against code (all Observed)

- **D30 brake-and-hold.** `src/hangar/sim/experiments/drone/world.py:120-148` `_avoid` sets the stop distance to v²/(2a) + v·latency, holds short of the obstacle, and appends a noisy obstacle point to `blocked`. `_halted` skips the capture (world.py:369). The Spirit profile sets `avoid_range_m=20.0` (profiles.py:215). The doc claim holds, with one caveat (finding 1).
- **Shipped stage loads `spirit-motioncam-l`.** `config/stations/ground-drone.json:39` → `src/hangar/pipeline/stages.py:61`. The config file sets `trackers = "none"`, `navcam = true` and `mount_down_deg = 45`. `_fixes` (world.py:272-290) always adds the fixed-camera fix plus a navcam fix. The README's "nav camera on the wall targets plus the fixed cameras, no total station" is correct.
- **tools/README rows.** `run_report`, `eval_paths` (per-platform marginal 3 mm gain), `coverage_map`, `local_playback`, `roi`, `trade` and `mobile_run` all match their docstrings. Every tools/*.py and *.html is listed. `run_scan.py`/`run_case.py` are still referenced by src/hangar/pipeline/run.py:3, scan.py:3-4, ui/src/report/render.js:141 and ui/src/shell/sec/coverage.js:58, so "they stay" is correct.
- **agents/README export statement.** This matches `tools/submission/export.toml` `keep` (COLLAB, README, audits, plan, research, ux-test) and `private` (plan/intent.md). There is one omission (finding 2).
- **hangar README Names.** `sim.experiments.drone` and `system.experiments.aerial` are imported by `sim/platforms/drone.py` and `system/acquire/{drone,coordinated,deconflict}.py`. `sim/ground` and `system/ground` exist.
- **Deleted folders.** 19 of the 21 deleted blobs have a byte-identical copy at HEAD (matched by git blob hash). `git grep` outside audits/COLLAB finds no link to any deleted path or basename. The only hit is `runs/ui-shots/check-sensors.png` in a prompt, which is a different path.
- **Law.** The diffs add no new "Corey ruled" text. design.md:217 only relabels an existing D27 sentence, and the D27 row exists (design.md:327). The COLLAB claim quotes Corey's request, which is a ledger quote, not law. "Judge = the legacy evaluator, deleted under D29" cites the D29 row (design.md:329, Law).
- **Truth boundary.** These are doc-only edits. No code paths changed.

## Findings

| # | Finding | Location | Grade | Block/note | Fix |
|---|---|---|---|---|---|
| 1 | "the Spirit profile senses to 20 m" overstates the code. `_avoid` uses `avoid_range_m` only as an on/off switch (`is None`) and checks the whole leg, whatever the distance. Nothing applies a 20 m range. | src/hangar/sim/experiments/drone/README.md:40; world.py:126 | Observed | note | Change it to "the Spirit profile turns it on (`avoid_range_m` 20 m is declared but not yet used as a range)". Alternatively, the drone owner applies the range in `_avoid`. |
| 2 | The export statement says `research/` ships but leaves out that `agents/research/playback-examples/*` is `private` and never exported | agents/README.md:15; tools/submission/export.toml:37-40 | Observed | note | Append "and `research/playback-examples/`" to the "leaves out" list |
| 3 | Commit message says "byte-identical", but 2 of the 21 deleted files were older versions: `ui-stage-ia/stages/SCAN.PLT.png` and `SCORE.png` (the newer versions with the same names are in `ui-fresh/screens/stages/`). Nothing linked them, and git history keeps them. | 0a0e400 | Observed | note | None needed; mention it in the handoff entry |
| 4 | docs/design.md is not a README, so the edit is slightly outside the claim's "top-level READMEs and folder READMEs". It is a doc-only legibility fix that matches the claim's intent. | docs/design.md:3,9,217; agents/COLLAB.md:985 | Observed | note | List design.md in the handoff entry as touched |
| 5 | The folder titles now say "live", but both manifests still say `status: experimental`. The audit kept these on purpose because changing them regenerates arch/. | src/hangar/sim/experiments/README.md:5; src/hangar/system/experiments/README.md:5 | Observed | note | Owner (drone platform) to flip the status after submission |
| 6 | There is no H1 final handoff entry in the ledger yet. The claim at COLLAB.md:985 is still open. | agents/COLLAB.md:985 | Observed | note | Add the handoff entry (who, last passing command, failure, result, next) and release the paths |

Blocks: 0.
