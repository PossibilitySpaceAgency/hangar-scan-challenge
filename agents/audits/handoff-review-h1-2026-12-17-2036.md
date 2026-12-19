Verdict: FAIL — h1 (14492bc..e5d3152)

**FAIL** — H1 (hygiene lead), range 14492bc..e5d3152, H1 commits only: 8a8890d "Repo standards RS1-RS10, enforced in check.sh", e5d3152 "Add the handoff-review agent (RS10) and point AGENTS.md at it". Other commits in the range (0c233fa, e20860a) belong to other threads and were not reviewed.

Reviewer: handoff-review agent (Claude subagent), 2026-12-17 20:36 UTC. Read-only; no file changed except this report.

## check.sh

`uv run --locked --python /usr/bin/python3.12 sh tools/check.sh` → exit 0, run at e5d3152 (= origin/main).
ruff format/check clean, pyright clean, lint-imports 9 kept / 0 broken, arch_graph valid (3 warnings: `src/hangar/{evaluation,recon,sim}` legacy folders have code but no README manifest), repo_lint 0 errors / 3 debts, pytest 135 passed, catalog validate warnings only.

## Ledger

The H1 handoff entry has not been written yet (caller says so). Not graded as a block here; it must still name who, the last passing command, the current failure, the measured result, the next experiment, and release or keep each claimed path. It should also record the out-of-claim edits (finding 1).

## Findings

| # | Finding | Location | Grade | Block/note | Smallest fix |
|---|---|---|---|---|---|
| 1 | Edits outside the claim with no recorded owner consent. The H1 claim names its paths and says "Existing violations in other owners' code go in a named debt list, not edits to their files", yet 8a8890d edits system-lead files (`tools/design_study.py:7`, `tools/kernel_coverage.py:1`, `src/hangar/design/README.md:18`, `src/hangar/kernel/README.md:16`; owner per COLLAB.md:18 and :205) plus `tests/test_site.py:44` and `src/hangar/__init__.py:1`. The edits are trivial and correct (remove citations of withdrawn D3/D6, add a package docstring, ruff SIM300), but the ledger has no consent and the claim text forbids them. | `agents/COLLAB.md:297`; files listed | Observed | **block** | In the H1 handoff entry, list these six paths as one-time citation/lint fixes required by RS4/RS6, and either widen the claim retroactively with the reason or get the system lead's ack in the ledger. No code change needed. |
| 2 | RS8 says every module folder has a README manifest, but `src/hangar/{evaluation,recon,sim}` don't; arch_graph only warns, and they are not in DEBT. RS9 says existing violations are listed with their owner. | `docs/design.md:105`, `docs/design.md:103`; check.sh arch_graph warnings | Observed | note | Add an explicit exemption to RS8 for the held fixed-station path (D13), or list the three folders as debt with owner (system lead / sim owner). |
| 3 | RS1 text and code disagree: `DOCS_DIR` allows `docs/gmr-hsc-ui-mock.html`, but RS1 and the error message ("docs/ holds only design.md and engineering.md") omit it. | `tools/repo_lint.py:25`, `tools/repo_lint.py:87`, `docs/design.md:98` | Observed | note | Name the mock in RS1 (or drop it from the allowed set) and make the message match. |
| 4 | Test docstring overclaims: "each standard flags a violation and passes a clean case", but only `slug`, `check_doc_set` and `check_decisions` are tested; `check_links`, `check_budgets`, `check_tests` and stale-DEBT detection have no test and no clean case is asserted. | `tests/test_repo_lint.py:1` | Observed | note | Either add one flag/clean test per remaining check (tmp_path + monkeypatched ROOT, as the decisions test does), or narrow the docstring. |
| 5 | RS5 "imported by at least one test" is checked by a word-boundary regex over all test text, so a comment mention or a subpackage import (`hangar.sim.cameras` satisfies `hangar.sim`) counts. Weaker than the standard says. | `tools/repo_lint.py:213` | Observed | note | Match `import X` / `from X import` lines (or parse with `ast`) for the exact dotted name, or reword RS5 to "named by". |
| 6 | RS4 check skips `docs/design.md` itself, so a body citation of a withdrawn decision there would pass. None exists today (grep for D3/D6 hits only their own rows). | `tools/repo_lint.py:186` | Observed | note | Skip only the Decisions table rows, not the whole file. |
| 7 | Docs move with code: README's check.sh comment doesn't mention the new repo_lint step (or the standards). | `README.md:21` | Observed | note | `# lint, types, import contracts, arch graph, repo standards, tests, catalog`. |
| 8 | New docstring line is 110 chars, over the 100 `line-length` (E501 not selected, formatter doesn't wrap docstrings). | `tools/design_study.py:7` | Observed | note | Wrap the line. |
| 9 | RS6 promises "no dead code", but the ruff set (F, ERA, ARG) catches unused imports/variables/args and commented-out code, not unused functions or modules. | `docs/design.md:103`, `pyproject.toml:35-44` | Inferred | note | Say "no unused imports, variables or commented-out code" or add `vulture` with a whitelist. |
| 10 | Anchor slugging ignores GitHub's `-1` suffix for duplicate headings, so a link to a repeated heading would be reported missing. No current false positive. | `tools/repo_lint.py:116-123` | Inferred | note | Count duplicates when building the anchor set. |

## Passed checks (no finding)

- Names/vocabulary: no `utils`/`helpers`/`manager`/`misc`; `repo_lint`, `Finding`, `check_*` are plain.
- Debt ratchet: per-file ignores and `DEBT` are the initial baseline introduced by this commit, each with an owner; repo_lint fails on stale debt. RS3 function limits match ruff defaults (PLR0913 5 args, PLR0912 12 branches, PLR0915 50 statements, mccabe 12).
- Boundaries: new independence contract over sim/system/judge/design/ui and catalog-upstream contract both kept; `tools/repo_lint.py` is a standalone CLI with no part imports.
- Law: "Firm per D8" (design.md:94), "(D2)", "(D15)", "(D13)" all cite Law rows that quote Corey (design.md:276, 282, 287, 289). AGENTS.md change cites RS10 as a convention. No invented rulings.
- Truth: nothing in the diff reads object geometry, poses, case identity or `private.json`.
- `.claude/agents/handoff-review.md` references `rules-redteam`, which exists in `.claude/agents/`.
