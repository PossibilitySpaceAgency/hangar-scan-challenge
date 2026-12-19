# Hangar Scan Challenge

Robots scan an unknown object parked in an aircraft hangar into one survey-grade point cloud. Everything is simulated: Sim places the object and models every sensor; the system under test never sees the object's file. **Start here:** [How a scan works](docs/how-a-scan-works.md) (one page) · [Engineering evidence](docs/engineering.md) · [Design spec and decisions](docs/design.md) · [Deployment playbook](agents/plan/deployment-playbook.md)

## System

- **Find.** Eight fixed cameras see the object arrive and carve an *envelope*: the space it may occupy.
- **Scan.** One Boston Dynamics Spot with a RIEGL VZ-600i covers the floor, undersides and low sides. One or two Ascent Spirit drones with a Photoneo MotionCam-3D L cover tops and high sides; the planner sends the second drone only when the ground plan leaves enough work. All vehicles scan in parallel and return to the SE pads within one drone battery (about 30 minutes, 21.3 % reserve).
- **Locate.** Every vehicle positions itself on one set of surveyed wall targets, so all scans land in the hangar frame.
- **Output.** One object-only PLY in which every point is a simulated measurement.

Assembly `ground-drone`: 15 of 20 sensors, about $458k ([BOM](config/README.md)).

## Submission deliverables

