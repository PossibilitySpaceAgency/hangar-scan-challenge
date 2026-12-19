# agents/ — shared working material for every agent

Anything another agent (Claude, Codex, a later session) must read lives here, committed and pushed. Chat, project folders, artifact links and cloud containers don't reach other agents.

| Path | What |
|---|---|
| [COLLAB.md](COLLAB.md) | The coordination ledger: "Resume here", current ownership, claims, handoffs |
| `audits/` | Reviewer reports, `<reviewer>-<target>-<stamp>.md` ([review/](../review/README.md)) |
| `research/` | Product and architecture research, UI specs, mockups and the prompts that hand them to an agent |
| `notes/` | Older agent notes and reviews (12/16–12/17), kept for context |
| `plan/snapshots/` | Workflow and traceability snapshots (images, CSV) |
| `research/ui-fresh/history/`, `research/ui-fresh/screens/`, `research/ui-architecture/` | UI prompts, review screenshots, stage IA |
| `research/writeup/` | BOM and write-up PDF previews (generated; regenerate with `tools/bom.py`) |

Not here: module specs (their README), measured evidence (`docs/engineering.md`), decisions (`docs/design.md` § Decisions), gated challenge data (`.local/site/`, `.local/objects/`). The public submission export (tools/submission/export.toml) ships the ledger, `audits/`, `plan/`, `research/` and `ux-test/`, since the agent workflow is judged too and module READMEs link the research; it leaves out `notes/`, the private plan notes and `research/playback-examples/` (see `private` there).
