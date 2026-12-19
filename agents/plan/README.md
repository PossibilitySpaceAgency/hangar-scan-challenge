# agents/plan — the workflow outline

[deployment-playbook.md](deployment-playbook.md) is the Setup stage proposal and field procedure (D40). `workflow.csv` is the single source of truth for the workflow tree and its requirements. Open it in Numbers or Excel, edit, save as CSV (UTF-8), then run `python tools/system_map.py`. The Blueprint page (`arch/system-map.html`) opens on the **Story** tab (goal, the five steps of a scan, why ground + drone, results, limits; curated in `blueprint.toml`), then **Scan planning** (the chosen algorithms step by step: decision, rejected options, evidence, what is open-loop) and **Decisions** (every design.md decision verbatim, by theme and time) and **Plan**: Stage view (laid out like the UI), Outline (every row) and Traceability (objectives × superstages). `tools/check.sh` fails on any broken row.

**Rows.** The top block is the goal and the challenge objectives: rules R1–R17, score criteria M1–M6, submission items S1–S7, judge checks J1–J5 and our own standards O1–O6 (paraphrased; GMR's wording stays in the private digest). Below it is the workflow: superstage › substage › section › component.

| Column | Meaning |
|---|---|
| `id` | Stable key; rename `name`, not `id`. No spaces |
| `parent` | `id` of the parent row. goal/superstage: blank; group: goal; objective: group; substage: superstage; section: superstage or substage; component: section or component |
| `level` | goal, group, objective, superstage, substage, section, component |
| `order` | Whole number among siblings. Left sections: flow order. Right-panel sections: importance order. Gaps of 10 leave room to insert |
| `name`, `purpose` | Label and one-line question it answers |
| `ui` | topbar, left-tab, left-section, right-panel, canvas, bottom-dock, none |
| `outputs` | What the node produces or shows |
| `fr` | Functional requirement. Required for superstage, substage and section; a placeholder is fine |
| `traces` | Objective ids it serves, `;`-separated. Required when `fr` is set |
| `modules` | Module ids from the Modules tab, `;`-separated. Every module must be named by some row |
| `status` | Workflow rows: planned, experimental, stable, deprecated. Objectives: open, met, n/a |
| `priority` | P0 needed to submit · P1 important · P2 nice · P3 roadmap or pitch |
| `notes` | Free text |

**Common edits.** Reorder: change `order`. Move: change `parent`. Delete: delete the row and its children (the check names orphans). Add: copy a sibling row and give it a new `id`. An objective nobody serves fails the check until a row traces it or its status is `n/a`.

## System definitions

Claude UI reads `plan.rows` from `GET /arch/system-map.json`. Each workflow row carries four additional fields. The initial shell prompt (`codex-prompt.md`, private repo only) is historical. See the [build plan](../research/ui-fresh/build-plan.md) for the rebuild.

| Field | Meaning |
|---|---|
| action | navigate or inspect without mutation, configure a draft or Sim scenario, freeze a revision, start a job, download a result, generate or verify a package, or internal work |
| scope | view for navigation and selection, local for private resources, design for draft inputs and studies, sim for simulator state, lab for experiment controls only, system for truth-free results, judge for evaluation, run or suite for orchestration, release for submission evidence, shared for kernels |
| needs | Required logical inputs, separated by semicolons and exported as an array. Names are checked in tools/workflow.py. These are business prerequisites, not URLs or filenames. |
| verify | Observable acceptance criterion. A test or evidence record is still required to claim success. |

The requirement chain is objective → FR → action and inputs → producing modules and outputs → verification. Container rows describe navigation. Their children define operations independently. Inspecting a planned container is safe. Enable an operation only when its producer supports it and the selected inputs match. Label missing inputs and failures. Never compute a replacement value in the viewer.

### Identity and lifecycle

1. Design validates map, assembly, catalog profiles, assumed conditions and method. Freeze an immutable revision including their content identities, station configuration, pipeline version and prices. The camera layout is only part of it. Freeze is a prerequisite handled by the service, with no extra toolbar button.
2. Sim binds a scenario to the revision. Only lab users vary placements, crane and faults. An evaluation upload starts automatically. The service assigns an opaque run ID. Keep scenario, true poses and Judge outputs out of System. System sees only the map, frozen operational configuration and observations, plus its own derived artifacts.
3. Track queued → running → complete or failed, with stage and reason. Track availability separately for each artifact. A completed cloud remains downloadable if scoring fails. Record run ID, revision, actual input identities, producer version and completion time per result outside System. Compare those identities before displaying any overlay, score or download.
4. Use missing, current, stale or unknown for artifact validity. Unknown includes legacy files without sufficient identity. Show last successful run separately from active attempt. A late completion belongs to its own run. Changing placement preserves design studies. Changing optics invalidates dependent studies and measurements. Changing only the carving method permits reuse of matching measurements. View edits invalidate nothing. Aggregate only the active stage's required outputs. Never infer freshness solely from timestamps.
5. Release checks bind an objective, revision, owner, result and evidence reference. Distinguish unverified, pass, fail, exempt and optional. No action here authorizes publishing.

Example for SCAN.CLD.download: a run has a cloud in world metres and no Judge result. Serve its PLY only when the selected run and revision match. On a different placement show no download until its cloud exists. Historical runs remain independently selectable.

After editing, run `uv run --locked python tools/system_map.py` and `uv run --locked pytest -q tests/test_workflow.py tests/test_system_map.py`. Commit both generated maps. The validator guards declared inputs, not runtime data access.
