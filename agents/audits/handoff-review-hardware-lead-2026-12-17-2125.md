Verdict: PASS — hardware-lead (H2/H3) rerun: commits 6761ab9, e968d83, abf4f42, c50b3a5, fb78028, aa9a08d, 42b9976, 4f1c69d (HEAD 4f1c69d)

Reviewer: handoff-review (Claude, read-only). Rubric: review/handoff-review/README.md. Rerun of `agents/audits/handoff-review-hardware-lead-2026-12-17-2110.md` (FAIL, 3 blocks). Only the eight listed commits were reviewed (`git show <sha>`); other writers' interleaved commits were not. The first six were reviewed in the previous report; this pass reads 42b9976 and 4f1c69d in full and rechecks every earlier finding.

## check.sh

`cd /home/claude/GMR && unset UV_NATIVE_TLS; uv run --locked --python /usr/bin/python3.12 sh tools/check.sh` → **exit 0** on 4f1c69d (after fetch + fast-forward, clean tree). pyright 0 errors, system_map up to date, repo_lint 0 errors / 2 debts (tools/arch_graph.py and tools/kernel_coverage.py, neither the hardware lead's), reviews 4 reviewers / 0 errors, pytest 185 passed, validate.py 171 entries 0 errors, 21 price / declared-gap warnings.

## Previous blocks

| # | Previous block | Status | Evidence |
|---|---|---|---|
| 1 | Out-of-claim edits unrecorded; `agents/research/hw-*.md` unclaimed | **Fixed** (Observed) | Claim row now includes `agents/research/hw-*.md` (agents/COLLAB.md:20). Handoff entry has an "Edits outside the claim (H1 and owners, please acknowledge)" line naming tools/check.sh, pyproject.toml + uv.lock, tools/repo_lint.py and arch/ (agents/COLLAB.md:344) |
| 2 | Battery-kind sets disagree | **Fixed** (Observed) | Both sets are `{amr, legged, drone, lift, humanoid, mobile-manipulator}` (config/validate.py:88, src/hangar/catalog/bom.py:26), equal to config/README.md:70. `test_battery_kinds_agree_with_validator` (tests/test_bom.py:173-182) loads validate.py by path and asserts equality; passes. Validator now warns on `robotnik-rb-kairos-plus` missing `charge_h`, as expected |
| 3 | Manifest outputs omit index.json / catalog.json | **Fixed** (Observed) | src/hangar/catalog/README.md:9 lists `runs/bom/index.json, runs/bom/catalog.json`; arch/hsc.architecture.json:173-174 regenerated; system_map up to date |

## Findings (this pass)

| # | Finding | Location | Grade | Block/note | Fix |
|---|---|---|---|---|---|
| 1 | Previous note 4 (simulator overclaim) fixed: the README now says sims are "meant to" load assemblies and are not wired yet | config/assemblies/README.md:3 | Observed | note | — |
| 2 | Previous note 5 fixed: `Assembly.raw` and `Product.value()` removed; `installation` is now emitted in bom.json and documented as such | src/hangar/catalog/assembly.py:68-69; src/hangar/catalog/bom.py:178; config/assemblies/README.md:31 | Observed | note | — |
| 3 | Previous note 6 fixed: price tiers age against the assembly `date` (catalogue-wide: newest price date), not `date.today()`. Side effect: an assembly or price with no parseable date ages as 0 days, so it can never be `dated`. All four assemblies set `date` today, so no current effect | src/hangar/catalog/products.py:45-49,103 | Observed | note | Optionally make `date` required in `load_assembly`, or say in catalog README that undated prices show `published` |
| 4 | Previous note 9 fixed: the drone justification now cites "the largest sample object (about 2,250 m2 of surface)" rather than a named aircraft; the plain-matte photogrammetry risk is added as an assumption | config/assemblies/drone-photogrammetry.toml:14,28 | Observed | note | Still run `rules-redteam` before any assembly reaches `submission` |
| 5 | `hsc.bom/1` and `hsc.catalog/1` changed shape a third time (bom.json `installation`, each price `as_of`, catalog.json top-level `as_of`) without a version bump. Additive; the UI does not read these files yet (no matches under ui/ or src/hangar/ui/), and the ledger has only just requested the endpoints. Same as previous note 7 | src/hangar/catalog/bom.py:178; src/hangar/catalog/products.py:119,221 | Observed | note | Freeze the shape now that a UI request is out (agents/COLLAB.md:345); bump to `/2` on any further change |
| 6 | Previous note 8 still open: the five catalog-owned cross-part files (`hsc.bom/1`, `hsc.bom-index/1`, `hsc.catalog/1`, `hsc.sensor-config/1`, `hsc.compliance/1`) are not listed in the artifacts registry, while the ledger now asks the UI to consume three of them | src/hangar/artifacts/README.md:23-26; agents/COLLAB.md:345 | Inferred | note | Ask the artifacts owner to add rows, or state in catalog README that these are catalog-owned files for the UI |
| 7 | 4f1c69d also commits the previous audit report into `agents/audits/`, which the ledger assigns to review agents (agents/COLLAB.md:24). Harmless (the report was written by a review agent for this thread), but the commit was the hardware lead's | agents/audits/handoff-review-hardware-lead-2026-12-17-2110.md | Observed | note | None needed; review agents commit their own reports from now on |
| 8 | The UI request in the ledger points to a spec at `/mnt/project-files/ui/selection-panels/selection-panels-fr.md`, outside the repo; a Codex session working from the repo alone may not see it. The endpoint list itself is complete in the entry | agents/COLLAB.md:345 | Inferred | note | Keep the endpoint list in the ledger as the source of truth, or copy the spec into the repo under the UI owner's path |
| 9 | Scope: 42b9976 touches only claimed paths plus shared arch/; 4f1c69d touches agents/COLLAB.md (shared ledger) and agents/audits/ (finding 7). No new per-file ignores or DEBT entries. No text claims a Corey ruling; thresholds stay labelled conventions. No object geometry, true poses or private.json read | git show --stat 42b9976 4f1c69d | Observed | note | — |

## Ledger entry (step 4)

Present at agents/COLLAB.md:340-347. Names who (Claude hardware lead), the commits, last passing command (check.sh, 181 passed at the time; 185 now with other writers' tests), measured result (171 products, 1,298 graded values, three assemblies with totals and sensor counts), current failure (none; open data gaps listed), next experiment (promote one assembly to `submission`, close Rule 16 links and placeholder prices) and paths (all kept, explicitly). Out-of-claim edits are listed for acknowledgement. Acknowledgement from H1 is still pending; that is the owner's step, not a block.

## Result

All three previous blocks are fixed; check.sh passes; no new blocks. PASS.
