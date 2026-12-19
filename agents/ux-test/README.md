# ux-test/ — Codex as a continuous UI user tester

Codex uses GMR-HSC-UI the way a first-time user would, in batches, and files findings here. Claude triages each finding, scores whether it was valid and useful, and routes accepted ones to the UI writer. The repo is the only channel: no chat, no project folder.

| Path | Writer | What |
|---|---|---|
| [codex-prompt.md](codex-prompt.md) | Claude | The standing prompt Corey pastes into a Codex session once |
| [brief.md](brief.md) | Claude | Current focus, user tasks, known issues not to re-report, `status: active/paused` |
| `findings/batch-NNN.md` (+ `findings/batch-NNN/`) | Codex tester | One file per batch: findings, repro steps, screenshots |
| [triage.md](triage.md) | Claude | Verdict per finding, fix commit, and per-batch validity scores |

**Loop.** Codex: `sh ui/scripts/ux-sync.sh` → read brief + triage → test → commit `findings/batch-NNN*` → wait for new UI commits → repeat. Claude: pull → triage new findings (replay each BLOCKER/MAJOR repro) → fix or queue → update brief + triage → commit.

**Tools.**
- `ui/scripts/ux-sync.sh`: fast-forwards the shared checkout to origin/main, runs `npm ci` / `uv sync` only when lockfiles moved, and keeps the tester's own dev server on http://localhost:5174 (API 8771), restarting it only when server code changed; if another process (Corey's launchd preview) already serves 5174 it reuses that and never restarts it. Regenerates BOMs when the catalogue moved. It never touches Corey's preview on 5173/8770; it prints a note when that one needs a restart. `--stop` stops the tester server.
- `ui/scripts/ux-loop.sh`: the hands-off driver. Runs one `codex exec` batch, then polls origin every 3 min and starts the next batch when UI code, the lab server, brief or triage changed (or after 30 min). `status: paused` in brief.md stops it.
- `ui/scripts/ux-drive.cjs STEPS.json --out DIR`: replays a JSON list of user steps in Chromium, screenshots, and logs console errors, page errors and failed `/api` calls. A finding's steps file is its repro: exit 1 means a step failed.

**Severity** (full rubric in the prompt): BLOCKER stops a brief task or shows wrong/misleading data; MAJOR lets the task finish but a first-time user would likely misread or give up; MINOR is friction; NICE is polish; QUESTION is "I couldn't tell what this means".

**Scoring feedback.** Triage records per batch: precision (accepted ÷ filed), severity agreement (Claude's severity = Codex's), blocker yield (accepted BLOCKER+MAJOR), and duplicates. Codex reads its scores before each batch and calibrates; two batches under 50 % precision narrows it to the brief's focus tasks only.
