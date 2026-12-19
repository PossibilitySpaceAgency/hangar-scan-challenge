Verdict: PASS — perf (Claude PERF "Cut joint run time and memory", commits dd16bdf f7bbd95)

Range: `git show dd16bdf f7bbd95` (two commits, merges and other threads excluded). Claimed paths per caller and ledger PERF claim (agents/COLLAB.md:635).

## check.sh

- At f7bbd95 (clean `git archive` snapshot in /tmp, `UV_PYTHON=/usr/bin/python3.12 uv run --locked sh tools/check.sh`): **rc 0**, ruff "All checks passed!", pytest 260 passed. Observed.
- At current HEAD 34bf580 (merge of origin/main): **rc 1** in `tools/arch_graph.py --check`: `owner must be one of claude, codex, corey` in src/hangar/sim/platforms/README.md and src/hangar/system/acquire/README.md (`owner: claude-ol`), and pipeline README `depends_on 'sim.platforms' / 'system.acquire' is not a known manifest id` (follows from the first two). Introduced by Claude OL's e5eb8f3 (`git log -S "owner: claude-ol"`), not by this thread; f7bbd95 alone passes arch_graph. Observed. Not a block on PERF, but main is red and OL must fix it.

## Scope

`git show --stat`: agents/COLLAB.md, src/hangar/pipeline/README.md, src/hangar/pipeline/run.py, src/hangar/system/acquire/ground.py, src/hangar/system/ground/fuse.py, src/hangar/system/fusion/tiles.py, tests/test_ground_stage.py, tests/test_stage_sequence.py, tests/test_fusion_tiles.py. All inside the claim. Observed.

## Correctness checked

- run.py:259 skips the stage fuse only for role `"ground"`; the standalone `--stage ground` runs with role `""` and still fuses. Observed.
- The `budget` parameter has a caller: src/hangar/system/acquire/drone.py:263 passes `MAX_POINTS * 9 // 10`. Not dead. Observed.
- `_occupied_over` (tiles.py:158) sums distinct keys per partition file. Partitions are 240 mm tiles (tiles.py:138) and every ladder width divides 240 mm, so no voxel spans two files and the sum is exact. `_merge` emits at least one point per key, so a skip never drops a voxel that would have fit. Only runs when raw > cap. Observed.
- `scan_directions` gather is tested bit-identical to the full window (tests/test_ground_stage.py:105). Observed.
- Truth: no new reads of object geometry, poses, case identity or private.json. Debt: no new per-file ignores or DEBT entries (`noqa: PLR0913` at tiles.py:188 predates the range). Law: no Corey-ruled wording. Observed.

## Findings

| # | Finding | Location | Grade | Class | Fix |
|---|---|---|---|---|---|
| 1 | Docstring describes the rejected design: "A joint fuse passes the cap less the drone's raw returns, so it merges at the first voxel". The only caller passes a fixed 90 % share, and the handoff entry says sizing from the drone count was tried and rejected (32.2 % vs 35.4 % at 3 mm). | src/hangar/system/acquire/ground.py:205-206; drone.py:263 | Observed | note | "A joint fuse passes its share of the cap (drone.fuse: 90 %)." |
| 2 | Joint runs no longer write `ground/result/cloud.ply`, but the accuracy thread's `ground_cloud()` (anchor variant) reads it. It works on runs from before dd16bdf (e.g. ol-joint/concave-a2) but raises FileNotFoundError on any joint run made since. AC's path, added after dd16bdf (b68a29a); the PERF handoff entry doesn't flag the removed artifact. | agents/research/accuracy/reregister.py:68; src/hangar/pipeline/run.py:259 | Observed (code read, not executed) | note | Add one ledger line to Claude AC: the anchor variant must build the ground cloud from `GroundStage.returns` or re-fuse the ground, not read `ground/result/`. |
| 3 | A loop over a one-element tuple is left over from the three-file check. | src/hangar/pipeline/run.py:279-281 | Observed | note | `if not (ground / "poses.json").is_file(): raise ...` |
| 4 | The measured results (787 joint 684 → 537 s, peak 5.2 → 2.2 GB; fuse 188 → 144 s; 2.5 vs 1.5 mm accuracy finding) appear only in the ledger. AGENTS.md says lasting evidence goes in docs/engineering.md. | agents/COLLAB.md:644; docs/engineering.md (no entry) | Observed | note | Add one row to docs/engineering.md, written by its owner. |
| 5 | The thread rewrote this paragraph but kept its stale last sentence: "This produces a ground-only cloud until the drone adapter is released." The drone stage is released (`ground-drone`). | src/hangar/pipeline/README.md:46 | Observed | note | Drop the sentence or say `--stage ground` produces a ground-only cloud. |
| 6 | The fusion README ladder description doesn't mention the key-count skip. It is still accurate, since the skip is an optimisation with the same outcome. | src/hangar/system/fusion/README.md:23 | Observed | note | Optional: "A voxel whose occupied-key count already exceeds the cap is skipped without merging." |
| 7 | Ledger handoff entry names who, the last passing command, the measured result and the next experiment, and releases all four paths. It doesn't state "current failure" explicitly (the row says none). | agents/COLLAB.md:40, 644 | Observed | note | Add "Current failure: none" to the entry. |

Blocks: 0.
