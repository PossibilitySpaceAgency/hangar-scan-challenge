Verdict: FAIL — ui-polish (Claude session_01AU6ibb…, 7 commits in 149e1d3^..0111bb6: 149e1d3 cb2aa28 4ab40dd ced49ca 3d58e1b 7e67669 0111bb6)

Reviewer: handoff-review, 12/18 14:08 PT, at HEAD 17ccf3f. Commits from other writers in the range (e5593cf, 4d64598, 1eb282e, 30683f3, 988192a, 17ccf3f) were excluded.

## check.sh

`uv run --locked --python /usr/bin/python3.12 sh tools/check.sh` exited with code 1. Ruff, pyright (0 errors), tests, and import contracts (14 kept, 0 broken) passed. arch_graph was up to date. The first error:

```
system_map: stale arch/system-map.json, arch/system-map.html; run python tools/system_map.py
```

Cause (Observed): 4ab40dd changed the `**Purpose.**` line of `ui/README.md` from "... and a Sim dock" to "... and a run timeline". It did not regenerate `arch/`. The last commit to regenerate the map was cb2aa28, so the generated `purpose` for node `ui` in `arch/system-map.json` (around line 1942) still reads "Sim dock". When `tools/system_map.py` is run locally, the only diff is that one string in each of the two files. I reverted that local test run, so the tree is unchanged.

The rubric stops at a gate failure. Steps 2–4 (scope, standards, ledger entry) were **not** run in full. The notes below are things I saw while reading the per-commit stats. They are not a complete scope review.

## Findings

| # | Finding | Location | Grade | Block/note | Fix |
|---|---|---|---|---|---|
| 1 | check.sh fails: the generated system map is stale after the ui README purpose edit | `ui/README.md:14` (4ab40dd); `arch/system-map.json`, `arch/system-map.html` | Observed | **block** | Run `uv run --locked python tools/system_map.py`, then commit `arch/system-map.{json,html}` (already in the ledger claim as "regen") |
| 2 | Edits outside the ledger claim at `agents/COLLAB.md` 149e1d3. The ledger lists `layers/{ghost,motion,heatmap}.js`, but 7e67669 edits `ui/src/viewport/layers/depth.js`. cb2aa28 edits `ui/src/style.css` (removes dead `.tippy-*` rules, a path Codex claimed earlier), `ui/src/report/render.js`, `ui/package.json` and `ui/package-lock.json`. Also outside it: `ui/scripts/maskRays.test.mjs` and `agents/research/ui-fresh/view-review.md`. The caller's claim list covers most of these, but the ledger does not | per-commit `git show --stat` | Observed | note (needs confirmation in the full step 2 on rerun) | Widen the claim line in `agents/COLLAB.md` to list these paths, or record the owner's ack for `ui/src/style.css`, in the handoff entry |
| 3 | No handoff entry for this thread in the ledger yet. Only the claim (149e1d3) is there | `agents/COLLAB.md` | Observed | note (step 4 not run) | Add the handoff entry: who, last passing command, current failure, measured result, next experiment, and explicit release of each claimed path |

Blocks: 1. Rerun handoff-review after the map is regenerated and check.sh passes. That run will do the full scope and standards pass.
