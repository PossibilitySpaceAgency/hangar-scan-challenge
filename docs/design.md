# Design spec — Hangar Scan Challenge

The single source of truth for intent, structure and decisions. Four top-level docs are tracked: [README](../README.md) for how to run it and its current state, [how a scan works](how-a-scan-works.md) as a one-page walkthrough, this spec, and [engineering](engineering.md) for measured evidence. Every module folder has one README holding its spec ([Code structure](#code-structure)); other markdown lives in `review/` (reviewer rubrics), `agents/` (agent working material) and `.local/objects/` (test-object sources). Git history is the archive. Challenge rules: the **Rules** panel in GMR-HSC-UI, read from the private local digest. They are never copied into tracked files.

## Current pass

**Now: the ground + drone scan (stage `ground-drone`).** Spot + RIEGL VZ-600i and two Ascent Spirit + MotionCam-3D L scan the envelope in parallel inside one drone battery (D32–D39); walkthrough in [how a scan works](how-a-scan-works.md), results in [engineering](engineering.md#ground--drone-stage--2026-12-17). The pass-1 text below still defines discovery.

**Pass 1 — the fixed-camera envelope.** Fixed cameras search the hangar for one unknown object. The pass outputs an *envelope*: the regions that may contain the object, the regions ruled out, and the regions left unresolved. Done: discovery now feeds the `ground-drone` stage above, which added motion platforms, collision detection, route planning, depth sensing, registration, fusion and PLY output in the same structure.

**Milestone.** The analytic sizing of an 8-camera layout is validated in GMR-HSC-UI by a raycast coverage map of the search volume, and coverage and resolution are satisfactory. See [D7](#decisions).

## The firewall

Six parts. Each part may read only what its row allows. The firewall is enforced by an import check that covers `src/` and `tools/`.

| Part | Reads | Produces |
|---|---|---|
| Catalog | Datasheets | Product specs, prices and sources, each value graded spec, assumed or measured |
| Design | Hangar map, catalog | A frozen installation: sensors, mounts, poses, site modifications, BOM |
| Sim | **Everything, including the object** | Measurements (images, ranges), injected faults, collisions |
| System | Hangar map, installation, measurements | Envelope (pass 1). Later: plans, poses, stitched cloud |
| Judge | Truth plus System output | Scores: visibility, envelope quality, 3/100 mm coverage, cost, time |
| UI | Outputs of all parts | A projection only. The UI computes nothing that another part depends on |

Shared kernels, such as raycasting and camera models, are truth-agnostic. They take whatever mesh the caller passes in. Sim passes the map and the object. Design and System pass the map only.

**Truth in evaluation (D25).** The firewall binds the *test-time* path: System never reads the object, its placement or private run data (GMR disqualification rule). Evaluation is different: for the current milestone the goal is to pick any test object and evaluate how well the cameras cover the model and how good the envelope is, with truth visible. Judge outputs (`score.json`, `exposure.json`: model coverage per camera, hangar-hidden surface, bounding-box occlusion) may be shown in any UI stage, labelled truth. Design search objectives stay map-only, so a layout is never tuned to one object's file.

## GMR-HSC-UI

The dev and prototyping UI, dense and quiet. No icons, no subtitles, no decorative chrome. Every control has a tooltip that explains it, so panel text stays out of the sidebar. The tooltip on the name "GMR-HSC-UI" expands it: GMR Hangar Scan Challenge UI.

```
[ Setup > Sensors > Placement > Envelope > Score ]           GMR-HSC-UI   Rules
┌ 3D viewport fills the workspace ──────────────────────────────────┐
│ ┌ controls ─┐        View · Layers · Pass             ┌ results ──┐ │
│ │ current   │                                         │ data for  │ │
│ │ stage,    │                                         │ current   │ │
│ │ sub-panels│                                         │ selection │ │
│ └ in order ─┘                                         └ or stage ─┘ │
├ Sim footer: Object · Pose · Faults · Crane · Run · transport ──────┤
└───────────────────────────────────────────────────────────────────┘
```

**Layout (D23).** Panels are fixed, not draggable. The controls and results panels float on the canvas, anchored to its top outer corners, and grow in height to fit their content. A fixed width is fine where it avoids wrapping problems.

- **Stage strip.** Plain text in the form `[ A > B > C ]`. The active stage is bold. A stage whose inputs changed upstream is dimmed until it is recomputed. Score is disabled until a Sim run exists.
- **Left: controls.** Only the active stage's controls. Sub-panels run top-down in the order of the reasoning and collapse to one line. Only meaningful controls show by default. Experimental controls appear only when the toolbar's experimental toggle is on, and they are marked.
- **Right: results.** Data for the current selection (a camera, a cell, a candidate region) or for the stage as a whole. Numbers carry units and a denominator.
- **Floating toolbar.** Settings that apply across stages: view presets, layers (structure, search volume, FOVs, coverage, ghost object), a pass selector and the experimental toggle. The ghost object draws the current Sim object faintly and labeled. Design code never reads it, but truth-labelled evaluation overlays (model coverage, envelope vs truth) may appear in any stage (D25).
- **Sim dock.** A floating bar along the bottom, built from the same modular panels. It holds the object from the test suite or an upload, the pose and placement, the crane state, faults (camera loss, calibration drift, noise, crane moved between background and capture) and run/play controls. The dock is the only place the object exists.
- **Standard parts, standard vernacular (D9).** Reuse familiar systems and vocabulary; the packages are conventions, not law. Layout: fixed anchors (D23), no docking library. Controls: [Tweakpane](https://tweakpane.github.io/docs/), where folders are the sub-panels. Scene: three.js with orbit/pan/zoom controls and an axis view gizmo, behaving as in Blender and Fusion. Playback: the usual transport of play/pause, step, scrub, speed and time. Tooltips use a standard tooltip library. Pin versions when the build starts.
- **Rules.** A searchable modal of the challenge digest. A local server reads it from `.local/site/`, and a public build never bundles it.

### Stages (pass 1)

| Stage | Question | Sub-panels (top-down) | Results panel | Output |
|---|---|---|---|---|
| **Setup** (was Scene, renamed 12/18) | Where are we deploying, and is the site ready to scan? | Site map · Search volume (the full interior minus structure, roof cavity included) · Assumptions (smallest object, crane state, budget) · planned: site survey, control network, camera calibration, robot commissioning, safety and network, acceptance baseline ([deployment playbook](../agents/plan/deployment-playbook.md)) | Volumes, structure list, assumption ledger, setup summary | Search volume, assumptions and site readiness |
| **Sensors** | Which products could do this job? | Modality · Shortlist (3–5 products) · Lens and mode | Trade table: price, resolution at range, FOV, frame time, weighted score and the weights used | Sensor shortlist with one selection |
| **Placement** | Where do they go, and what do they see without the object? | Platforms (fixed mounts, roof, crane as an option) · Layout (named candidates, not coordinate lists) · Assignment · Site modifications (patterned surfaces, priced) | Coverage of the search volume: views per cell, ground sample distance, blind cells, cost. Compare 2–3 layouts side by side | Frozen installation |
| **Envelope** | Given only the measurements, where could the object be? | Inputs (per-camera images) · Method · Evidence (support, contradiction, none) | Candidate, ruled-out and unresolved volumes. Per-region evidence and the next observation needed | Envelope handoff for the next pass |
| **Score** | How did it do against truth? | Metrics · Overlays, labeled *offline truth* | The [acceptance checks](#acceptance-checks) per case, worst case first | Report. Nothing here feeds back into design |

## Code structure

Code is cheap, and legibility is the constraint. Every aspect, stage and sub-stage of the process gets its own folder with a small API. One folder holds one replaceable function or component, with its own inputs and outputs. Helpers don't get folders.

- **Module README.** Every module and submodule folder has a `README.md`. It is that module's spec, and it is the only place the spec lives. Its YAML front matter is the manifest: `id`, `part` (from the firewall table), `stage`, `status`, `inputs`, `outputs`, `spec` (link to the section of this doc it implements). The body is short, in this order: purpose (one sentence), contract (artifact types in and out, units, frames), behavior, the acceptance checks it owns (IDs from this doc), and the known limits. A parent README lists its children with links. Each README links up to its parent and to this doc. This doc links down to the top-level modules only. A module's details never get repeated here.
- **Manifest fields** follow Backstage's `catalog-info.yaml` in a smaller form: `id`, `part`, `stage`, `status` (`planned` | `experimental` | `stable` | `deprecated`, matching Backstage `lifecycle`; `stable` was `fixed`, renamed so it can't be read as fixed sensors), `owner` (`claude` | `codex` | `corey`), `inputs`, `outputs`, `depends_on`, `spec`, and optional `track` (`core` | `fallback` | `explore` | `optional`: which roadmap path the module serves), plus `serves` (the `agents/plan/workflow.csv` row ids whose `modules` cell names this module, kept in sync by `python tools/repo_lint.py --fix-serves`) and `tests` (the test files that pin it; `uv run --locked pytest -q <tests>` is how to test it). The body opens with a `**Purpose.**` sentence. Decisions stay in this doc, not in ADR files.
- **Graph.** A small generator reads the README manifests and writes `arch/hsc.architecture.json`, with a do-not-edit banner inside the JSON. The generator fails on a broken link, a missing manifest field, or a `stable` module that depends on an `experimental` one. If the graph can't be drawn, the structure is wrong.
- **System map.** `tools/system_map.py` joins the manifests with this doc's stage, milestone and readiness tables into `arch/system-map.json` and a standalone page, `arch/system-map.html`: parts × stages swimlanes, artifact flow, and the roadmap with a live clock. It fails on a System module that lists a truth artifact as input (E1) and, in `tools/check.sh`, on a stale map. Rerun it after changing a manifest or those tables.
- **Review.** Two read-only agents in `.claude/agents/`. `cruft-audit` covers over-indexing, oversteering and dead content. `rules-redteam` covers firewall breaks and rule compliance. Run both before a handoff and before submission. Their reports go to `agents/audits/`.

```markdown
---
id: system.envelope.carve
part: system
stage: envelope
status: experimental
owner: claude
inputs: [installation, images]
outputs: [envelope]
depends_on: [kernel.raycast]
spec: ../../../docs/design.md#stages-pass-1
---
# Silhouette carve
Up: [envelope](../README.md) · Spec: [design § Stages](../../../docs/design.md#stages-pass-1)

Purpose. … Contract. … Behavior. … Owns: E2, E3. … Limits. …
```
- **Boundaries.** Modules exchange typed artifacts (files or dataclasses), never each other's internals. A module may import only from its own part, the shared kernels, and the artifact types of upstream stages.
- **Experiments.** An experiment is a new module or a new data variant, flagged `experimental`. Dropping it means deleting the folder and its one registry line. Nothing `stable` may depend on anything `experimental`.
- **Data, not code lists.** Mounts, layouts, products and test cases are data files. Code never holds an index of camera positions.
- **UI panels** follow the same rule: one folder per panel with a manifest (stage, sub-stage, status, tooltip). Panels read state and call the local server. They never hold geometry logic.
- **Compute.** A local Python server. Cheap results (FOVs, coarse coverage) recompute when a control changes. Heavy ones (rendering, envelope) run as jobs whose cached results the UI replays.

## Repo standards

Firm per D8: the repo and how agents work in it will be judged. Every standard has a check in `tools/check.sh`, which must pass before any commit is handed off.

| ID | Standard | Enforced by |
|---|---|---|
| RS1 | **Doc set** (D2). Tracked docs are README, AGENTS/CLAUDE, this spec, engineering, and one README per module or config folder. No session logs, run logs or generated output in Git. Agent working material lives in `agents/`. `docs/how-a-scan-works.md` is the one-page walkthrough for judges. | `tools/repo_lint.py` |
| RS2 | **Links resolve.** Every relative link and heading anchor in a tracked doc points at something that exists. | `tools/repo_lint.py` |
| RS3 | **Small units.** Python files over 500 lines trigger a warning only (D28). Review whether the file has distinct responsibilities worth splitting. Documentation limits remain 80 lines for README, 40 for AGENTS, 400 each for design and engineering, and 120 for module READMEs. Functions have limits of 12 complexity, 5 parameters, 12 branches and 50 statements. | `tools/repo_lint.py`, ruff `C90`, `PLR` |
| RS4 | **Law is quoted** (D15). Decisions rows have five cells and a known status; Law and Preference rows quote the project lead. Nothing cites a missing or withdrawn decision. | `tools/repo_lint.py` |
| RS5 | **Every module is tested.** Each `src/hangar` package with code is imported by at least one test. | `tools/repo_lint.py` |
| RS6 | **Clean code.** PEP 8 names; no dead or commented-out code; no `print` in library code; typed public functions; a docstring on every module; absolute imports; ruff format; pyright standard mode. | ruff (rule list in `pyproject.toml`), pyright |
| RS7 | **Bounded contexts.** Each firewall part is a bounded context with its own vocabulary, defined in its module README contract. Parts never import each other. They share only `artifacts` (types), `kernel` (truth-agnostic geometry) and `site` (the public map); data crosses parts as versioned artifact files. | import-linter, 9 contracts |
| RS8 | **Module manifests** (D8). Every module folder has a README manifest; the graph in `arch/` is regenerated; nothing `stable` depends on `experimental` or `planned`; `arch/system-map.*` is current. | `tools/arch_graph.py --check`, `tools/system_map.py --check` |
| RS9 | **Debt ratchet.** Existing violations are listed with their owner, as per-file ignores in `pyproject.toml` and as `DEBT` in `tools/repo_lint.py`. New code must pass. A fixed item must be removed from the list (the lint fails on stale debt). Never add debt to make a change pass. | `tools/repo_lint.py`, code review |
| RS10 | **Handoff gate.** Before a ledger handoff: `tools/check.sh` green, then the `handoff-review` reviewer on the commit range. Its report goes to `agents/audits/`. | Ledger entry cites both |
| RS11 | **Reviewers follow one pattern.** Judgment checks (handoff, UX, doc maintenance, challenge rules) are [reviewers](../review/README.md): a rubric, an agent wrapper and a registry entry each, reporting to `agents/audits/` with a `Verdict:` first line. Anything scriptable goes into `check.sh` instead. | `tools/reviews.py` |
| RS12 | **Every folder has context.** Each tracked folder under `src/hangar`, `tools`, `tests`, `config`, `deploy` and `arch` has a README (purpose, contents, owner, how to test). Each `src/hangar` manifest names the workflow rows it serves, its test files and a purpose; a folder with code has a manifest and at least one test. The `src/hangar` and `src/hangar/sim` package roots get a plain README. | `tools/repo_lint.py` |

**Gaps.** UI JavaScript has a visual check (`npm run check --prefix ui`) but no linter yet; the UI lead owns adding one. `tools/` scripts are outside the import contracts; they stay thin CLIs over part modules.

## Test suite

[Fifteen workpieces](../.local/objects/INDEX.md) run individually. [The case file](../config/cases.toml) defines the names, test purpose and two poses per mesh. Use a for development and reserve b for blind runs. Sim places each model on the floor in metres. Judge samples by area independently of Sim. Only the private repo carries meshes and provenance (D16). See [fixture checks](../tests/test_object_suite.py).

| Application | Workpieces | What to inspect |
|---|---|---|
| Fabrication and specialty vehicles | Welded battery tray, pickup truck cap | Deep pockets, window returns, inside and outside surfaces |
| Machinery | Portable air compressor, ABB IRB 6700 arm, Perseverance rover | Fins, joint recesses, overhangs, undercarriage |
| Shipbuilding | Marine propeller, ship hull block | Blade roots, stiffeners and access openings |
| Aerospace | Engine inlet ring, Global Hawk UAV | Lip and throat, thin edges, high aspect ratio |
| Hangar-scale tests | NASA crawler-transporter, Space Shuttle orbiter, patrol vessel on keel blocks, steel through-truss bridge span, horizontal process vessel | Tracks, high fin, curved sides, overlapping braces and nozzle recesses |
| Stress case (D36) | Boeing 787-10 | Long span and overhead clearance |
| Separate negative control | Empty hangar | False positives |

The old mast, scaled rocket, drill press and vehicle group remain [regression fixtures](../.local/objects/regression.toml) for previous results. The vehicle group combines four unrelated objects in one scene. The tray and arm add floor-level openings and joint recesses, while the propeller and UAV challenge thin-edge coverage. Only the archived mast tests sub-centimetre guy wires.

## Acceptance checks

Checks for pass 1, adapted from Codex's draft of 12/16. Score shows them per case.

| ID | Check |
|---|---|
| S1 | Map, mounts and results share one metric frame: floor z = 0, 80 × 72 m, eaves 24 m, ridge 31 m. |
| S2 | Every point of the search volume, roof cavity included, is searched or explicitly unresolved. Nothing is silently dropped. |
| S3 | Hiding structure in the UI changes neither the observations nor the outputs. |
| P1 | Every mount attaches to mapped structure. Any unknown clearance or service access is flagged. |
| P2 | One installation definition drives Sim rendering, FOV display and coverage. Faults such as a pose shift or a lost camera propagate into the reported coverage. |
| P3 | Coverage reports its denominator, grid pitch, crane state and the minimum number of views per cell. Overlapping views are counted once. |
| P4 | Layouts are compared on the same suite, and the comparison reports coverage, GSD, cost and the views each layout loses. |
| E1 | Replaying System with the object file, the true poses and the case identity unavailable gives the same output. |
| E2 | Evidence distinguishes support, contradiction and no evidence. A blocked, invalid or out-of-frame pixel is no evidence. |
| E3 | Thin features and separate parts survive. Keeping only the largest component fails. Display filters never change the handoff. |
| E4 | The handoff is machine-readable: candidate regions in world coordinates, unresolved space, evidence quality, and a recovery reason when the envelope is empty or covers everything. |
| E5 | Usefulness: candidate volume, unresolved volume, reference surface retained and empty-room false positives, against searching the whole volume. An envelope covering all space and an empty envelope both fail. |

## Roadmap to submission

> **Status: plan of record from the project lead's answers of 2026-12-17 12:21 PT** (D18–D22). Rows not covered by a Decision are Claude's proposals, owned by the roadmap and integration thread. Ownership and work packages are in the ledger (`agents/COLLAB.md`).

**Clock (D18).** The submission is due at about **18:08 PT on Fri 2026-12-18**. Until **midnight PT Thu 12/17** (moved from 18:00 by the project lead at 17:44 PT), exploration is unconstrained: parallel threads investigate architectures with no token or agent limit. At 18:00 PT the convergence gate picks one architecture to build. After that, the plan narrows to one submittable run.

**Hypothesis (project lead, D19).** A few *mobile* scanners guided by the camera envelope will beat fixed scanners, preferably drones, with registration as the key problem to solve. No architecture is selected yet. Fixed laser scanners are kept only as an insurance fallback.

### Pipeline stages, parts and UI

The 00–08 stages describe the *process*. The six firewall parts describe *trust*. They are orthogonal. Code is organised by part (the firewall), and stages become modules inside a part.

| Stage | Part that owns the code | UI stage |
|---|---|---|
| 00 Site and hardware configuration | Catalog, Design | Setup, Sensors |
| 01 Sensor installation | Design | Placement |
| 02 Object discovery and envelope | System (Sim renders the measurements) | Envelope |
| 03 Acquisition planning | System (`system.planning`) | Acquire |
| 04 Motion and execution | System commands; Sim executes (`sim.platforms`: kinematics, collisions, batteries) | Acquire |
| 05 Precision measurement | Sim produces observations from a commercial sensor model; System chooses mode and window | Acquire |
| 06 Localisation, registration, fusion | System | Cloud |
| 07 Coverage assessment and recovery | System (its own `CoverageEstimate`); Judge scores separately | Cloud, Score |
| 08 Final point cloud and report | System (PLY); Design (BOM) | Score |

**05 is not a System stage.** The sensor model, which turns a scan command into noisy ranges, belongs to Sim. System only chooses what to scan and receives observations. This keeps the firewall where Rule 7 needs it.

The UI strip grows to `[ Setup > Sensors > Placement > Envelope > Acquire > Cloud > Score ]`.

### Phase A: explore (until midnight PT Thu)

Each exploration thread investigates one architecture. It owns its own experimental modules (flag `experimental`; a dead end is deleted or demoted to `planned`). At the gate, it delivers **one row in the common comparison** plus a build estimate.

| Thread | Architecture | Key question by the gate |
|---|---|---|
| Drone scanning and registration | D (aerial, alone or with ground) | Can a commercial drone payload plus pose sources (fiducials, UWB or total station, VIO) and registration reach usable RMS and coverage on undersides and tops in a credible flight time with batteries and charging? |
| Ground mobile scanners | A / B (repositionable TLS, robot with articulated scanner) | How many stations or robots, and how long, to cover the envelope including undersides? What do pose error and registration cost? |
| Fixed-scanner fallback | E | The insurance path: 12 fixed TLS stations (`--stage fixed-tls`), ported from the deleted held code (D29) |
| Hardware catalog and BOM | All | Products, prices, models, BOM generator; supply each thread's candidates |
| Submission engineering | All | Hosting, packaging, judge-facing run flow; architecture-neutral |

Architectures C (crane head) and F (broad survey plus targeted recovery) stay framed unless a thread picks them up. F is the natural combination of the envelope with any mobile thread.

**Common comparison (the gate's input).**
- One row per architecture, all on the same cases (787 placement a, the concave machine, the small part, the empty hangar) and scored by the same Judge (3 mm, 100 mm, RMS).
- Columns: 3 mm coverage, 100 mm coverage, RMS, simulated time to scan, installed cost (low/base/high), perception sensor count (≤ 20), batteries and charging handled (y/n), **level** (1 ideal viewpoints, 2 commercial sensor at those viewpoints, 3 executable with estimated poses), and the build estimate to M1.
- Rows live in `docs/engineering.md` § Architecture comparison. The integration thread owns the section; each thread supplies its row.
- Rows of different levels are never compared as equals.

**Interfaces every thread uses** (integration owner keeps them in `src/hangar/artifacts/`; propose changes in the ledger):
- Input: the pass-1 `Envelope` (candidate and unresolved regions in world metres) and the hangar map. Never the object.
- `Observation`: a sensor-local scan (sensor id, mode, window, timestamp, ranges or points in the sensor frame, noise profile id).
- `PoseEstimate`: platform or sensor pose with covariance, method (fiducials, odometry, total station, SLAM) and residuals.
- `Cloud`: the world-frame PLY plus per-point provenance (sensor, scan, ray or pixel). Inferred geometry is never a point.
- `CoverageEstimate` (the system's own) versus `Score` (the Judge's). These stay strictly separate.
- `Trajectory` and `ScanPlan` get defined by the first mobile thread to need them. The integration owner reviews them before a second consumer appears.

### The midnight gate (Fri 00:00): converge

**Deferred to midnight.** At 17:44 PT the project lead moved the gate from 18:00. He isn't yet sure the drone assumptions, simulation parameters and timing are right, and he wants to see results in the UI before deciding. The recommendation below waits for that review.

**Gate held (Claude overnight lead, 12/17 ~22:00 PT; record: [gate-midnight.md](../agents/plan/gate-midnight.md)).** Build and submit the `ground-drone` stage: Spot + RIEGL VZ-600i windows and two Ascent Spirit + MotionCam-L, running at once inside the drones' one sortie, fixed TLS as fallback only. Joint runs at placement a (c72d0dd, drones kept 2 m apart): concave machine 69.2 % / 98.6 % in 30.0 min, small part 66.6 % / 100 %, guyed mast 85.2 % / 94.3 %, rocket stage 53.6 % / 82.9 %, 787 stress 36.0 % / 86.8 %. Not law; the project lead can reverse it. The 17:45 PT recommendation below is superseded.

**Outcome at 17:45 PT (superseded, see the next paragraph).** The project lead set the platforms himself at 16:39 PT: one ground robot and one drone (D27). The rows in [engineering § Architecture comparison](engineering.md#architecture-comparison--phase-a-2026-12-17) are all level 3.

**Superseded at 21:00 PT** by D32–D39: Spot + VZ-600i on the ground, Spirit drones positioned by their own cameras on the wall targets (no total station), one sortie, SE home. Kept below as the 17:45 PT record.

**Recommendation (Claude, 17:45 PT; not law until the project lead picks on the decision card):**
- **Primary.** A ground AMR with a mast-mounted TLS scans every surface it can reach. On the 787 it gives B 76.8 % at 3 mm and 99.4 % at 100 mm (A + B: 84.8 % and 99.96 %).
- **Targeted recovery.** The drone flies only the holes left in the ground cloud: tops, the fin and the wing uppers. Its poses come from a total station and are anchor-ICP'd to the ground cloud. Fused RMS stays under 1 mm through a 7 mm datum fault.
- **Discovery.** The 8 fixed cameras give the envelope that steers both.
- This is architecture F, built from the two platforms D27 requires. It uses 15 of the 20 perception sensors.
- **Fallback.** Fixed TLS (E, level 3 today: 85.2 % / 95.8 % on the 787) stays runnable until ground + drone passes M1. It is the backup PLY, not the plan.
- **Open risks:**
  - mast stability and MiR600 pricing;
  - ground batteries not yet modelled;
  - drone contacts under the wings (19 in the slab run), so the drone must stay out of overhangs and fly only holes reachable from above;
  - unpublished TLS area-scan timing;
  - full-787 drone time.

### Phase B: build (after the gate)

| # | By (PT) | Done when |
|---|---|---|
| M1 | Fri 06:00 | `hangar run object.stl` produces envelope → plan → acquisition → poses → PLY locally, from the map and installation only. The Judge reports 3/100 mm and RMS on the suite. A subprocess test shows System can't read the object or private files |
| M2 | Fri 11:00 | Hosted: upload STL → background job → download PLY and report. Run viewer with product models, FoVs, fiducials, paths, timeline with fast-forward and collision log. `bom.json` and `sensor-config.json` generated from the installation and catalog |
| M3 | Fri 14:30 | Configuration frozen on development placements; one blind pass on held-out placements. BOM PDF with justifications and the write-up. Every readiness row green or waived by the project lead |
| M4 | Fri 16:30 | Clean public submission repo (D21): fresh clone → local run → PLY, and a hosted smoke test from that repo. Submit by 17:30 |

Codex's passes map onto this: 0 Foundation and 1 Discovery are mostly done; 2 Architecture selection is Phase A; 3 Precision, 4 End-to-end and 5 Physical execution are M1 for the chosen path; 8 Qualification is M3; 9 Submission is M4. 6 Adaptive and 7 Multiplatform are built only if the chosen path needs them, and are framed otherwise.

### Code growth

Add modules when a thread needs them. Each is a folder with a README manifest, `experimental` until a test pins it. The held legacy fixed-station files move into modules (`sim/scanners`, `system/localization`, `system/fusion`, `judge/cloud`) and are then retired. A platform model goes in `sim.platforms` (framed, promote it when used). BOM goes in `catalog/` (hardware lead's choice: the BOM is a pure function of catalog plus assembly). Don't add empty packages: no `transforms`, `uncertainty`, `compatibility` or `trade_studies` until code needs them.

**Hosting (D20).** Cloudflare is preferred: Pages for the viewer and front door. Compute runs where Open3D runs. If Workers can't host it, use Cloudflare Containers or another host, chosen by the submission thread. Requirements: live for 120 h, background jobs, and STL upload / PLY download.

## Submission readiness

**Source key:** R = challenge rule, S = submission item (`.local/site/challenge-digest.md`), Ours = our own standard, Opt = optional. Status is as of 2026-12-18 09:00 PT (overnight lead, after the Codex review); the architecture is the `ground-drone` stage held at the midnight gate.

| Item | Source | Status | Owner | Gap or risk |
|---|---|---|---|---|
| Commercial products only | R1 | `ground-drone` assembly selected: Spot + RIEGL VZ-600i, 2 Ascent Spirit + Photoneo MotionCam-3D L, 8 cameras, LightWare SF45/B obstacle lidar per drone, 152 wall targets; BOM $458k ($365–602k) | Hardware | Spirit price and charge time are quote/assumption grade |
| Real specs, derated; sensor config file with datasheet links | R2, S3 | `tools/bom.py --all` writes `sensor-config.json` with datasheet links per assembly | Hardware | — |
| Batteries and charging modelled | R3 | Drone: 38 min pack, 20 % reserve, one sortie ends the scan; holds and avoidance stops cost battery. Spot works inside the drones' 30 min box. Charge times catalogued | Hardware, OL | Spot battery isn't simulated (30 min is well inside its pack); Spirit charge time is an assumption (vendor publishes none) |
| ≤ 20 perception sensors | R4 | 15 counted on the selected assembly | Hardware | — |
| Runs locally and at a shareable link | R6, S4, S5 | CLI, lab job and HTTP service run the same `ground-drone` pipeline (parity test, `HSC_SLOW=1`) | Integration, OL | Hosted deploy waits on the project lead's go (Cloudflare, D20) |
| No object STL at test time | R7, R12 | System runs as `python -I -m hangar.pipeline.system_side`; 14 import contracts | All | — |
| Estimated poses for every sensor and platform | R8 | Spot resected on wall targets per stance; Spirits by nav camera on the wall targets + overlap ICP; pose errors reported per run | OL, AC | Fixed cameras use their installed poses |
| We stitch the cloud | R9 | One voxel merge of ground and drone returns with per-point platform and scan provenance | OL | — |
| Autonomous, no per-object settings | R10 | One stage config for every object | OL | Blind pass on held-out placements runs before the freeze |
| Don't touch the object; collisions detected, shown, logged | R11, R17 | Sim checks Spot body and drones against object and map, and drone against drone; contacts are in summary.json and motion.json | OL, path thread | Mast a: Spot grazes a 7 mm guy wire (0.9 mm) next to its anchor; the VZ-600i records the wire from earlier stances, so a two-round ground plan can avoid it (not built; [gate limit 2](../agents/plan/gate-midnight.md#known-limits-the-next-falsifiable-experiments)). Spot-to-drone isn't checked |
| Priced BOM PDF, justifications in Notes, write-up at the end | R13, S1, S2, S6 | `tools/bom.py` writes bom.pdf; write-up from `config/writeup.toml` | Hardware, write-up thread | — |
| Real product models with joints and flight attitude, paths, FoVs, fiducials | R16, FAQ | Parametric models from datasheet dimensions in the UI viewer | UI | No vendor meshes |
| STL upload, PLY download; background or live with fast-forward; 120 h live | S5 | Upload page and lab Run job with replay viewer | Integration, UI | 120 h clock starts at deploy |
| Object-only PLY in one world frame | Brief | Returns cropped to the open envelope plus a 4-sigma map band; hangar frame via wall targets | OL | — |
| Clean repo with run instructions | S4, D21 | `tools/submission/export_repo.py` builds it | Submission | The project lead creates the public repo |
| Point provenance | Ours | Platform and scan id per point | OL | — |
| `CoverageEstimate` kept separate from `Score` | Ours | Plan-time coverage (`residual.json`) vs Judge score are separate files | OL | — |
| Reproducible: byte-identical replay, pinned seeds | Ours | Seeds derived per stream; parity test compares cloud bytes | All | — |
| Held-out and blind placements | Ours | Blind pass on placements b running (agents/research/joint-runs/) | OL | Vehicle-group mesh isn't in the repo (download script only) |
| Demo video | Opt | Not started | UI | Optional |

**Scoring ambiguity.** The brief says 3 mm; the results page used 100 mm. We won't ask GMR (D22). Report both everywhere, and prefer dense measured points on visible surfaces.

## Framed modules

> **Status: Law, [D17](#decisions).**

A good idea outside the current scope becomes a **framed module**: a folder holding only a README manifest with `status: planned`. It has the purpose, why it exists, a proposed contract, proposed behaviour, a proposed acceptance check and its limits. It has no code. The graph shows it dashed. Nothing built may depend on it (`tools/arch_graph.py` enforces this). Building one means changing its status and adding code.

| Module | Idea |
|---|---|
| [`system.calibration`](../src/hangar/system/calibration/README.md) | Pre-scan check that each fixed sensor is where the installation says (the camera-bump case) |
| [`system.planning`](../src/hangar/system/planning/README.md) | Next-best-view and targeted recovery (architecture F) |
| [`sim.platforms`](../src/hangar/sim/platforms/README.md) | Commercial mobile platforms: kinematics, collisions, batteries (A–D) |
| [`design.fleet`](../src/hangar/design/fleet/README.md) | Fleet sizing and cost-performance curves: given an object, sweep N ground × M air configurations and pick the setup (the inverse of the challenge requirements); "Add platform / sensor" in the UI |

Candidates to frame next: crane head (C), ground robot with arm (B), drone (D), commissioning runbook and operator report.

## Decisions

**What is law.** A row here is **law** only when it quotes the project lead's own words with a date and a source. Everything else written in this repo, AGENTS.md and module READMEs included, is either a **convention** (the owner of the file may change it, and should say why in the commit) or an **assumption** (graded spec, assumed or measured). Status is one of **Law**, **Preference** (the project lead's stated preference, negotiable for a better solution), **Withdrawn** (kept so old references resolve) or *Unconfirmed* (recorded by an agent without the project lead's words; a convention until he confirms it). Agents propose new rows in the ledger. Only the project lead's words make one law.

| # | Date | Decision | Project lead's words (source) | Status |
|---|---|---|---|---|
| D1 | 12/17 | Pass 1 is fixed cameras ending at the envelope. The envelope is part of the solution: its purpose is to inform pass 2. | "pass 1 ends at envelope, but the envelope's purpose is to inform pass 2, part of the solution" (project chat, 12:28 PT) | Law |
| D2 | 12/17 | Doc standards and hygiene are set now, so polishing the repo before submission is easy. Tracked docs: README, this spec, engineering, one README per module folder. Nothing is untracked for now. | "Track everything for now, but I'd like to establish good doc standards/hygiene now so that repo polishing is easy prior to submit" (project chat, 12:28 PT) | Law |
| D3 | 12/17 | Withdrawn as a project-lead rule. Who may see the object follows the GMR challenge rules, checked by the challenge-rules compliance audit. | "Not my rule, we just need to make sure that all challenge rules from GMR are being followed/designed for" (project chat, 12:28 PT) | Withdrawn; challenge rules govern |
| D4 | 12/17 | Not depending on the crane is a preference, as is avoiding drones. Both are negotiable for a better solution. | "correct, not a rule a pref, like drones, totally negotiable for better solutions." (project chat, 12:28 PT) | Preference |
| D5 | 12/17 | Patterned surfaces are allowed, priced as a site modification, and always compared against a run without them. They are a first-stage module and appear in the UI. | "Yes, this is a first-stage module, and should be in UI" (project chat, 12:28 PT) | Law |
| D6 | 12/17 | Withdrawn. The kernel was rewritten because the first one was buggy; who writes it is not a rule. | "This was stated because the first kernel was buggy, doesn't need to be a rule" (project chat, 12:28 PT) | Withdrawn |
| D7 | 12/17 | Test whether 8 cameras (4 low corners, 4 on the roof) are enough. 12 is a hypothesis, not a baseline. | "yes" (project chat, 12:28 PT) | Law |
| D8 | 12/17 | Folder per component, each with a README holding its spec and manifest; the system graph is generated from them. Clean-code, modular and DDD standards are firm and enforced by checks now ([Repo standards](#repo-standards)), because repo standards and agent orchestration will be judged. | "yes, plus any other cleancode, modular/DDD standards we should enforce. Our repo standards will certainly be judged, this is a high priority and needs to be firm/built now." and "We're being evaled for our agent orch prowess as well" (project chat, 12:28 PT) | Law |
| D9 | 12/17 | Reuse good, familiar systems, patterns, vocabulary and frameworks. The chosen packages (Dockview, Tweakpane, three.js) are conventions, not law. | "My rule was more that we reuse good familiar systems/patterns/vernaculars/frameworks. Those packages were chosen but they're not law" (project chat, 12:28 PT) | Law |
| D10 | 12/17 | Repo cleanliness for submission is covered by D8. Private notes and tracked meshes do not need hiding in this repo; the public submission is built clean (D21). | "same as 8" and "… doesn't matter other than D8 above." (project chat, 12:28 PT) | Law |
| D11 | 12/17 | Everyone commits straight to `main`. No branch or PR per thread. | "No." to "Should each thread get its own branch and PR?" (project chat, 11:59 PT) | Law |
| D12 | 12/17 | Agents build the UI. The project lead views and uses it live on his machine while they work. | "Agents efficiently develop the UI but I want to be able to view/use it locally/realtime, preferably in Claude desktop app browser" (project chat, 11:59 PT) | Law |
| D13 | 12/17 | Delete the legacy lab code. The fixed-station PLY path is held pending the project lead's confirmation. | "Delete." to "Should the old lab code be deleted, moved to `legacy/`, or kept?" (project chat, 11:59 PT) | Law |
| D14 | 12/17 | The local UI server may start Sim runs. | "Yes." to "Can the local server start sim runs?" (project chat, 11:59 PT) | Law |
| D15 | 12/17 | Only quoted rows here are law; everything else is labeled a convention or an assumption. | "Audit for "rules" that LLMs have made in my name and ensure future work makes clear/discoverable what's law or not." (project chat, 11:59 PT) | Law |
| D16 | 12/17 | Challenge meshes, the sample BOM and small `.local/` notes are tracked in this private repo, so local and cloud agents see the same files. | "Whatever makes it simple for syncing and running local and cloud agents." (project chat, 11:59 PT). The project lead delegated the choice; the hygiene lead chose to keep them tracked, matching what commit 4fe5b0e already did | Law |
| D17 | 12/17 | Good ideas beyond the current pass go in the repo as framed modules: a README spec with design considerations, marked as a placeholder. Example: camera calibration before scans, low priority to build. | "our good ideas … belong in the repo as modules with specs, design considerations, etc., placeholders for continuing dev" and "Realworld, we'd validate/calibrate prior to scans. Low-pri to build actual capabilities, but it should be at least framed out as a module." (project chat, 12:09 PT) | Law |
| D18 | 12/17 | The ~18:08 PT Fri 12/18 deadline stands. Exploration is unconstrained (no token or agent limit) until 18:00 PT Thu 12/17; ideas narrow after that. | "yes, but we're in beast mode with no token/agent limit. Won't start constraining ideas until 6 pm tonight." (project chat, 12:21 PT) | Law |
| D19 | 12/17 | No acquisition architecture is selected. Parallel threads investigate possibilities. The project lead's hypothesis: a few mobile scanners working from the envelope, ideally drones, with registration solved. | "I really doubt fixed laser scanners end up being part of the plan, my hypothesis is that with an object envelope, a few mobile scanners would be better. My hope is that we can use drones and figure out how to register scans." and "no, I want threads for investigating possibilities" (project chat, 12:21 PT) | Law |
| D20 | 12/17 | Hosting: Cloudflare preferred; agents choose another host if it is unsuitable. | "Whatever. I already use CF for other projects, but if unsuitable figure it out" (project chat, 12:21 PT) | Law |
| D21 | 12/17 | Submit from a separate clean public repo built by a script. | "yes" to "Should we submit from a separate, clean public repo built by a script?" (project chat, 12:21 PT) | Law |
| D22 | 12/17 | Don't ask GMR about the 3 mm versus 100 mm threshold. Report both. | "nah" to "Should we ask GMR whether coverage is scored at 3 mm or 100 mm?" (project chat, 12:21 PT) | Law |
| D23 | 12/17 | UI panels are fixed, not draggable: they float on the canvas, anchored to its top outer edges, and expand to fit their content. A fixed width is acceptable where it saves design iteration. | "yes fixed, floating on canvas but anchored to top outer edges, expand to fit content. Fixed width is fine if it saves us design iteration trouble (wrapping etc)." to "did you ask Codex for fixed panels instead of draggable ones?" (project chat, 12:58 PT) | Law |
| D25 | 12/17 | Truth is visible for evaluation. For the Envelope milestone, pick any test object and evaluate camera coverage of the model and envelope performance with truth shown in the UI. System's test-time inputs stay truth-free (GMR rule). | "Our rule against not having truth data on our test objects isn't correct, endstate for current milestone is to pick any object and evaluate model coverage and envelope performance" (project chat, 13:54 PT) | Law |
| D26 | 12/17 | Rename the backend lab server package `src/hangar/ui/` to `src/hangar/lab/`, so it isn't confused with the browser client in `ui/`. | "Rename to hangar.lab" to "Rename the backend's src/hangar/ui/ to src/hangar/lab/ so it isn't confused with ui/?" (decision card, 14:49 PT) | Law |
| D24 | 12/17 | UI design rules: data earns its prominence, and cards are used only where they are the best presentation. In data rows the value is the visual anchor, with value and unit in aligned subcolumns. Sources and info are icons (link-out or tooltip), not text labels. Enforced by ux-review UX14–UX16. | "make it a design rule that data has to earn its prominence, cards are okay only if best presentation mode"; "The actual data column needs prominance/finality on each row … I'd like subcolumns aligned for value and unit maybe"; "Remove labels, convert to icons for either link out or info/tooltip" (selection-panel mockup comments, 13:13–13:15 PT) | Law |
| D27 | 12/17 | The submission carries one ground robot and one drone, justified by real-world versatility beyond the spec (the business is more than one job), not by score alone. Platform threads narrow each to one or two commercial configurations. | "I think I might want my submission to have a ground robot and a drone. May be suboptimal, but it's justifiable from realworld. Business isn't just one job, I want to demo the mindset that I'm building for non-spec values." (project chat, 16:39 PT) | Law |
| D28 | 12/17 | The 500-line Python file guideline is advisory. | "500 is a soft limit, change the doc" (project chat, 2026-12-17) | Law |
| D29 | 12/17 | Delete the held legacy fixed-station code (`cli.py`, `contracts.py`, `geometry.py`, `recon/`, `evaluation/`, `sim/{fixed,scene,fixtures}.py`, their tests): every active dependent is ported (WP6). Lifts the D13 hold. | "Delete it" to "Delete the held legacy fixed-station code now that nothing active uses it?" (decision card, 17:35 PT) | Law |
| D30 | 12/17 | The drone carries onboard obstacle avoidance for things the envelope does not show, such as guy wires and antennas: a sensor with a stated range and minimum detectable diameter, in the catalog, the Sim and the planner. | "I'd like, I think, our drone platform to have obstacle avoidance, to avoid the collisions with things that don't show up in the envelope, like guy wires or antennas." (voice call, relayed verbatim, 17:31 PT) | Law |
| D31 | 12/17 | When registration or scanning methods are compared, feature-rich test objects (machines, rovers, structures) weigh more than large smooth ones; each is reported separately. | "Considering that real world applications for this large volume, high resolution scanning project would really, I think, unlikely be for large smooth objects. Comma, that seems wasteful. Comma, I'm betting our objects have more features to them." (voice call, relayed verbatim, 17:30 PT) | Preference |
| D32 | 12/17 | The ground robot is Boston Dynamics Spot. | "Spot." to "Spot or Husky for the ground robot?" (project thread, 18:15 PT) | Law |
| D33 | 12/17 | No drone tether: a tether is unacceptable for collision avoidance. Planning should shrink what the drone has to cover, and design and tuning may index off objects other than the 787, so the 787's large aerial share doesn't drive the system. | "I think the tether kills it on collision avoidance. Why can't planning reduce need for drone? I'd also be fine with indexing off a non-787 to reduce ridiculous need for such aerial coverage." (project thread, 18:15 PT) | Law |
| D34 | 12/17 | Track the drone with the fixed cameras only; add total stations only if the smooth-surface registration test loses accuracy. | "agreed" to "Track the drone with only the fixed cameras, or add total stations? … cameras only, and add total stations if the smooth-surface test loses accuracy" (project thread, 18:15 PT) | Law |
| D35 | 12/17 | The drone's onboard cameras may be used for its positioning, for planning and for scanning decisions. This settles D34: "cameras only" includes the drone's own cameras (still no total stations by default). | "Drone cams: yes! Happy to use photos to help with positioning AND planning AND scanning considerations." (project thread, 19:25 PT), answering whether D34 allows the drone's own navigation camera | Law |
| D36 | 12/17 | Design and benchmark against ground-friendly real-world objects (machines, vehicles, structures). The 787 is a stress case, reported separately, and does not size the system. Extends D33. | "Again, you're benchmarking a 787 whereas I think it's a bit of a red herring, I expect realworld targets to be much more ground-friendly. That's the design decision anyway." (project chat, 19:32 PT) | Law |
| D37 | 12/17 | Every robot ends its job at a home in the SE corner, and its battery budget includes the trip home. | "All bots need to budget for return to home (SE corner)" (project chat, 18:58 PT) | Law |
| D38 | 12/17 | No automatic battery-swap dock for the drone; spend on endurance (airframe and batteries) instead. | "What do the rules say? I don't want to buy a finicky dock, but I'll buy high endurance drone/battery" (project chat, 19:03 PT) | Law |
| D39 | 12/17 | The drone's battery sets the stop point for the whole scan; Spot works near the envelope, and catwalk stops only if they add value while the drone still flies. | "The point of spot is to get close to the envelope, I don't want to plan on catwalk unless it adds value while drones need to run. I imagine our stop point for all is drone batteries." (project chat, 18:57 PT) | Preference |
| D40 | 12/18 | Rename the first UI stage from Scene to **Setup** and reconsider its contents as a general deployment playbook ([proposal](../agents/plan/deployment-playbook.md)). | "Deployment playbook in general. Let's rename "Scene" to "Setup" and reconsider what that might include." (project chat, 12/18 09:42 PT) | Law |
| D41 | 12/18 | Mobile views are optional. | "Record rule that mobile views are not necessary." (project chat, 12/18 12:19 PT) | Law |
