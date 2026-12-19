# Stage buttons: headline result and run-through-stage

Corey, 2026-12-18 09:50 PT: "Do we actually want a single run button in UI? Why not a play icon in each stage button, that runs all previous stages? Why not improve the content of the stage buttons to have (critically important!) results?"

Status: the data side is built (Claude UI). The topbar rendering is Codex's (it owns `ui/src/shell/topbar.js` and the bars' CSS today). Paste the prompt at the end into Codex.

## What each stage button shows

One number that answers "did this stage work?", plus a run control. The number never comes from another object's or installation's run (same rule as `caseNotice`/UX-039).

| Stage | Headline | Source | Tone | Hover |
|---|---|---|---|---|
| Setup (`SCENE`) | `8 cams` · installation name | `D.layout.inst.cameras` | none | cameras in the active installation |
| Envelope (`ENV`) | `100 % surface kept` (gate E3); without a truth score, `N m³ candidate` | `D.score.surface_retained`, `checks.E3_surface_retained`; else `D.env.meta.volumes_m3` | good if E3 passes, bad if it fails | what E3 means |
| Scan (`SCAN`) | `30 min · 0 contacts` | `scan.report.summary.scan_time_s.total`, `motion.data.collisions` | bad if any contact | points; "no contact log" when the run has no detector |
| Score (`SCORE`) | `69 % within 3 mm` | `D.judge.score.coverage_3mm` | good ≥ 90 %, warn ≥ 60 %, bad below | 3 mm, 100 mm, RMS |
| Submit (`SUBMIT`) | `11/20 gates pass` | `gateCounts()` in `sec/submit.js` (the SUBMIT.ready gates) | good when all pass, warn with any open, bad with any fail | pass / built / warn-fail / open |

States: `done`, `stale` (inputs changed, or the selected run is another object's), `todo` (nothing yet), `running` (the active run-through produces this stage). A stale headline stays visible but dimmed, with the existing `!` badge; `todo` shows no number.

## Run-through-stage

A small play icon at the right edge of each runnable stage button runs every stage up to and including it for the dock's object, placement and installation, then opens that stage:

| Click play on | Jobs | Lands on |
|---|---|---|
| Envelope | Envelope (case job) | Envelope › Run |
| Scan | Envelope, then the ground + drone scan | Scan › Motion, replay playing |
| Score | Envelope, then the scan (it judges) | Score |
| Submit | Envelope, then the scan | Submit |

Setup has no play icon (inputs only). While anything runs, the icon on the running stage becomes a stop square and every other play icon is disabled with the reason. The viewport overlay (steps, elapsed time, progress line) is unchanged. The single topbar Run button can go once the icons work; until then it equals "play on Scan".

Never auto-start a run (Corey's laptop runs these locally).

## API (built, `ui/src/shell/stages.js` and `ui/src/panels/sim/run/index.js`)

- `stageButton(id)` returns `{ id, state, head: { v, u, l, tone, hint } | null, run: { ok, what, on } | { why } }`.
- `stageState(id)` is the done/stale/todo/running logic, moved out of topbar.js (topbar.js still has its own copy; replace it with this import).
- `runner.run(sup)` starts a run-through, `runner.stop()` interrupts, `runner.busy()`, `runner.target` (the stage being run to), `runner.can(sup)` (same as `stageButton(id).run`). `RUN_STEPS` maps a stage to its jobs.
- Redraw on topics `data`, `scan`, `stage`, `view`, `run` (emitted when a run starts and ends) and `cmap`.
- Test hook: `window.__shell.stageButton(id)`.

## Codex prompt (paste as an addendum to your current topbar task)

> Stage buttons get their result and a play icon (Corey 12/18: "a play icon in each stage button, that runs all previous stages … improve the content of the stage buttons to have (critically important!) results"). Spec: agents/research/ui-fresh/stage-buttons.md. The data and run logic are already on main; you only render.
>
> 1. In ui/src/shell/topbar.js, import `{ stageButton }` from './stages.js' and drop the local `U2/LOCAL/mismatch/stateOf` copy. For each superstage button render: the stage name, then the headline `head.v` + `head.u` (tabular numerals, `--mono` not needed) and `head.l` in `--small` `--dim` beneath or after it, coloured by `head.tone` (good/warn/bad tokens). `state === 'stale'` keeps the number dimmed with the existing `!` badge; `todo` shows no number; `running` shows a small pulsing dot instead of the number. Put `head.hint` in the existing data-hint after the stage purpose.
> 2. Add a play icon button at the button's right edge for stages where `stageButton(id).run.ok` or `run.why` is not the Setup reason (Setup: no icon). Click: `runner.run(id)` from '../panels/sim/run/index.js' (stop propagation so the chevron click still navigates). While `runner.busy()`, the icon on `runner.target` is a stop square calling `runner.stop()`; other icons are disabled with `run.why` as the hint. Hint when enabled: `Run ${run.what} for ${run.on}`.
> 3. Redraw on `['data', 'scan', 'stage', 'view', 'run', 'cmap']`.
> 4. Keep the chevron geometry (44 px, full bleed), theme tokens only (scripts/design.cjs), and eslint complexity ≤ 12. Keep the single Run button until Corey says to remove it.
> 5. Check: `npm run check` and `node scripts/check.cjs --real`, a screenshot of the topbar in both themes, and `window.__shell.stageButton('SCORE')` returning a headline on real data. Do not click play in a check (it starts real jobs).
