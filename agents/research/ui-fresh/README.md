# GMR-HSC-UI fresh main page: design spec

Status: **proposal** by the Claude fresh-UI thread, 2026-12-17 ~14:30 PT, at Corey's request ("Do you want to just try to do a fresh mainpage mock given your current understanding of what the UI mapping project will result in?"). Not law. Law rows that bind it: D23 (fixed floating panels), D24 (data earns prominence, value/unit subcolumns, icons not labels), D25 (truth visible for evaluation, labelled). Where this page and the selection-panel spec (`../ui-selection-panels/selection-panels-fr.md`) overlap on inspector internals, that spec wins.

- **Mock:** `mockup.html` (open it directly; three.js loads from jsDelivr). Regenerate after a sheet edit: `python agents/research/ui-fresh/build.py`.
- **Source of the tree:** `agents/plan/workflow.csv` (owner: workflow-outline thread). The mock has no hard-coded stage names; `template.html` holds only mock values keyed by sheet id.
- **UX review:** `agents/audits/ux-review-ui-fresh-mockup-2026-12-17-2224.md` (FAIL, 12 findings, all applied in the current mock).
- **Build plan:** `build-plan.md` (Claude UI owns the rebuild; endpoint needs go to Codex).

## 1. Why a fresh shell

Two retrofits of the existing `ui/` (Dockview + Tweakpane → vanilla) left a shell whose structure doesn't follow the stage tree. The data client and the viewport layers are sound. Plan: new shell, new panels and new CSS, generated from the sheet; keep `api.js`, the server endpoints and the three.js layer modules behind a thin adapter.

## 2. Regions (D23)

```
┌ TOPBAR: brand · chevron stage strip ··········· mock · BOM $ · run status [Run] · rules · plan · theme ┐
├ LEFT (300 px, floats top-left)   CANVAS (three.js, full bleed)           RIGHT (360 px, floats top-right) ┤
│ sub-stage tabs                    toolbar (views | layers) top-centre     sub-stage name                  │
│ sections in flow order            legend bottom-left · gizmo bottom-right outputs ranked by importance    │
│ components inside sections                                                (inspector replaces the top)    │
├ DOCK (floats bottom): Sim · object + pose · faults · transport (step, play, step, scrub, time, speed) ──┤
```

Panels float on the canvas, anchored to its top corners, grow to fit content and scroll past `100% − 24px`. **Each sidebar collapses fully into its title or tab row** (Corey, 14:41 PT): a chevron at the row's right end, or `[` and `]`; the state persists. Clicking a tab expands the left panel; selecting something in the canvas expands the right one. No docking, no dragging. Below 820 px the two panels split the width and the toolbar drops to the bottom.

## 3. Generated from the sheet

| Region | Rows (`ui` value) | Order |
|---|---|---|
| Stage strip | `level = superstage`, `ui = topbar` | `order` |
| Global controls | children of `SHELL` with `ui = topbar` (BOM, run, rules, plan page) | `order` |
| Left tabs | children of the active superstage with `ui = left-tab` | `order` |
| Left sections | `ui = left-section` under the active sub-stage (or the superstage when it has no tabs); their `left-section` children are components, recursively | `order` = flow |
| Right outputs | `ui = right-panel` under the active sub-stage or the superstage | importance, §5 |
| Toolbar | children of `SHELL` with `ui = canvas`, plus `canvas` rows of the active superstage | `order` |
| Dock | `SHELL.dock` and its `bottom-dock` children | `order` |

Every rendered node carries `data-plan-id="<id>"`. The `info` icon on each node shows `name · status priority`, the FR, `→ outputs` and modules. **Planned rows render**, dimmed (62 %), italic title, a dashed `planned · P#` tag and a placeholder naming the output and the module that will produce it. Planned sections start collapsed; a planned tab is italic and still clickable.

## 4. Topbar and bottom bar

Corey, 14:34 PT: v1 "smuggles in too much junk (like two-line stage buttons?) … Simple primary labels, icons, and limited high-value data (e.g. the BOM chevron says **BOM** $343k)". 14:39 PT: "chevrons should be no-pad to topbar boundaries, no vertical whitespace. Remove icons from topbar text buttons. Restyle bottombar the same, make it square to screen edges, use full-bleed buttons/chevrons … Remove SIM name and group sections by utility."

**Shared language.** Both bars are 44 px, square to the window edges, with no padding: every cell is full height and full bleed. Text cells are chevrons (14 px arrow, overlapping 11 px) with text only, no icons. Icon-only cells are 44 px squares divided by 1 px rules. One primary action per bar is a solid `--acc` block.

**Topbar**, left to right:
1. `HSC` wordmark cell (tooltip: full name, mock note).
2. Stage chevrons, one word each. State is the fill: done = `--good` tint, stale = `--warn` tint plus a `!` badge (never hue alone), todo = neutral with faint text, active = solid `--acc`. Why a stage is stale, and its FR, live in the tooltip.
3. Data chevrons, label + one value: `BOM $40.2k` (opens the drawer; range and confidence in the tooltip) and `Sensors 8/20` (R4, the hardest limit we count against; good under 18, warn 18–20, bad over; opens Placement).
4. `Run` block with a `!` badge when results are stale; while running it shows elapsed time.
5. Icon squares: Rules, Blueprint, Theme (auto → light → dark; the icon shows the current mode).

