---
id: ui.client
part: ui
stage: shared
status: experimental
owner: claude
inputs: [installation, coverage, envelope, measurements, score]
outputs: []
depends_on: [lab]
spec: ../docs/design.md#gmr-hsc-ui
---
# GMR-HSC-UI client

Up: [repo](../README.md) · Spec: [design § GMR-HSC-UI](../docs/design.md#gmr-hsc-ui) · Server: [src/hangar/lab](../src/hangar/lab/README.md)

**Purpose.** The run viewer has a single STL submission action, a stage strip, top-corner overlay sidebars with native controls, a three.js viewport (Z-up, orbit controls, ViewHelper gizmo) and a run timeline. It is a projection of server files and computes nothing others depend on.

**Run live (one command, hot reload).** Packages are pinned in `package-lock.json`.
```
npm ci --prefix ui          # first time only
npm run live --prefix ui    # API server on 127.0.0.1:8770 + Vite on http://localhost:5173
```
If port 8770 is occupied, use `HSC_PORT=8771 npm run live --prefix ui` to move both the API and its proxy target. `UI_PORT` moves Vite. **UX tester:** `sh ui/scripts/ux-sync.sh` pulls main and keeps a second live server on 5174/8771; `node ui/scripts/ux-drive.cjs STEPS.json` replays a user session with screenshots and error logs ([agents/ux-test](../agents/ux-test/README.md)). The production build separates three.js and controls from the application.

In the Claude desktop app, the preview config `GMR-HSC-UI (live)` in `.claude/launch.json` runs the same command and opens the built-in browser on port 5173. With autosync pulling agents' commits, client edits hot-reload in place; restart after a change under `src/hangar/lab/` (the Python server). The two halves can also run separately: `uv run --locked python -m hangar.lab.server --port 8770` and `npm run dev --prefix ui`.
**Run (built, one server).**
```
npm ci --prefix ui && npm run build --prefix ui   # writes runs/ui-dist (gitignored)
uv run --locked python -m hangar.lab.server --port 8770   # open http://127.0.0.1:8770
```
Synthetic fixtures instead of real runs: add `--demo` to the server command. The gated hangar map, object meshes and rules digest are served by the server from `.local/` only; they are never in the bundle.

**Check (gate every UI handoff on it).** `npm run check --prefix ui` builds, starts a `--demo` server on a free port, screenshots every stage to `runs/ui-shots/check-<stage>.png` and exits 1 on: console errors or warnings, page errors, API 5xx, controls without a tooltip, a tooltip left on screen after the pointer moves away, or misplaced canvas overlays, broken Sim menus or theme controls. `-- --real` checks real `runs/` data (jobs off); `-- --url http://localhost:5173/` checks a server already running. Playwright is pinned locally. Install its browser once with `ui/node_modules/.bin/playwright install chromium`. Set `HSC_PY` if `uv run --locked python` is not how Python runs on the machine (cloud: `HSC_PY="uv run --locked --python /usr/bin/python3.12 python"`).

**Compare a model and its Envelope.** Choose an example object from the Object picker. Click **Fit object** to show the actual mesh in teal, then **Candidate** to compare it with the violet cells. The object draws through the hangar and cells for visibility. Use **Object** to hide it and inspect the space behind it. **Fit hangar** restores the full view. Switch models while fitted to follow their placement.

The viewport offers independent Cameras, Coverage, Hangar, Volume, Candidate, Unresolved and Ruled out toggles. Explicit choices persist across stages and reloads. Coverage controls the selected study on Envelope → Coverage and the placement grid elsewhere. The grid defaults to the floor slab. The toolbar shows the layout and a short run ID. When no matching Envelope exists, park the crane and select play beside **Envelope**. The UI reads completed case runs matching the model, pose, suite and installation. Demo fixtures use their own saved files.

**Layout.** `src/panels/<stage>/<panel>/{panel.json,index.js}`: the manifest gives stage, slot (`controls`, `results`, `sim`), order, status and tooltip; `index.js` exports `controls(folder, ctx)` or `results(el, ctx)`. `src/viewport/layers/` holds one module per layer. `src/shell/` owns navigation, the toolbar and the run timeline. The canvas fills the workspace. Content-sized sidebars anchor to the top corners. The layer and fit buttons stay on the viewport. The stage buttons navigate the selected run. The panel anchors and content height follow [D23](../docs/design.md#decisions). Camera aliases use local north +Y, east +X and up +Z. Placement pairs each mount with its camera model.

**Appearance.** Follow the [shared design standard](design/README.md) for every module. The [BOM drawer](src/chrome/bom/README.md) compares generated assemblies and opens the shared product inspector. Edit [theme.css](src/theme.css) for the Inter type scale, spacing, accent, semantic colours and both canvas palettes. Dark is the initial theme. The theme menu also offers Light and System, which follows the OS. The gold controls and charcoal palette draw on the [GrayMatter site](https://factory.graymatter-robotics.com/). No official brand match is implied.

**Workflow.** [Navigation](src/shell/nav.js) exposes the stages; [direction](src/shell/direction.js) gives each stage and substage its default shot (layers, filters, camera) and defines the run timeline. A layer toggled by hand holds until the stage changes; **Restore stage defaults** in View re-applies the shot.

- **Object** (topbar, left) opens on the first load of a tab: example objects, recent scans, upload an STL.
- **Setup** walks the deployment playbook: site map, control network, fixed cameras, robot commissioning, object in place, safety, baseline. Each step directs the viewport; its dot says how much the simulator models. Deployed lists the object, cameras, targets and fleet.
- **Envelope**: Cameras (placement), Coverage, Result (envelope, scan targets, vs truth).
- **Scan**: Fleet, Mission (paths, collisions, battery), Cloud.
- **Score** opens framed on the Judge heatmap.

BOM, Report, Compare and Rules sit at the right of the topbar; the logo opens Blueprint. Playback only reads saved files. Held-out placements and fault runs stay on the CLI. The scan uses the frozen crane position.

**View menu** (toolbar, layers icon): every viewport filter in one place, grouped Site, Object, Fixed cameras, Envelope, Fleet, Score. Groups that do not apply to the open stage are hidden and the open stage's group is highlighted.

**Run timeline** (bottom bar): Envelope (Cameras, Coverage, Result with each camera's change mask) and Scan (Fleet, Mission in simulated time) on one track, a small gap between views and a wider one between stages. Setup, Cloud and Score are single views opened from the topbar. Speed is a multiple of recorded time: 1× plays the mission as long as the recorded run took, the default is 10×, and the button at the left cycles 1–50× (shift-click goes back). The views before the mission are short beats. The mission shows mm:ss ticks and the mission clock. Buttons: ⏮ back one view, the gold ▶| plays to the next view and stops (space), ▶ plays everything to the end (shift+space), Loop restarts at the end. Views are each stage view plus the moment the last vehicle is home; the mission plays through landings. The mission has one lane per robot with capture ticks and event icons, a mm:ss ruler and an All home marker. Hover anywhere on the bar for what is there. Click a robot's lane to follow it with the camera; with no robot followed, the camera keeps every robot and the object in frame until you orbit. Clicking a stage in the topbar moves the playhead.

**Verification.** Run `npm run check` for lint, tests, production build and browser checks. Coverage with `--demo` uses a fixture.

For cloud Chromium, use `PLAYWRIGHT_CHROMIUM_EXECUTABLE=/opt/pw-browsers/chromium npm run check --prefix ui`. The browser check also exercises mesh visibility, fitting, stage changes and independent space overlays when real assets are present.
The check starts with `npm run lint --prefix ui` (ESLint, complexity limit 12) and verifies D23 anchors, content height and numeric wrapping on each stage.

**System map.** Start a review in Walkthrough. Each question pairs a dated simulation comparison with a limitation and the next test. The steps span several experiments, including the fixed scanner fallback. They do not describe a single run. The comparison links open [engineering evidence](../docs/engineering.md). Keep the selected rows in [mapStudies.js](src/chrome/mapStudies.js) aligned with those dated tables.

For development, open Module explorer from a study or planned module. Search by path, artifact, stage or status. The centre shows declared producers and consumers across architectures. The inspector separates code imports from data flow and opens the module README. Roadmap separates milestones from readiness. Full graph opens the standalone swimlanes and artifact index. Explorer, Roadmap and Full graph poll the generated JSON every four seconds. Regenerate with `python tools/system_map.py` after manifest changes.

## Design reports

[Field vocabulary](src/fields.js) maps catalogue suffixes to units and coverage statistics to display labels. The required-field lists flag evidence to check against Rules 2 and 3. They cannot determine compliance on their own.

Generate design reports with `uv run --locked python tools/design_study.py config/layouts/{best8_corners,recommended}.installation.json`. The recommended installation is stored as multiview8c03. Run writes exposure alongside each object result. System receives no evaluation truth. Reload after generating reports.

## Hosted review

[The service page](../src/hangar/service/static/index.html) uses the same sequence with the hosted job API. A job hash reopens its status or score. Setup and Scan embed the [3D viewer](src/replay/main.js). Load measured cloud streams the full PLY only when requested and retains up to 200,000 actual vertices in the browser. Coverage colours in the motion replay represent separate evaluation samples. Envelope reads recorded volumes from run.json. Camera masks and grid data remain local. The shared history follows service retention. The example list has no hosted run assignments until recorded artifacts are supplied. Never infer a match from an uploaded object.

Rebuild with `npm run build:replay --prefix ui` after viewer changes. `node ui/scripts/reviewer.test.mjs` checks the release files with intercepted requests.
