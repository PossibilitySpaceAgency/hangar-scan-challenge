---
id: system.aerial
part: system
stage: acquisition
status: experimental
track: explore
owner: codex
inputs: [hangar map, envelope, observations]
outputs: [mission legs, registered poses, cloud]
depends_on: [kernel]
spec: ../../../../../docs/engineering.md#drone-scan-phase-a--2026-12-17
serves: [SCAN, SCAN.PLT.arch, SCAN.PLT.arch.drone]
tests: [tests/test_drone_scan.py]
---
# Drone planning, registration and fusion (experiment)

Up: [hangar](../../../) · Truth side: [sim.drone](../../../sim/experiments/drone/README.md) · Evidence: [engineering § Drone scan](../../../../../docs/engineering.md#drone-scan-phase-a--2026-12-17)

**Purpose.** Turn the pass-1 envelope into a drone mission, then turn Sim's observations into one object PLY in the world frame, with every pose estimated from sensors (Rule 8). Never reads the object or any truth.

**Contract.**
- `survey_legs(box, hangar, airframe)`: lidar stops on two rings 3 m outside the envelope box plus a line over the top.
- `coarse_map(observations, hangar, box)` → foreground lidar points (more than 8 cm off the map, inside the box + 0.5 m) and the origin each was seen from.
- `surface_targets(points, origins, spacing)` → voxel targets with normals facing where they were seen from.
- `capture_legs((targets, normals), Keepout(coarse, hangar, airframe))` → one scan leg per target, ordered greedily, with climb-over routing; returns how many targets had no feasible stance.
- `register(observations, RegParams)` → per-capture `(R, c)` and a report. `RegParams.fixes` picks `ts`, `cameras` or none; `icp` adds overlap terms.
- `fuse(points, sensor_ids, hangar, box)` → crop, drop points within 8 mm of the map (floor), one point per 1.5 mm voxel. `write_ply` writes binary x, y, z float and a uchar sensor tag, like the sample `scan.ply`.

**Behavior.**
- **Stance.** Scanner at 0.653 m along the target normal, airframe 0.55 m further back. If the airframe would sit below 0.9 m, within 0.9 m of sensed surface or the map, the view tilts outward by 25°, 50° or 70° (incidence ≤ 65°). Else the target is dropped and counted.
- **Registration.** One Gauss-Newton problem over all captures: a weak prior on the onboard pose (gauge), roll/pitch from gravity, odometry between consecutive captures, tracker position fixes, the nav camera's attitude fix when reported (`RegParams.attitude`, AC-3), and point-to-plane residuals between captures whose footprints overlap (Huber, σ 2 mm, gate 50 → 4 mm over six passes; [accuracy study](../../../../../agents/research/accuracy/README.md)). Block-sparse normal equations solved by preconditioned conjugate gradients.

- **Overhead role** (`Airframe(role="overhead")`, the ground + drone split, D27). Takes only targets whose sensed normal has z ≥ 0.25 or that sit above 5 m; a stance must be above its target with a clear column of sky up to the transit height; transits go straight when the sensed map allows it with margin, else up, across above everything sensed, and down, and a stop with no clear crossing within 12 m is skipped (never flown blind). The first leg enters from the transit height. Never flies under the object.
- **Transit height and hall.** `transit_height()` is 18.5 m (under the crane hook and girders) unless the envelope box is taller; then it rises to 2 m over the box, capped under the lowest hangar structure above the box. `in_hall()` keeps every survey stop and stance inside the hangar (rays along ±x, ±y, +z all meet the map). The survey ring opens at a wall gap (an object against a wall) instead of closing across the box, and the lawnmower over the top is skipped when it can't clear the envelope.
- **Battery budget.** `budget_cut()` keeps legs in tour order while the elapsed time plus the flight home to the SE home (D37) at transit height fits one pack (D38).
- **Tour start.** `capture_legs(..., start=p)` starts the nearest-neighbour tour at the stance nearest `p` instead of the lowest one, so drones in a fleet can all sweep their strips the same way.
- **Obstacle avoidance (D30), replanning not built.** The Sim brakes and holds (see the drone README); the replanning below is still the spec. The planner only knows what the lidar survey and the envelope sensed, so thin things (guy wires, antennas, cables) are invisible to it. Requirement (written for the Matrice 400; the Spirit needs an add-on sensor for wires): the airframe's onboard avoidance (DJI Matrice 400: rotating lidar + mmWave radar, 12 mm wire at 36 m, vendor) brakes and holds when it senses an obstacle inside the stopping envelope; the planner then marks that leg blocked, inflates the sensed obstacle by the airframe radius plus margin into the keep-out map, and replans the leg (up-across-down first, else drops the target and reports it). Acceptance: on `mast-guyed`, a planned leg that crosses a guy wire is stopped and replanned with 0 Sim contacts.

**Acceptance check.** `tests/test_drone_scan.py` (see sim.drone); the measured suite is in [engineering § Drone scan](../../../../../docs/engineering.md#drone-scan-phase-a--2026-12-17).

**Limits.**
- Plans only around the envelope's candidate box; unresolved space is ignored.
- One view per target and no recovery pass: gaps the first pass leaves stay gaps.
- Straight-line routing with a climb-over; it can climb through an overhang, which Sim then logs.
- Tracker fixes assume the prism sits at the scanner origin. Shared types (`Observation`, `PoseEstimate`) are plain dicts and arrays until the gate promotes one version into `artifacts`.
