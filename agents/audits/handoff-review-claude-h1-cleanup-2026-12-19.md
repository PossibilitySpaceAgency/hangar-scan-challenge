Verdict: FAIL — claude-h1-cleanup ed51ad4, 5b0d958, 24d1fbb, 508105b, 66f0efe, 2dc1bd8 (HEAD 2dc1bd8)

Reviewer: handoff-review (Claude subagent), 2026-12-19. Read-only; this report is the only file written.

## Gate

- The caller verified `uv run --locked --python /usr/bin/python3.12 python tools/submission/export_repo.py --out /tmp/sub5 --ref HEAD --check` at 66f0efe: 373 passed, 3 skipped. I did not rerun the full check.sh.
- 2dc1bd8 came after that run and changes `export.toml` and the ledger. At 2dc1bd8 I ran `tools/repo_lint.py` (main: 0 errors, 10 warnings, 0 debts) and `pytest tests/test_repo_lint.py tests/test_submission.py` (13 passed).
- I rebuilt the export at 2dc1bd8 without `--check` in `/tmp/hrv_sub`: 1,192 files, 198 under `agents/`. `repo_lint` passes inside it (0 errors).
- Caveat: `export_repo.py` reads `export.toml` from the working tree, not from `--ref`, so `--ref <old sha>` does not reproduce an old export. I evaluated the pre-24d1fbb rules with fnmatch directly.

## Scope

Changed paths: README.md, docs/design.md, AGENTS.md, tools/repo_lint.py, tools/system_map.py, tests/test_repo_lint.py, tools/submission/export.toml, agents/COLLAB.md. These are all in the caller's list. The remaining paths fall outside it:

- `arch/system-map.{html,json}`: regenerated output of the claimed system_map.py, so acceptable.
- `docs/how-a-scan-works.md`: a one-line anchor fix forced by the README heading rename. H1 created this file.
- `tools/submission/export_repo.py`: name-only edits to comments. H1 claimed it earlier.
- `agents/research/demo-video/README.md`: name-only edit to another thread's file.

None of these changes behaviour. However, the ledger has no claim for this thread at all (see finding 1).

## Private material in the export (focus question)

- I grepped the 2dc1bd8 export for `interview|hiring|recruit|job offer` and for personal mail domains. There are no hits.
- The tracked files that do contain interview or hiring text are all excluded. `agents/audits/final-review-2026-12-18.md`, `cruft-audit-repo-2026-12-18-0518.md`, `cruft-audit-repo-2026-12-18-1446.md` (newly added to `private` in 2dc1bd8) and `handoff-review-claude-h1-export-2026-12-18-1531.md` are in `private`. `agents/notes/*` is caught by `exclude`.
- The secret scan includes the committer email. The commit author is the noreply address.

## Findings

