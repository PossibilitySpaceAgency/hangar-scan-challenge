# Engineering ground rules

## Backend scan freeze · 2026-12-18, 12:12 PT

Keep the scan backend frozen for this release. Work on UI and reporting polish only. Continue testing and benchmarking. The [collaboration ledger](agents/COLLAB.md#backend-scan-freeze-in-effect-2026-12-18-1212-pt) holds the benchmark revision and supersedes the previous 13:30 PT exception. Leave the envelope, planners, simulation, reconstruction, scoring and scan defaults unchanged.

Reopen backend work only for a reproducible blocker such as a collision, invalid score or failed scan. Record the reproduction, fix commit and verification in the ledger. If scan behavior changes, pin the corrected revision and rerun the benchmark.

## Working agreements

**Status: conventions, not law.** Agents wrote this file (Codex created it, Claude added the collaboration sections). Law is only a row in [design.md § Decisions](docs/design.md#decisions) that quotes the project lead with a date; a line here that restates one cites its row. Any other line may be changed by its owner with a reason in the commit. Never describe a convention as something the project lead ruled unless a Decisions row quotes him.

- Exercise independent engineering judgment. Challenge suboptimal proposals from the project lead, Claude, Codex or anyone else. Explain the failure mode, evidence, tradeoff and better option. Make reversible engineering decisions yourself. Ask the project lead about real requirements, external commitments and spending. Never treat confidence or seniority as evidence.
- Read README.md and the relevant design notes first. Check Git status and agree on one writer per path during concurrent work. Preserve others’ edits. Keep the current state in README, stable constraints in docs/design.md and engineering evidence in docs/engineering.md. Update existing documents instead of adding session logs to Git.
- Keep private material, private notes, participant data and challenge downloads out of images and public artifacts. Challenge meshes and the sample BOM are tracked under `.local/` in this private repo for cloud sessions (D16); the participant file, CAD and raw downloads stay untracked. Never print credentials. No publishing, outreach or paid resources without explicit authorization.
- Keep simulator truth inaccessible to planning and reconstruction (System at test time). Never infer the hidden object's extent, identity or pose from its file in System or in a Design objective. Evaluation may show truth (D25). Treat synthetic tests as engineering checks only. Mark assumptions, units, provenance and uncertainty. Never present a fixture as a commercial sensor.
- Before handoff, run `tools/check.sh` and the `handoff-review` agent on your commit range (RS10 in docs/design.md § Repo standards). Report actual results, limitations and the next falsifiable experiment. Keep generated data under runs/ and local agent notes under .local/.

## Codex and Claude work this repo together

- Codex and Claude both build here, often at the same time, and the project lead decides requirements, spending and external commitments. Both read this file; CLAUDE.md imports it.
- Read `agents/COLLAB.md` before starting. It shows who currently writes which paths, open handoffs, disagreements and queued experiments. Claim a path there before editing it, and release it when done.
- At every handoff, add one entry: who, the last passing command, the current failure, the measured result and the next experiment. Record a disagreement with the evidence on each side and the test that would settle it. If evidence can't settle it, the project lead decides.
- Evidence that should outlive the session goes in docs/engineering.md. The ledger only tracks coordination.
- Anything another agent must read goes in this repo, committed and pushed. Files left in a chat or project folder, an artifact link or a cloud container don't reach Codex or a later session. Put it under `agents/` (see agents/README.md) unless it is a module spec or evidence with a home of its own. The project lead, 2026-12-17: "project files need to be in repo". This covers every file an agent makes, not just notes: screenshots, mockups, generated PDFs, prompts and reports. The project folder (`/mnt/project-files/`) is only a delivery shelf for the project lead and never the sole copy. The project lead, 2026-12-17 17:54 PT: "All files need to go to the repo so they can be shared."

## Shared main workflow

- Work directly on `main` in the existing checkout (D11). Never create or use another branch or linked worktree. If the environment cannot write to main, report the blocker.
- Check status and fetch origin/main before editing, at each checkpoint and before handoff. Fast-forward when clean. If histories diverge, coordinate with the other writer and reconcile on main. Never force-push, reset, stash others’ work or rewrite shared commits.
- Commit each coherent change immediately and at least every five minutes during active editing. Keep changes small enough to test within that interval. Check the diff, run focused checks and commit only your claimed files with explicit paths (`git commit --only -- <paths>` for tracked files). Never stage the whole tree. Push main immediately after each commit and verify it reached origin. Report any blocked push promptly.
- Local autosync checks committed work every minute. It leaves uncommitted files alone. The ledger `agents/COLLAB.md` is tracked, so claims sync through Git like any other commit.