Dropped from v1: per-stage subtitles, the separate run-status text, the BOM range, the `mock data` pill, the long wordmark, icons inside text buttons. Kept: five stages (the sheet defines them; Corey kept Submit at 14:26 PT). Candidate third data chevron once Score runs exist: worst-case coverage at 3 mm (M1).

**Bottom bar** (the Sim dock, `SHELL.dock`), grouped by use:
1. **What is simulated:** `Object ▾ › Pose ▾ › Faults ▾` chevrons, tinted `--violet` because they are truth (D25), tooltip says so. No "Sim" label. Faults is planned and dimmed.
2. **When:** previous event, play/pause, next event (44 px squares; keys `,` space `.`), then the **timeline**: progress in `--acc`, stage boundaries as ink ticks (Envelope, Scan plan, Scan, Merge), captures as blue ticks, collisions as tall red ticks (R17). Every marker is a button with a tooltip that jumps the playhead; "next event" steps through them. Then `0:42 / 4:12`.
3. **How it plays:** speed (`1× 4× 16× max`) and `Live | Background` (S5: the hosted sim offers both).

## 5. Right panel: ranked by what the output counts for

Sort key, highest first: (1) traces a **gate**: a P0 rule, submission item or judge check (R*, S*, J*), because failing it disqualifies; (2) the highest score weight it traces (M1 30 %, M2 25 %, M3 20 %, M5 15 %, M4 10 %, M6 cost); (3) priority; (4) sheet `order`. Each output's summary shows its chips: score criteria in accent outline (`M1 30%`), gates as one neutral chip with a lock (`2 gates`, tooltip lists them; red only when a gate actually fails), `truth` in violet. The first three non-planned outputs start open.

**Open question for Corey:** the sheet's `order` on right-panel rows is meant as his manual importance override. The mock ranks by the rule above and uses `order` only as a tiebreak. Alternative: `order` first, with `tools/workflow.py` warning when it disagrees with the computed rank. (Example today: Score › Time to full scan, M3 20 %, is ordered after Output quality, M4 10 %.)

Output body pattern (D24): a **hero figure** (26 px, value + unit + faint denominator phrase) only when one number answers the output's question; then value-anchored rows (label dim, value right-aligned semibold, unit faint in its own subcolumn, one icon column: link-out for a sourced value, info for an explanation); bars only for shares that aren't the hero; mini tables for comparisons (display names in headers, ids in tooltips, deltas with units: `+16 pts`, `+$1.7k`). No number appears twice in one view. Pending outputs say what produces them: `Pending: <outputs> · from <modules>`.

**Inspector.** Selecting a camera (canvas or the Mounts list) puts an inspector above the outputs: back link, product name, mono id and mount, state pills, 3–4 key rows with denominators, sources as link-out icons. Full card groups follow the selection-panel spec.

## 6. Left panel

Tabs row (sticky), then sections as `<details>` with a rotating chevron, the name, an info icon, the planned tag if any, and a right-aligned summary value only when the body doesn't already show it. Components inside use native controls: `<select>`, segmented buttons (`aria-pressed`), range, checkbox, selectable lists. Selecting a list item that names a scene object (a mount) selects it in the canvas and the inspector.

## 7. Canvas

three.js r170, `OrbitControls`, z up, metres; `ViewHelper` in its own 128 px renderer at the bottom-right, inside the right panel's edge; render on demand (dirty flag). Toolbar: view presets (Iso, Top, Front, Side) then layer toggles with distinct icons (structure, search volume, FOVs, coverage, ghost). Planned canvas rows (product models) appear only in their superstage. Legend bottom-left, always names the ghost as `ghost object · truth` when it is drawn (D25). Per stage: Scene = structure + volume; Envelope › Sensors/Placement = cameras + FOVs (+ coverage); Coverage = floor cells by views; Run = envelope voxels (candidate `--acc`, unresolved `--warn`); Scan › Platforms/Motion = platforms and paths; Cloud, Score, Submit = merged cloud. Click a camera to select it; others fade to 8 %.

**Views ramp** (discrete, lightness steps, readable without hue): 0 = bad-tinted grey, 1 = `--warn`, 2 / 3 / 4+ = three separated `--good` steps. Legend uses the same function.

## 8. Tokens and rules

Tokens are `../ui-architecture/README.md` §4 plus `--onacc` and `--grid`. Dark is default; light via `prefers-color-scheme` or the theme button (`:root[data-theme]`). Inter for UI, Source Serif 4 for narrative (product "why"), mono only for ids and paths. Colour carries meaning only. Tooltips are one custom element, positioned under the target, shown on hover and focus. No prose paragraphs in panels. `prefers-reduced-motion` turns transitions off.

## 9. What the mock fakes

All numbers are placeholders except the multiview8c03 layout facts from README.md (4 roof TRT245S at (±30, ±22), 4 low Q1809-LE corners, about $40k, 37 % / 94 % / 86.5 %). Hangar geometry is a 90 × 70 × 24 m box with arched ribs (real map: 80 × 72 m, eaves 24 m, ridge 31 m; served at `/api/map.stl`). The ghost is a simple aircraft; the envelope and cloud are synthetic.

Screenshots of the built UI: [screens/](screens/README.md). Superseded Codex-era prompts: [history/](history/README.md).
