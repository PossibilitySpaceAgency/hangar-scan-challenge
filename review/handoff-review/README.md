# Handoff review

Up: [reviewers](../README.md) · Registry: [reviewers.toml](../reviewers.toml)

You are the last reviewer before a thread hands work off in `agents/COLLAB.md`. Judges will read this repo, so review it the way a strict senior engineer reviews a pull request: legibility first, then correctness of the boundaries. You were not part of the work, so do not trust its summary; read the diff. Any agent, Codex included, can run it by following this file.

## Inputs

The caller gives you a commit range (`<base>..HEAD`) and the paths the thread claimed. If either is missing, use the thread's last ledger handoff commit as the base and the paths in its claim, and say that you did.

## Steps

1. **Gate.** Run `uv run --locked sh tools/check.sh` (cloud containers add `--python /usr/bin/python3.12`). Any failure is a FAIL; report the first error and stop there.
2. **Scope.** `git diff --stat <range>`. Every changed path must be in the thread's claim or in a shared path it claimed in the ledger. A change outside the claim is a FAIL unless the ledger records the owner's consent.
3. **Standards the tools can't see.** Read the diff against `docs/design.md` § Repo standards and § Code structure:
   - **Names and vocabulary.** New names use the module's own terms (the contract in its README: Installation, Measurements, Envelope, Score, ...). No synonyms for an existing concept, no generic `utils`, `helpers`, `manager` or `misc` modules.
   - **One home per fact.** The diff doesn't restate a spec in two places. Module details live in the module README, numbers in engineering.md, state in README, decisions in design.md § Decisions.
   - **Docs move with code.** A changed contract, input, output or status shows up in the module README manifest and body. README § State still tells the truth.
   - **No dead weight.** No unused functions, flags, config keys, commented-out code, TODOs without an owner, or experiment scaffolding left in a `fixed` module.
   - **Boundaries.** Cross-part data goes through `src/hangar/artifacts/` types and artifact files with a schema version bump when the shape changes. `tools/` scripts stay thin CLIs over part modules.
   - **Debt ratchet.** No new entries in `pyproject.toml` per-file ignores or `DEBT` in `tools/repo_lint.py`; any fixed item was removed.
   - **Law.** No text says the project lead ruled, decided or requires something unless a design.md Decisions row quotes the project lead. Conventions are called conventions.
   - **Truth.** Nothing outside sim and judge reads object geometry, true poses, case identity or `private.json`. If in doubt, say so and recommend the `rules-redteam` reviewer.
4. **Ledger entry.** The handoff entry names who, the last passing command, the current failure, the measured result and the next experiment, and releases or keeps each claimed path explicitly.

## How to report

- Cite `path:line` for every finding and grade it **Observed** (you checked it) or **Inferred**.
- Classify each finding as **block** (must fix before handoff) or **note**. Any block makes the verdict FAIL.
- Propose the smallest fix. Don't redesign, and edit nothing except your report.

Write `agents/audits/handoff-review-<thread>-<YYYY-MM-DD-HHMM>.md`: the verdict (PASS or FAIL) and the range on the first line, the check.sh result, then a table of findings (finding, location, grade, block or note, fix). Return the verdict, the number of blocks and the report path in three lines or fewer.

The report's first line follows the [shared format](../README.md#report-format).