| Item | Where |
|---|---|
| 1–2, 6. BOM PDF (make, model, price, source, justification) with the system write-up | [ground-drone-bom.pdf](agents/research/writeup/ground-drone-bom.pdf); sources [ground-drone.toml](config/assemblies/ground-drone.toml), [writeup.toml](config/writeup.toml); rebuild with `uv run --locked python tools/bom.py ground-drone` |
| 3. Sensor configuration (FoV, range, resolution, noise, datasheet) | [config/sensor-config.json](config/sensor-config.json) |
| 4. Codebase and local run to the stitched PLY | [Run it](#run-it) |
| 5. Hosted simulation: upload STL, download PLY, 3D replay with models, paths, FoVs and collisions | <https://hangar-scan.corey-doney.workers.dev> (sign in with your GMR email; [how it runs](src/hangar/service/README.md)) |
| Challenge rules, each mapped to the test or file that meets it | [rules.toml](tools/submission/rules.toml), checked by `python tools/submission/rules_audit.py --run` |

## Results

Simulation, placement a, seed 7, our own Judge: coverage within 3 mm and 100 mm of the true surface, and RMS of points within 100 mm. Times include the return to the pads. No run logged a contact.

All rows come from the frozen scan code `c436e50`, except the three marked *one-drone floor*. Those were rerun at `aa64f33`, which adds one rule: at least one drone always flies. Without it, the battery tray's bay floors got no points (32.4 %). Per-run summaries and commands: [joint runs](agents/research/joint-runs/README.md#suite-at-the-freeze-pin-c436e50).

| Object | Drones | 3 mm | 100 mm | RMS | Time | Note |
|---|---:|---:|---:|---:|---:|---|
| Marine propeller | 1 | 91.6 % | 97.9 % | 1.96 mm | 24.3 min | |
| Portable air compressor | 1 | 77.7 % | 99.5 % | 2.78 mm | 10.5 min | one-drone floor |
| Engine inlet ring | 2 | 74.8 % | 85.9 % | 2.77 mm | 16.0 min | |
| ABB IRB 6700 arm | 1 | 71.9 % | 97.3 % | 2.27 mm | 14.4 min | |
| Perseverance rover | 1 | 69.5 % | 98.0 % | 2.40 mm | 22.9 min | |
| Global Hawk UAV | 2 | 68.8 % | 85.7 % | 1.99 mm | 26.7 min | |
| Welded battery tray | 1 | 64.6 % | 99.2 % | 2.92 mm | 13.0 min | one-drone floor |
| Pickup truck cap | 1 | 63.1 % | 100.0 % | 3.15 mm | 15.7 min | one-drone floor |
| Ship hull block | 2 | 42.7 % | 77.6 % | 3.21 mm | 28.0 min | |
| Boeing 787-10 (stress case) | 2 | 36.2 % | 86.9 % | 2.11 mm | 25.9 min | not a design target |
| Process vessel | 2 | 36.1 % | 82.2 % | 2.34 mm | 23.7 min | known limit: one battery reaches about a third |
| Patrol vessel | 2 | 33.9 % | 66.6 % | 2.38 mm | 21.8 min | known limit: one battery reaches about a third |
| Space Shuttle orbiter | 2 | 32.6 % | 71.3 % | 2.86 mm | 19.3 min | known limit: one battery reaches about a third |
| Crawler-transporter | 2 | 7.7 % | 40.4 % | 2.57 mm | 28.6 min | known limit: fills the hall |
| Steel truss bridge | 2 | 0.8 % | 1.8 % | 2.81 mm | 23.2 min | known limit: thin open lattice, cause not yet diagnosed |

**Held-out placement b** (50,000 samples): small part 82.1 % / 100 % (one-drone floor; 75.0 % with no drone), rover 71.1 % / 98.6 %, guyed mast 87.0 % / 96.5 %, no contacts. Placement b was not tuned on, except small-part b, which was opened once. Wires the cameras cannot resolve and floor features the envelope misses remain collision risks.

## Run it

Requires uv and Python 3.12 (uv fetches it). On Linux, install `libegl1` and `libgl1` for Open3D. Run from the repository root.
```sh
uv sync --locked
uv run --locked sh tools/check.sh    # lint, types, import contracts, repo standards, tests
uv run --locked python -m hangar.pipeline scan --stage ground-drone OBJECT.stl --x 10 --y -8 --yaw 30 --out runs/scan/NAME
uv run --locked python -m hangar.pipeline scan --rejudge --out runs/scan/NAME    # re-score a run
uv run --locked python -m hangar.pipeline suite                                   # every public placement
```

- **Inputs.** Test meshes are in `.local/objects/`, with licences in each `SOURCE.md`. The hangar map (`.local/site/assets/Hangar_model.stl`) and the 787 mesh (`.local/objects/b787/`) are supplied by GMR for the challenge.
- **Outputs.** Each run writes `public/` (everything the system saw and wrote, including `result/cloud.ply`), `private/` (simulator truth), `summary.json` and `motion.json`.
- **Scoring and viewing.** `python -m hangar.judge.cloud OBJECT.stl CLOUD.ply` expects an STL already in hangar coordinates; for a placed run, use `--rejudge`. `npm run live --prefix ui` replays runs in 3D ([ui/README.md](ui/README.md)).

## Code map

| Path | Role |
|---|---|
| [Pipeline](src/hangar/pipeline/README.md) | Runs one scan end to end, with the system in an isolated process |
| [Sim](src/hangar/sim/README.md) | The only code that reads the object: cameras, scanners, platforms, faults, collisions |
| [System](src/hangar/system/README.md) | Envelope, scan targets, plans, localization, fusion, from map, installation and measurements only |
| [Judge](src/hangar/judge/README.md) | Scores against truth after the run |
| [Kernel](src/hangar/kernel/README.md), [Artifacts](src/hangar/artifacts/README.md), [Catalog](src/hangar/catalog/README.md), [config](config/README.md), [Design](src/hangar/design/README.md), [Site](src/hangar/site/README.md) | Shared camera model and raycaster; exchanged files; product specs, prices, BOM; camera layout search; hangar map |
| [Service](src/hangar/service/README.md), [deploy](deploy/cloudflare/README.md) | Hosted service and its Cloudflare deployment |
| [UI](ui/README.md), [lab server](src/hangar/lab/README.md) | Browser app and its local API |
| [Tools](tools/README.md), [tests](tests/README.md), [reviewers](review/README.md), [system map](arch/README.md) | Launchers, checks, review agents; module graph generated from the manifests |

## How it was built

One engineer directed Claude and Codex agents working in parallel on `main`. [`agents/`](agents/README.md) holds the coordination ledger (who owned which paths, each handoff with its last passing command), review reports and research. Binding decisions are the quoted rows in [design § Decisions](docs/design.md#decisions). Challenge brief: [gmr-hack-26.vercel.app](https://gmr-hack-26.vercel.app/).
