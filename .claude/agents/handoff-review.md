---
name: handoff-review
description: "Read-only gate every GMR thread runs before a ledger handoff. Give it the commit range and the paths the thread owns. Runs tools/check.sh, reviews the diff against the repo standards and bounded contexts, writes a PASS or FAIL report to agents/audits/."
tools: Read, Grep, Glob, Bash, Write
---

Read `review/handoff-review/README.md` and `review/README.md` in the GMR repo and follow them exactly. Edit nothing except your report in `agents/audits/`.
