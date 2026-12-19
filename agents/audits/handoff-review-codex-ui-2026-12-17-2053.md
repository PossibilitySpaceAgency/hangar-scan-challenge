Verdict: FAIL — codex-ui (bd9442b..9347f75)

FAIL · range bd9442b..HEAD (HEAD 9347f75) · thread codex-ui · 1 block, 12 notes

Reviewer: handoff-review (Claude), read-only. Scope: the 7 commits from `git log bd9442b..HEAD -- ui src/hangar/ui tests/test_ui_server.py .claude/launch.json` (0c233fa, e20860a, 34cbda4, 4471a74, 8434c93, a792cd4, 9347f75). I judged only `ui/`, `src/hangar/ui/`, `tests/test_ui*.py` and `.claude/launch.json`. I did not run npm; the caller ran the UI check separately.

## check.sh

`UV_PYTHON=/usr/bin/python3.12 uv run --locked sh tools/check.sh` → exit 0. ruff "All checks passed", pyright 0 errors, repo_lint 0 errors and 3 debts (config/README.md, tools/arch_graph.py, tools/kernel_coverage.py, none of them UI and none new), 152 passed in 38 s. Catalog WARN lines only.

## Scope

Every path the 7 commits change is inside the claim, with one exception: 9347f75 also touches `agents/COLLAB.md`, which is only the thread's handoff entry (shared ledger). No other out-of-scope change. Observed.

## Findings

| # | Finding | Location | Grade | Class | Fix |
|---|---|---|---|---|---|
| 1 | **Law (RS4/D15).** "These fixed anchors replace draggable groups per Corey's browser feedback." This attributes a requirement to Corey, but no design.md Decisions row quotes him on layout. D9 only makes Dockview a convention. The ledger entry (`agents/COLLAB.md:309`) says the same, which is acceptable in coordination notes but not in a tracked module README. | `ui/README.md:35` | Observed | **block** | Change it to "Fixed anchors replace the draggable Dockview groups (convention; Dockview is not law, D9)." Alternatively, have Integration add a Decisions row that quotes Corey's browser comment with a date and cite that row. |
| 2 | **Docs move with code.** The spec still requires Dockview: "Every sidebar, the toolbar and the Sim dock are panels that drag, snap, tab, float and collapse, with the layout saved per user." The UI dropped dockview-core and persisted layouts. design.md is outside the UI claim, and the ledger already asks Integration to update it. | `docs/design.md:47` | Observed | note | Integration rewrites line 47 to describe fixed anchors and cites D9. |
| 3 | **README § State is stale.** It says "the other stages and the Sim dock are in progress", but Scene, Sensors, Envelope, Score and four Sim menus now have panels. This file is outside the claim. | `README.md:11` | Observed | note | The README owner updates the State line from ui/README "Built". |
| 4 | **Truth (RS7), pre-existing.** The toolbar's Layers menu offers "Ghost object" (the Sim object mesh) in every stage, not only Score. Its tooltip cites D3, which design.md:277 marks as withdrawn. This range made things better: `goStage` now clears `ghost` and the Score preset has `ghost:false` (`ui/src/chrome/strip.js:19-24`). The toggle itself comes from a9579d4f, which is outside this range. | `ui/src/chrome/toolbar.js:12` | Observed | note | Show the ghost entry only when `state.stage === 'Score'`, and drop the "(D3)" citation. Run `rules-redteam` against the UI. |
| 5 | **Truth (RS7), new surface.** `init()` now loads `/api/cases`, which is `config/cases.toml` with mesh paths, object ids and placement poses, into the global `D.suite`. Every panel in every stage receives it through ctx. Today only `data.js` init and the Sim panels (object, placement, faults, run) read it, which is permitted. Nothing stops a Placement or Envelope panel from reading it, though. | `ui/src/data.js:15`, `:25-29` | Observed (readers) / Inferred (risk) | note | Keep the suite in a Sim-only module, for example `panels/sim/suite.js`, loaded by the Sim footer, so that it does not live on `D`. Alternatively, add a check.cjs or lint grep that fails on `D.suite` outside `panels/sim/` and `data.js`. |
| 6 | Pose X/Y/yaw is shown only in the Sim ▸ Pose menu and only for non-held-out placements. Score panels read `D.score`, `D.index.cases_summary` and `D.index.objects`. `/api/modules` projects only id, part, stage, status and purpose from READMEs. No route added in this range serves `private.json`, a mesh or a pose. | `ui/src/panels/sim/placement/index.js:13-14`, `src/hangar/ui/server.py:40-52` | Observed | note (OK) | None. |
| 7 | **Layout convention drift.** `panels/sim/run/` and `panels/sim/transport/` are not panels (they have no `panel.json`), yet they sit under `src/panels/<stage>/<panel>/`. That breaks the layout ui/README:35 itself documents. `registry.js` also eagerly globs their `index.js`, which has no default export. | `ui/src/panels/sim/run/index.js`, `ui/src/panels/sim/transport/index.js`, `ui/src/panels/registry.js:1` | Observed | note | Move them to `ui/src/chrome/sim/` (footer sections), or give them manifests with a `footer` slot. |
| 8 | **Cross-panel import.** The Sensors trade results panel imports `products()` from the shortlist panel's `index.js`, which couples two panel modules. | `ui/src/panels/sensors/trade/index.js:1` | Observed | note | Move `products()` to a stage-level module, for example `panels/sensors/catalog.js`. |
| 9 | **Dead weight (RS6).** `Slot` with its empty `init()` is left over from the Dockview component interface. A blank first line remains in `mountToolbar` where `el.classList.add('bar')` was removed. check.cjs still selects `.bar button/select/input`, but `.bar` is no longer added by the toolbar (the Sim footer uses `sim-bar`). | `ui/src/main.js:19-22`, `ui/src/chrome/toolbar.js:16`, `ui/scripts/check.cjs:58` | Observed (code) / Inferred (`.bar` unused; did not grep CSS) | note | Inline the element creation into Controls/Results, delete the blank line, and update the selector to `#sim button, #tools button` etc. |
| 10 | **State mutation bypass.** The Layers toggle mutates `state.layers[k]` in place and then calls `set({}, 'view')`, unlike every other caller, which passes a new object to `set`. | `ui/src/chrome/toolbar.js:24` | Observed | note | `set({ layers: { ...state.layers, [k]: !state.layers[k] } }, 'view')`. |
| 11 | **Fragile gate.** The anchor assertion compares `getBoundingClientRect()` floats with `===`, for example `vp.bottom === sim.top`. This can fail on fractional DPR or zoom without a real regression. | `ui/scripts/check.cjs:68-73` | Inferred | note | Compare with a 1 px tolerance. |
| 12 | **One home per fact.** Scene bounds hard-codes "The suite includes a roughly 1 m part. Minimum size and budget remain open." That restates design.md:122 (test suite row) in UI code, where it will silently drift. It is design-spec text, not object truth. | `ui/src/panels/scene/bounds/index.js:19` | Observed | note | Link to design § Test suite from the panel README instead of embedding the fact. |
| 13 | **Console noise.** `console.warn` on job failure was moved here unchanged from simdock.js, and the gate fails on warnings only in `--demo`, where jobs are off. It is not new code. | `ui/src/panels/sim/run/index.js:54` | Observed | note | Keep it, or show the log tail in the status tooltip instead. |

