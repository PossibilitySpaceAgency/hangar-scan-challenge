# How a scan works

One page for a reader who has never seen this repo. It follows one object from "something was parked in the hangar" to "here is the PLY", and links the code for each step. Numbers come from [engineering](engineering.md#ground--drone-stage--2026-12-17); the spec and decisions are in [design](design.md).

**The hardware** (assembly `ground-drone`, 15 of 20 sensors, about $458k):

| Role | Product | Count |
|---|---|---|
| Find the object | Fixed cameras: 4 Axis Q1809-LE low in the corners, 4 LUCID TRT245S on the roof | 8 |
| Scan near the floor, under and around | Boston Dynamics Spot carrying a RIEGL VZ-600i laser scanner | 1 |
| Scan tops and high sides | Ascent Spirit drone carrying a Photoneo MotionCam-3D L structured-light scanner, a navigation camera and a LightWare SF45/B obstacle lidar | 2 |
| Common frame | Surveyed wall targets that every vehicle resects on | — |

No total station, no tether, no drone dock (D34, D33, D38).

## The firewall

Three parts never mix. **Sim** is the only code that reads the object's mesh: it renders camera frames, scanner returns and vehicle motion with derated commercial specs. **System** is the code under test: it gets the hangar map, the installation file and Sim's measurements, nothing else. **Judge** scores System's PLY against the mesh afterwards. Import contracts in `pyproject.toml` fail the build if System can reach Sim or Judge, and System runs in its own process (`python -I -m hangar.pipeline.system_side`) in a folder that holds no truth. That is separation by process and import rules, not an OS sandbox; code review is how a reader confirms System never opens truth.

## The five steps

**1. Find it (fixed cameras → envelope).** Sim renders each camera before and after the object arrives; System turns the change masks into silhouettes and carves a 0.5 m grid into *ruled out*, *candidate* and *unresolved* space. Unresolved means "no camera could prove it empty", so it stays keep-out. On every non-thin test object 100 % of the true surface lands inside candidate or unresolved space, and the empty hangar gives no false positives. Code: [sim.cameras](../src/hangar/sim/cameras/README.md), [system.envelope](../src/hangar/system/envelope/README.md).

**2. Plan (envelope → scan targets → two plans).** The envelope's boundary becomes scan targets: patches with a facing direction, an area and a reach hint (under, ground, elevated, overhead). Spot's planner picks floor stations that clear the envelope and greedily covers the targets it can see densely; whatever Spot's plan leaves (its *residual*) goes to the drones, which only fly in space the cameras ruled out, never under the object. The planner sends one or two drones depending on the residual (at least one always flies), and every plan fits one drone battery with a 21.3 % reserve, about 30 minutes including the flight home to the SE pads (D37, D39). Code: [system.scan_targets](../src/hangar/system/scan_targets/README.md), [system.ground](../src/hangar/system/ground/README.md), [system.experiments.aerial](../src/hangar/system/experiments/aerial/README.md).

**3. Scan (both robots at once).** Sim drives Spot to each station, where the VZ-600i scans only the window covering that station's targets (5–20 s plus about 70 s of setup per stop, a datasheet-derived model, so Spot fits 9–19 stops instead of a handful of full domes). The drones fly their captures with the scanner fixed 45° down, yawing to aim. Sim logs any contact along the swept paths as a collision; the drones brake and skip a capture when their obstacle sensor sees something the plan missed (D30). Code: [system.acquire](../src/hangar/system/acquire/README.md), [sim.platforms](../src/hangar/sim/platforms/README.md), [sim.ground](../src/hangar/sim/ground/README.md), [sim.experiments.drone](../src/hangar/sim/experiments/drone/README.md).

**4. Locate every scan (no pose comes from Sim).** Spot's scanner finds the wall targets in its own scan and resects its pose: 0.3–0.8 mm per station. Each drone's navigation camera resects on the same targets at every hover, overlap ICP refines it, and anchor terms pull it onto Spot's cloud where they overlap. Onboard odometry is never trusted as an anchor. Code: [system.localization](../src/hangar/system/localization/README.md), [system.ground](../src/hangar/system/ground/README.md).

**5. Merge and score.** Each scan is transformed by its estimated pose, cropped to the envelope plus a margin (which removes floor, walls and hangar structure without reading truth), and merged on a voxel grid with inverse-variance weights. Every point is a simulated measurement that keeps its vehicle, sensor and scan; nothing is meshed or interpolated. Judge then samples the true surface and reports coverage at 3 mm and 100 mm, RMS distance and per-component losses. Code: [system.fusion](../src/hangar/system/fusion/README.md), [judge.cloud](../src/hangar/judge/cloud/README.md).

## What it scores

Scan code frozen at c436e50 (air compressor rerun at aa64f33 with the one-drone floor), placement a, seed 7, own Judge with 200,000 samples; 0 contacts in every run. A summary of the 15-object suite (full table and the held-out placements in the [README](../README.md#results)):

| Object | 3 mm | 100 mm | Time |
|---|---|---|---|
| Marine propeller | 91.6 % | 97.9 % | 24.3 min |
| Portable air compressor | 77.7 % | 99.5 % | 10.5 min |
| ABB IRB 6700 arm | 71.9 % | 97.3 % | 14.4 min |
| Perseverance rover | 69.5 % | 98.0 % | 22.9 min |
| 787 (stress case) | 36.2 % | 86.9 % | 25.9 min |
| Crawler-transporter (known limit) | 7.7 % | 40.4 % | 28.6 min |
| Steel truss bridge (known limit) | 0.8 % | 1.8 % | 23.2 min |

Every row is a full pipeline run of the `ground-drone` stage with estimated poses. The planner sends one or two Spirits depending on what Spot's plan leaves, each on its own battery, with planned holds that keep them at least 2 m apart. The 787 is a stress case, not a design target (D36): finishing its tops would take about 30 drone batteries. Hall-filling objects and thin lattices are known limits. At 3 mm the joint cloud is limited by what the robots see in one battery, not by sensor noise.

## Run it

```sh
uv sync --locked
uv run --locked python -m hangar.pipeline scan --stage ground-drone .local/objects/concave-machine/model.stl --x 10 --y -8 --yaw 30 --out runs/scan/concave-a
```

The run folder holds `public/` (everything System saw and wrote, including `result/cloud.ply`), `private/` (Sim truth), `summary.json` (scores, times, pose errors, contacts) and `motion.json`, which the UI plays back ([ui/README.md](../ui/README.md)).
