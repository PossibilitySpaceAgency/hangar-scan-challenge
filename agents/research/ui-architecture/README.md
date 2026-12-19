# GMR-HSC-UI architecture: one model for the shell, stages, journeys and look

Status: **proposal** by the Claude camera-eval thread, 2026-12-17 ~13:50 PT, at Corey's request ("Do we have a good model for major UI components/workflows?"). This is not law. Where it conflicts with D23 (fixed panels) or design.md § GMR-HSC-UI, those win until Corey rules. The inspector internals (card groups, provenance, price tiers) are owned by the selection-panel spec in the project files, `ui/selection-panels/selection-panels-fr.md` §2a/§2b. This page only places the inspector in the shell.

## 1. Shell regions

```
┌ TOPBAR ─────────────────────────────────────────────────────────────────────────────┐
│ GMR-HSC-UI  [ Scene ]  [ Envelope ▾ ]  [ Scan ▾ ]  [ Score ]     BOM $40.2k ▾   Run ● Status   Rules │
├ LEFT: sub-stage tabs + tools ┬ CANVAS (three.js) ───────────────┬ RIGHT: inspector ─────┤
│ Sensors · Placement ·        │ hangar, cameras, FOVs, layers    │ current selection,    │
│ Coverage · Run               │ View · Layers · Compare (float)  │ or the stage summary  │
│ (controls for the active     │                                  │ (selection-panel spec)│
│  sub-stage, top-down)        │                                  │                       │
├ BOTTOM: Sim dock + timeline ──┴──────────────────────────────────┴───────────────────────┤
│ Object · Pose · Faults · Crane ·  ◀ ▶ ▮▮  scrub ──●──────  speed   (object exists only here) │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

| Region | Holds | Never holds |
|---|---|---|
| Topbar | Super-stages (Envelope and Scan as dropdown tabs that open their sub-stages), BOM total with drawer, job run button and status, Rules modal | Stage controls |
| Left | The active super-stage's sub-stages as a tab row, then that sub-stage's controls, top-down in the order you reason through them. Collapsible groups | Results, numbers about a selection |
| Canvas | 3D scene; floating View/Layers/Compare toolbar; legend for the active colouring | Text panels |
| Right inspector | The selected object (camera, product, cell, region, sample), else the stage summary with denominators. Five groups: Specifications · Performance (here) · Cost and sourcing · Integration · Provenance | Controls that change the design |
| Bottom | Sim dock (truth side: object, pose, faults, crane) and the playback timeline | Anything Design or System reads |

A super-stage dims when its inputs changed upstream. Score stays disabled until a Sim run exists.

## 2. Stage tree (placeholders in italics: present, disabled, tooltip names the roadmap item)

| Super-stage | Sub-stages | Data today |
|---|---|---|
| Scene | — (site map, search volume, assumptions) | `/api/site` |
| **Envelope** (find the object) | **Sensors** (cameras, lenses) · **Placement** (layout, mounts, site mods) · **Coverage** (painted surfaces, multi-view overlap, hangar occlusion) · **Run** (carve result, candidate regions) | catalog, `runs/design/<layout>/{coverage,multiview,painted,occlusion}`, `runs/cases/` |
| *Scan* (capture the surface; brainstorm only, nothing built until Envelope ships) | **Sensors** (TLS, lidar, structured light) · *Platforms* (fixed, crane, ground, drone; `sim.platforms`) · *Motion* (stations, trajectories, collisions, battery; `system.planning`) · **Cloud** (fused PLY, gaps, provenance) | catalog, F1 scan runs |
| Score | Metrics across cases, worst first | `score.json`, `exposure.json` |

The Sensors left panel in both super-stages: Modality · Shortlist · Lens and mode · Optics fit (GSD at range, FOV) · Trade table · *Comparator* (optional framed module: sensors and platforms side by side on the same coverage metrics) · Price confidence · *Calibration check* (`system.calibration`) · *Sim profile* (derates).

## 3. Main journeys

1. **Choose cameras.** Envelope › Sensors: filter by modality, shortlist 3–5 → compare in the trade table → select one; the inspector shows the product card.
2. **Place and check them.** Envelope › Placement: pick a named layout (recommended = multiview8c03) → Coverage: colour the hangar by overlap, click a camera to see what it paints, toggle up-facing views, read hangar occlusion % and blockers by part → Compare two layouts, with deltas in the inspector.
3. **Evaluate on any object (the milestone, D25).** Bottom dock: pick an object, pose and faults → Run → Envelope › Coverage turns on the truth overlay: the model coloured by how many cameras see each patch, one camera's paint on selection, hangar-hidden patches, and bounding-box occlusion % → Envelope › Run: envelope against the true model (retained, candidate ÷ true, regions). Truth overlays carry a 'truth' pill.
4. **Plan the scan.** Scan › Sensors → Platforms → Motion → Cloud; the BOM drawer updates the total as units are added.
5. **Review cost.** Topbar BOM drawer: grouped lines, price confidence, assembly switcher.

## 4. Design tokens (from the selection-panel mockup; light and dark follow `prefers-color-scheme`)

| Token | Light | Dark | Role |
|---|---|---|---|
| `--bg` / `--canvas` / `--panel` / `--raise` / `--hover` | #f3f5f6 / #e9eef1 / #fff / #edf0f2 / #dfe5eb | #121518 / #15191d / #1d2125 / #292e34 / #353c43 | Surfaces |
| `--ink` / `--dim` / `--faint` / `--line` | #17202a / #445466 / #586777 / #d1d8de | #f2f4f5 / #bec6cc / #9ba6b0 / #383f45 | Text levels, rules |
| `--acc` | #bf4800 | #ff8643 | Selection, active stage |
| `--good` / `--warn` / `--bad` / `--blue` / `--violet` | #007253 / #895900 / #bc2b2b / #126bb0 / #823bb1 | #79d9b6 / #e8bd67 / #ff8686 / #80c3f9 / #d6a3f9 | Meaning only: state, tier, grade |
| `--font` | Inter, system-ui | | Values (tabular, semibold), labels, controls |
| serif | Source Serif 4, Georgia | | Narrative people wrote: why, notes |
| `--mono` | ui-monospace, SF Mono, Menlo | | IDs, paths, dates, versions (small, faint) |
| `--body` / `--heading` / `--small` | 13 / 15 / 11 px | | |
| `--gap` / `--radius` | 12 px / 8 px | | Spacing unit, corners |

Rules: colour carries meaning only. Pills are for state (filled, tinted) and tags (outline, 85 % opacity), never for values. Missing values are italic at 60 % opacity. Units and denominators are faint small sans. Overlap ramps in the canvas use one sequential scale (0 = `--bad`-tinted grey, 1 → 5+ light → dark `--good`); categorical cell classes use `--good` (seen), `--warn` (hidden by hangar) and `--violet` (out of frame).

## 5. Frameworks

- **Keep three.js** with OrbitControls and the axis gizmo. It is the canvas; nothing replaces it cheaply.
- **Replace Tweakpane with plain HTML controls styled by the tokens above.** Tweakpane brings its own theme and density, which is why the build doesn't look like the mockups. Native `<details>` covers collapsible groups, and `<select>`, `<input type=range>` and `<button>` cover every control we have. That means no dependency and one stylesheet.
- **Keep Vite** as the dev server; it costs nothing at runtime. Keep the tooltip library only if it themes from CSS variables; otherwise use a 30-line popover.
- No docking library (D23). No CSS framework: the tokens are the framework.

## 6. Data contract for new views (all on main)

`GET /api/{multiview,painted,occlusion}/<layout>` serve `runs/design/<layout>/*.json`; `.../<array>.bin` serves arrays from the matching `.npz` with `X-Dtype` and `X-Shape` (as the coverage routes do). `GET /api/exposure/<case>/<placement>[/<array>.bin]` serves `runs/cases/<case>/<pl>/exposure.*` (model coverage; `tools/run_case.py` writes it with every object run), shown in Envelope › Coverage and Run, labelled truth (D25). Each JSON's `arrays` key documents dtype and shape. Bitmasks are uint32, and bit k is camera k in installation order. Producers: `tools/design_study.py`, `tools/exposure.py`; module docs: `src/hangar/design/README.md`.

Stage tree and Coverage views proposal (12/17, camera-eval thread): [stage-ia.md](stage-ia.md).