The other items I checked were fine. Server: `modules()` is small, has a docstring and typed returns, and is tested (`tests/test_ui_server.py:212-221`, including a 404 for sub-paths). `ViewerServer.request_queue_size` is documented in a comment. The `HSC_PORT` override is consistent between `dev.cjs` and `vite.config.js`. dockview-core was removed from `package.json` and Playwright is pinned. Each new panel has a README and a manifest. ui/README is 49 lines (budget 120). Tooltips state provenance (datasheet/assumption grades, "offline truth", "Synthetic fixture"). `loadCase` has a request token against races. The envelope layer disposes geometry when the envelope changes. The "D5 requires a priced, paired comparison" line in site-mods cites a real Law row (design.md:279). The GrayMatter palette note says "No official brand match is implied" (`ui/README.md:37`); that's acceptable.

## Ledger entry (`agents/COLLAB.md:309-311`)

- Who: Codex. Yes.
- Last passing command: `npm run check --prefix ui` and `uv run --locked sh tools/check.sh`. Yes.
- Current failure: given as limits (replay-only faults, preview-only crane sweeps, Apply disabled, no isolated C1 runner). That's acceptable, though it doesn't say "none failing" explicitly.
- Measured result: empty/a on best8_corners in 3 s with 0 candidate m³; saved 787/a with 15 regions. Yes.
- Next experiment: lost-camera replay, missing-mask rendering and region-vs-Judge parity. Yes.
- Paths: "UI edits released". Yes. It repeats the Corey attribution (finding 1). That's fine in the ledger, but a Decisions row should back it before any tracked doc relies on it.

## To pass

Fix finding 1 (one sentence in `ui/README.md:35`). Notes 2 and 3 belong to Integration and the README owner. Notes 4 and 5 should go to a `rules-redteam` pass on the UI.
