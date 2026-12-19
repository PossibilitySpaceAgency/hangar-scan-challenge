Verdict: FAIL — claude-fu (3140c77..94de3a5, FU commits only: agents/research/fusion/**, FU entries in agents/COLLAB.md)

Reviewer: handoff-review, 2026-12-18 02:25 UTC. Scope set by the caller: the thread's commits 8fde586, 17f883d, ec44850, 0d1ad2d, 19af354, 4e05354, 9138ca4, 27060bc, e1b230e, 94de3a5.

## check.sh

Not run in full (caller asked to skip full pytest). Steps run with `UV_SYSTEM_CERTS=1 uv run --locked --python /usr/bin/python3.12`:
- ruff format, ruff check: pass. reviews.py: pass.
- pyright: **fail**, 3 errors at tests/test_drone_scan.py:110-112 (first error: `110:46 Argument expression after ** must be a mapping with a "str" key type`).
- repo_lint: **fail**, RS12 src/hangar/sim/experiments/drone/configs has no README.md.

Both failures come from commit 80a9074 (drone thread), not this thread. The rubric says any gate failure is a FAIL, so the verdict stays FAIL until they are fixed. The findings below are this thread's own, and they hold independent of the gate.

## Scope

Every FU commit touches only `agents/research/fusion/**` and `agents/COLLAB.md` (Observed, `git show --stat`). 895332e (design.md, engineering.md) matched the "fusion" grep but is a Gate commit, so it is out of this scope.

## Firewall

Observed: `fuse_prototype.py` reads only the ground run's `system/` outputs, `captures.npz` and `captures.json` (onboard poses, tracker fixes, envelope box, sensor profile), the hangar map and `config/sensors.toml`. It never reads truth. `drone_capture.py:68-72` writes truth only to `private.json`, and `captures.json` gets plan counts (`info`), not poses. `run_fusion.py` finishes every System-side registration (lines 166-204) before it reads the mesh and `private.json` (207-209). Truth feeds only `judge` and `pose_error` and is never fed back. No finding.

## § 6 claims against results/*.json

Observed: every number in the concave nominal, concave fault, voxel sweep, 787 slab and 787 fault tables matches the JSON, as do the derived deltas (+1.5 pp, 0.28 pp, 72 %, +29.7 pp, 12.8 pp, 586/1,686, 0.93 mm). Exceptions are in the table below.

## Findings

| Finding | Location | Grade | Class | Fix |
|---|---|---|---|---|
| The ledger has no handoff entry for the FU thread. The claim (l.492) and the request list (l.507) don't name a last passing command, a current failure, the 787 results or a next experiment, and they don't release or keep `agents/research/fusion/` | agents/COLLAB.md:490-507 | Observed | block | Append one FU handoff entry with all five items and the claim status |
| The size budget contradicts itself and FU-2. "0.5 G points … 7 GB with full provenance at 28 B/point" should be about 14 GB (0.5e9 × 28 B). The rule "never go past 4 mm" makes FU-2's "≤ 70 M points / 787 run ≤ 2 GB" unreachable for the full 787: at 4 mm it is about 0.31 G points, about 4 GB lean. Ledger l.546 confirms that G1 exceeded 70 M even at 2.5 mm | agents/research/fusion/README.md:36, :141 | Observed | block | Correct the arithmetic, then pick one rule: a point budget with coarser voxels or object-level thinning, or the 4 mm cap with a larger disk budget. Make FU-2's done-when consistent with it |
| The concave "first point per voxel" rows can't be reproduced with the current code. `run_fusion` no longer has `union-first` or `anchor-first` variants, and `merge_stream` has no unweighted mode | README.md:83,86; run_fusion.py:155,199-204 | Observed | note | Label the rows as produced at 9138ca4, or restore the variant |
| Dead code: `merge` (with its `weighted=False` path), `drone_cloud` and `voxel_for_budget` have no callers. `voxel_for_budget`'s ladder (1, 1.5, 2, 2.5 mm) also contradicts README's 1.5, 2, 3, 4 mm | fuse_prototype.py:239, :272, :301-302 | Observed | note | Delete them, or align the ladder |
| The 787 reproduce command is missing. The 787 runs needed `--crop-x`, `--voxels 0.003`, `--drone-thin 0.0015` and `--target-spacing 0.35`, but README § 5 gives only the concave commands | README.md:64-71, :111 | Inferred | note | Add the 787 command lines |
| "250 M points over the whole aircraft" and "186 M after a 1.5 mm thin" aren't in the committed JSON | README.md:111 | Observed | note | Write them to results.json, or cite the source |
| The spec predates D33/D34. The drone pose source and FU-1/FU-5 assume total stations, but D34 makes the fixed cameras the default | README.md:16, :140, :144 | Observed | note | Add a line on how the anchor applies to camera-tracked captures, citing D34 |
| The Corey attribution is inline rather than citing the Decisions row | README.md:7 | Observed | note | Cite D27 |
| ruff (10 errors) and pyright (5 errors, unresolved `drone_scan`/`fuse_prototype` imports) fail on `agents/research/fusion` because check.sh doesn't cover `agents/` | agents/research/fusion/*.py | Observed | note | Optional cleanup, since it's a prototype |