| # | Finding | Location | Grade | Block / note | Fix |
|---|---|---|---|---|---|
| 1 | No ledger claim was made before editing. Every earlier H1 claim was released at COLLAB.md:1007 ("Releases all H1 claims") and :1016 ("Releases the export claim"). The handoff entry then "Releases `export.toml`", a claim that does not exist, and does not mention the other paths it touched: README, design.md, AGENTS.md, repo_lint/system_map/test, export_repo.py, how-a-scan-works.md, arch/*, and the demo-video README (another thread's file). It also gives no "current failure" line. | agents/COLLAB.md:1023 | Observed | block | Amend the entry to list every touched path and release it explicitly. Add "Current failure: none". Ask the demo-video owner to acknowledge the name-only edit. |
| 2 | The ledger's last passing command and counts are for 66f0efe, but 2dc1bd8 changes `export.toml` afterwards. At 2dc1bd8 the export has 1,192 files and 198 under agents/, not the 1,193 / ~199 the entry gives. | agents/COLLAB.md:1023 | Observed | note | Restate the counts at 2dc1bd8, or say the run predates the last `private` line. |
| 3 | The allowlist breaks 5 links in the exported ledger, even though the keep comment promises "only the research that an exported file links or reads, one link deep". COLLAB.md is exported precisely because the agent orchestration is judged. These four targets were exported before 24d1fbb and are missing now: `research/path-eval/floor-trial.json` (:890), `research/edge-cases/floor-ab/README.md` (:891), `research/path-eval/codex-routing-prompt.md#validation` (:912) and `research/path-eval/codex-planner-review.md` (:926, :963). `repo_lint` cannot catch this because `agents/` is in `PRIVATE_PREFIXES` (tools/repo_lint.py:28). | tools/submission/export.toml:23-99; agents/COLLAB.md:890,891,912,926,963 | Observed | block | Add the four files to `keep`. They contain nothing private beyond the project lead's first name, which COLLAB.md already carries. Alternatively, record in the entry that ledger links into unexported research are accepted. |
| 4 | Some broken links in exported agents/ files predate this range, because their targets were already `private`. COLLAB.md:87-88 (backend prompts), :760, :991 and :1016 (private audits); audits/cascade-audit-2026-12-18-0620.md:6; audits/workflow-cascade.md:41; audits/wp6-legacy.md:22 (`tools/smoke.sh` is missing in main too); research/ui-fresh/README.md:89 (history/, screens/); research/ui-selection-panels/selection-panels-fr.md:6. | as listed | Observed | note | Accept and document this, or strip the links in the export. A link check over exported `agents/*.md` in `export_repo.py --check` would keep it honest. |
| 5 | Dead keep entry: `agents/ux-test/findings/README.md` is in `keep`, but `private` drops `agents/ux-test/findings/*`, so the file is never exported. | tools/submission/export.toml:41, :124 | Observed | note | Delete the keep line, or narrow the private glob. |
| 6 | The ledger says 5b0d958 took names out of "module READMEs". That commit touched none. The src module READMEs were done in 8a0a8d7, which is not listed. The name still appears in exported module and folder READMEs: ui/src/chrome/bom/README.md:3-4, ui/src/panels/shared/product/README.md:10, deploy/cloudflare/README.md:5, review/cruft-audit/README.md:36, review/handoff-review/README.md:22, review/ux-review/README.md:18. | agents/COLLAB.md:1023 | Observed | note | Cite 8a0a8d7 and narrow the claim to "src module READMEs", or finish the sweep. |
| 7 | Exported judge-facing data still quotes the lead by name: config/assemblies/ground-drone.toml:17,120,129,158,168 (assembly justifications, which feed the BOM PDF Notes), config/trades.toml:87,177,291,302, config/stations/ground-drone.json:3 and arch/system-map.json notes. These files are outside the claim, so this is not a regression. It does mean "names out" is partial. | as listed | Observed (BOM PDF propagation Inferred) | note | Decide whether names-out covers config/ and the generated map. If so, queue it for the config owner. |
| 8 | The README's "no names" claim conflicts with the hosted URL, which contains the lead's full name (`hangar-scan.corey-doney.workers.dev`). This is the real deliverable link, so it cannot just be edited. | README.md:21 | Observed | note | Ask the project lead whether to add a custom domain or route. Spending and external setup are his call. |
| 9 | Typo: "(The project lead, D19)" has a capital T mid-sentence. | docs/design.md:161 | Observed | note | Change it to "(project lead, D19)". |
| 10 | README accuracy: I checked the rows against the prior table. The values, the three one-drone-floor rows, the placement-b numbers, `scan --rejudge` (OBJECT is optional at src/hangar/pipeline/scan.py:62) and 15/20 sensors are all unchanged and consistent. "every public placement" swaps "public" in for the CLI's own "non-held-out" (scan.py:73) and clashes with the `public/` run folder. how-a-scan-works.md:34 still says only the air compressor was rerun at aa64f33, while the README marks three rows. | README.md:58; docs/how-a-scan-works.md:34 | Observed | note | Say "every non-held-out placement". Make how-a-scan-works match the three rerun rows (owner of that file). |
| 11 | Law and vocabulary: the Decisions column rename is applied in step everywhere. design.md:299 header, tools/system_map.py:378, the repo_lint message and test, AGENTS.md and RS4 text all use "project lead". No convention is described as a ruling. There are no new DEBT or per-file ignores, and no code touches truth. | docs/design.md:299; tools/system_map.py:378 | Observed | note | None. |

Blocks: 2 (findings 1 and 3). Both fixes are a few lines each: amend the ledger entry, and add four paths to `export.toml` `keep`.
