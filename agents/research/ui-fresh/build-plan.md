# Build plan: rebuild the GMR-HSC-UI shell from scratch

Owner: Claude UI (Corey, 12/17 14:34 PT: "Claude for UI, Codex for backend"). Claude writes `ui/`, `tests/test_ui*.py` and `.claude/launch.json`; Codex owns the server side of `src/hangar/lab/` and every backend producer. New or changed endpoints are requests to Codex in `agents/COLLAB.md` ("UI → backend requests"), never edits by the UI owner. Rebuild the browser UI as a fresh shell. Don't migrate the current `ui/src/chrome`, `controls`, `panels` or `inspector` code; delete them once the new shell covers their views. Read first:

1. `agents/research/ui-fresh/README.md`, the design spec;
2. `agents/research/ui-fresh/mockup.html`, the target look and behaviour (open it in a browser; `template.html` is the same code without the embedded data);
3. `agents/plan/README.md`, `agents/plan/codex-prompt.md`, the data contract for the tree;
4. `agents/research/ui-architecture/README.md` §4 (tokens) and §6 (data endpoints);
5. `agents/research/ui-selection-panels/selection-panels-fr.md`, inspector and product card internals;
6. `docs/design.md` Decisions D23, D24, D25 and `review/ux-review/README.md` UX1–UX16.

## Stack

Vanilla ES modules, one CSS file of tokens plus one per region, three.js 0.170 (already pinned), Vite as dev server. No Tweakpane, Dockview, CSS framework or tooltip library: the tooltip is one positioned element (see the mock). Fonts stay on `@fontsource`.

## Keep

- `ui/src/api.js` as is (cache, `getJSON`, `getArray`, `postJSON`, loaders).
- Every server endpoint in `src/hangar/lab/server.py` and its README. The one new endpoint is `GET /api/plan` (`plan.rows` from `arch/system-map.json`), requested from Codex. Until it lands, the UI fetches `arch/system-map.json` if the server already serves it. The UI holds no copy of the tree.
- `ui/src/viewport/layers/*.js`, `cells.js`, `colors.js` and the camera, presets, focus flight and ViewHelper code in `viewport/scene.js`. Wrap them in a `viewport/` module with one entry, `viewport.show({stage, layers, selection})`. Move the state they read into that call's arguments; layers don't import app state.
- `ui/src/format.js` and `fields.js` for display names and units (UX11). Add `fmtUSD` and use it everywhere: `$40.2k ($38.9–41.6k)`.

## Build

Follow the spec section by section; the mock is the reference when they differ on looks, and the spec wins on rules.

1. **Shell from the plan rows** (spec §3): chevron strip, global controls, left tabs and sections, right outputs, toolbar and dock are all generated from `/api/plan`. Each node renders `data-plan-id`. Planned rows render as placeholders (spec §3). A rename, reorder or delete in the CSV must show up after `python tools/system_map.py` with no UI change.
2. **Section registry.** `ui/src/sections/<ID>.js` exports `{controls(el, ctx)}` for a left row or `{render(el, ctx)}` for a right row, keyed by sheet id. A row without a module renders the placeholder: `Pending: <outputs> · from <modules>`. Start with the ids that have data today: SCENE.map, SCENE.vol, ENV.SEN.*, ENV.PLC.*, ENV.COV.*, ENV.RUN.*, SCAN.CLD.*, SCORE.case/cov/rms/cost/env, SHELL.bom, SHELL.run, SHELL.dock.*.
3. **Right ranking** (spec §5): gate first, then score weight, then priority, then `order`. Chips as in the mock. Put the rank function in one module so it can switch to `order` first if Corey asks.
4. **Topbar** (spec §4): one-line icon chevrons, two data chevrons (BOM, Sensors), Run, three icon buttons. Stage states come from job and file timestamps; a stage is stale when an input it read is newer than its output (needs a `stale` field per stage from the backend: request it).
5. **Inspector** (spec §5, selection-panel FR): camera selection from canvas or list; product card for catalog items.
6. **Canvas** (spec §7): per-stage layer sets, the discrete views ramp, a legend that always labels the ghost as truth, picking.

## Gate

- `npm run check --prefix ui` (lint, build, `scripts/check.cjs`). Extend `check.cjs` to: (a) assert every `topbar`, `left-tab`, `left-section`, `right-panel` and `bottom-dock` row id appears in the DOM as `data-plan-id` for its stage; (b) screenshot each superstage and sub-stage in light and dark into `runs/ui-shots/` (git-ignored); (c) fail on any console error.
- Run the `ux-review` reviewer on the new shell and fix blocks before handoff.
- Corey views it live in the Claude desktop browser (`npm run live --prefix ui`); post screenshots per stage at each checkpoint.
- `tools/check.sh`; handoff entry in `agents/COLLAB.md` with the last passing command, the screenshots folder and what is still placeholder.

Work checkpoint-first: commit and push to `main` after each numbered step that passes `npm run check`, and keep the Claude UI row in "Resume here" current.
