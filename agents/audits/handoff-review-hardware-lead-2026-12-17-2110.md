Verdict: FAIL — hardware-lead (H2/H3) commits 6761ab9, e968d83, abf4f42, c50b3a5, fb78028, aa9a08d (HEAD aa9a08d)

Reviewer: handoff-review (Claude, read-only). Rubric: review/handoff-review/README.md. Only the six listed commits were reviewed; other writers' interleaved commits were not. Supersedes `agents/audits/handoff-hardware-lead-2026-12-17-2100.md`, which stopped at another writer's stale system map.

## check.sh

`cd /home/claude/GMR && unset UV_NATIVE_TLS; uv run --locked --python /usr/bin/python3.12 sh tools/check.sh` → **exit 0** on aa9a08d (after `git fetch` + fast-forward). ruff, pyright, lint-imports, arch_graph, system_map up to date, repo_lint 0 errors / 2 debts (neither the hardware lead's), reviews 4/0, pytest 179 passed, validate.py 171 entries 0 errors with 20 declared-gap / unverified-price warnings.

## Scope

| Path | In claim? | Judgment |
|---|---|---|
| src/hangar/catalog/, config/{sensors,platforms,components}.toml, config/assemblies/, config/README.md, config/validate.py, tools/bom.py, tests/test_bom.py | Yes | — |
| arch/hsc.architecture.json | Shared ("whoever changes a manifest regenerates arch/", COLLAB.md:22) | Acceptable |
| tools/check.sh (one line) | No; H1 repo-standards claim (COLLAB.md:297) | Needs recording (finding 1) |
| pyproject.toml dev group + uv.lock (reportlab) | No; H1 claims only `[tool.ruff]` and import-linter; dependencies unowned | Acceptable as shared once recorded (finding 1) |
| tools/repo_lint.py (own DEBT line removed) | No; H1 owns the file | The ratchet requires removing a fixed item; acceptable once recorded (finding 1) |
| agents/research/hw-*.md | No; `.local/` housekeeping is H1's, other threads claim their own research notes (COLLAB.md:25) | Acceptable once claimed (finding 1) |

## Findings

| # | Finding | Location | Grade | Block/note | Fix |
|---|---|---|---|---|---|
| 1 | Edits outside the claim with no owner consent in the ledger: check.sh line, pyproject/uv.lock dependency, repo_lint DEBT removal, four `agents/research/hw-*.md` notes. No hardware-lead handoff entry exists yet (COLLAB.md:248-252 is the claim only). Precedent: H1 recorded its own out-of-claim edits after a block (COLLAB.md:299) | agents/COLLAB.md:250; tools/check.sh:13; pyproject.toml:21; tools/repo_lint.py:38-41 | Observed | **block** | In the handoff entry, add an "Edits outside the claim" line naming each path and asking H1 to acknowledge; add `agents/research/hw-*.md` to the claim row (COLLAB.md:20) |
| 2 | Battery-kind rule (Rule 3) has three homes that disagree. README says `drone, legged, amr, humanoid, mobile-manipulator, lift`; validate.py checks only `amr, legged, drone, lift`; bom.py compliance checks `amr, legged, drone, humanoid, mobile-manipulator` (no `lift`). Result: `robotnik-rb-kairos-plus` (mobile-manipulator, no `charge_h`) gets no validator warning, and a lift in an assembly would pass R3-battery | config/README.md:70; config/validate.py:87; src/hangar/catalog/bom.py:25 | Observed | **block** | Make both sets equal to the README list (validate.py stays stdlib-only, so keep one constant there and import nothing; add a test that `bom.BATTERY_KINDS` equals the validator's set) |
| 3 | Manifest outputs omit two files the UI reads: `runs/bom/index.json` (`hsc.bom-index/1`) and `runs/bom/catalog.json` (`hsc.catalog/1`), both added in c50b3a5 and described only in the body | src/hangar/catalog/README.md:9 | Observed | **block** | Add `index.json, catalog.json` to `outputs:` and regenerate `arch/` |
| 4 | Doc overclaims a consumer: "The BOM, the sensor config file and the simulator all read the same file". No code under src/hangar/sim or system reads assemblies (grep) | config/assemblies/README.md:3 | Observed | note | "…and the simulator will read" or drop the simulator until it does |
| 5 | Dead weight: `Assembly.installation` and `Assembly.raw` are set but never read; `Product.value()` is never called. `installation` is documented as "fixed sensor poses" though nothing uses it | src/hangar/catalog/assembly.py:68-69,171-172; src/hangar/catalog/products.py:69; config/assemblies/README.md:31 | Observed | note | Remove, or wire `installation` to the sensor config (it is the hook for Codex's request, COLLAB.md:325) and say so |
| 6 | "Pure function of the catalogue and the assembly" is not quite true: `Price.confidence` reads today's date (`dated` tier), so bom.json and catalog.json change with the calendar | src/hangar/catalog/bom.py:3; src/hangar/catalog/products.py:38-44,101 | Observed | note | Age against the assembly `date` (or a passed-in date) instead of `date.today()` |
| 7 | `hsc.bom/1` and `hsc.catalog/1` changed shape twice inside the range (fb78028 added `confidence`/`confidence_usd`, aa9a08d added `date` and two tiers) without a version bump. Additive and unreleased, but the UI may already read them | src/hangar/catalog/bom.py:16,184; src/hangar/catalog/products.py:105-117 | Observed | note | Fine before first handoff; bump on any further shape change once the UI consumes it |
| 8 | Cross-part files (catalog → UI, submission) are defined in `catalog/`, not registered in `src/hangar/artifacts/`. Ledger accepted the BOM in catalog (COLLAB.md:277), and every file carries a `schema` string, so this is a registry gap rather than a boundary break | src/hangar/catalog/bom.py:16-18; src/hangar/artifacts/README.md (table) | Inferred | note | Ask the artifacts owner (system lead) to list the `hsc.bom/1`, `hsc.sensor-config/1`, `hsc.compliance/1`, `hsc.catalog/1`, `hsc.bom-index/1` files, or state in catalog README that they are catalog-owned files for the UI |
| 9 | A premium-line justification sizes the drones against "a 787-sized object". The 787 is a supplied sample case (docs/design.md:121), not the hidden object's file, so this is not a truth read; but submission text tuned to one sample may read badly to judges | config/assemblies/drone-photogrammetry.toml:27 | Inferred | note | Phrase as "the largest supplied case" or a bay-sized envelope; run `rules-redteam` before the assembly goes to `submission` |
| 10 | Law check clean: no text in the diff says Corey ruled or requires anything; price spreads, the $10,000 premium threshold and the confidence tiers are labelled conventions | src/hangar/catalog/products.py:25; src/hangar/catalog/bom.py:21; src/hangar/catalog/README.md | Observed | note | — |
| 11 | Debt ratchet: RS3 debt for config/README.md cleared (182 → 85 lines) and its DEBT line removed; no new per-file ignores or DEBT entries. tools/bom.py is a thin CLI over `hangar.catalog`. Names stay in the catalog's vocabulary (Product, Price, Assembly, Line); no utils/helpers modules | tools/repo_lint.py:38-41; config/README.md; tools/bom.py | Observed | note | — |

## Ledger entry (step 4)

Missing: no handoff entry yet for this thread. It must name who, the last passing command (the one above, 179 passed), the current failure (none in check.sh; validator warnings listed), the measured result (assembly totals and sensor counts from `tools/bom.py --all`), the next experiment, and release or keep each claimed path explicitly, plus the out-of-claim record from finding 1.

## Smallest path to PASS

Fix findings 1-3, rerun check.sh, rerun this review.
