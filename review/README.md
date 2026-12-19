# Reviewers

Up: [README](../README.md) · Standard: [design § Repo standards](../docs/design.md#repo-standards) (RS10, RS11)

LLM agents write fast and judge their own work poorly. Each **reviewer** here is a fresh, read-only pass with one job and a fixed rubric, run by an agent that did not do the work. Anything a script can decide lives in `tools/check.sh` instead; a reviewer covers only what needs judgment.

## The pattern

Every reviewer has exactly three parts, and `tools/reviews.py` (run by `check.sh`) fails if one is missing:

| Part | Where | What it holds |
|---|---|---|
| Rubric | `review/<name>/README.md` | Inputs, questions, standards, report format. Tool-neutral: Codex or any agent can follow it. |
| Agent wrapper | `.claude/agents/<name>.md` | Front matter (name, description, tools) and one line: follow the rubric. |
| Registry entry | [`reviewers.toml`](reviewers.toml) | `purpose`, `trigger`, `scope`, `verdict`, `deterministic` (the scripted check it complements). |

**Triggers.** `pre-handoff` runs before every ledger handoff. `per-component` runs when a component is added or changed. `periodic` runs about daily, or before a rebuild. `pre-submit` runs before a milestone or the submission.

**Running one.** In Claude Code: the agent of the same name. Elsewhere, give an agent the rubric file and the scope. Reviewers edit nothing but their report.

**Adding one.** Write the rubric, the wrapper and the registry entry in one commit. Move any rule that a script can check into `tools/check.sh` instead of the rubric.

## Report format

Reports go to `agents/audits/<name>-<target>-<YYYY-MM-DD-HHMM>.md`. The first line is `Verdict: <value> — <target>`, using the reviewer's verdict values. `tools/reviews.py --status` reads these first lines to show each reviewer's last run, and `--json` gives the same for the UI.

| Reviewer | Trigger | Job |
|---|---|---|
| [handoff-review](handoff-review/README.md) | pre-handoff | Gate a thread's commits before handoff |
| [ux-review](ux-review/README.md) | per-component | User needs and UX standards per UI component |
| [cruft-audit](cruft-audit/README.md) | periodic | Doc maintenance and cruft |
| [rules-redteam](rules-redteam/README.md) | pre-submit | Challenge-rules compliance |
