---
id: sim.drone
part: sim
stage: acquisition
status: experimental
track: explore
owner: codex
inputs: [hangar map, object mesh, mission legs]
outputs: [observations, private run data]
depends_on: [kernel]
spec: ../../../../../docs/engineering.md#drone-scan-phase-a--2026-12-17
serves: [SCAN.PLT.arch.drone]
tests: [tests/test_drone_scan.py]
---
# Drone flight and sensors (experiment)

Up: [hangar](../../../) · System side: [system.aerial](../../../system/experiments/aerial/README.md) · Evidence: [engineering § Drone scan](../../../../../docs/engineering.md#drone-scan-phase-a--2026-12-17) · Research notes: `agents/research/drone-scan.md`

**Purpose.** Answer the project lead's hypothesis, "drones carrying commercial scanners over the camera envelope, scans registered without truth poses", with an executable level-3 run: fly the mission System commands, through the real hangar map with the object placed, and report only what real sensors would.

**Contract.** In: hangar vertices and triangles, the placed object mesh (Sim may read it, Rule 7), a seed, and a list of `Leg`s (airframe-centre path, then `scan`, `lidar` or nothing, and a look direction). Out: a `Mission`. `observations` holds one dict per capture, `{kind, sensor, points_local, R_est, c_est, fixes, t_s}`: sensor-local float32 points, the onboard pose estimate of that sensor, and tracker fixes (`ts-a`, `ts-b`, `cameras`). `private` holds true poses, the collision log, time, distance, battery swaps and blocked tracker sightings, for the Judge only.

**Behavior.** The values below are the first experiment's (Matrice 400, total stations, MotionCam-3D M), kept as its record. The shipped `ground-drone` stage loads the `spirit-motioncam-l` config: Ascent Spirit, MotionCam-3D L fixed 45° down, and camera-only position fixes (nav camera on the wall targets plus the fixed cameras), with no total station (D34, D35).

- **Airframe.** DJI Matrice 400 class: 0.65 m collision sphere, scanner on a 0.55 m boom, 1 m/s, 1.5 s per capture, 40 min per battery, 5 min swap (`profiles.py`, every value graded). Flies straight between path points; every 5 cm of path is checked against the map and the object for the airframe sphere and the scanner (0.12 m). Contacts are logged with time, part and penetration, never passed silently (Rule 17).
- **Pose truth.** Hover error σ 5 cm, attitude σ 0.3°. **Onboard estimate**: position random walk 5 mm per √m flown (Elios 3 publishes 0.5 % drift), yaw walk 0.05° per √m, roll and pitch from gravity ±0.05°.
- **Trackers.** Two robotic total stations on the 6 m catwalk corners fix the prism (taken at the scanner origin) to σ 3 mm when the line of sight is clear (raycast through map and object). Fixed-camera LED tracking gives σ 10 mm, assumed always triangulable.
- **Structured light.** Photoneo MotionCam-3D M: 48 × 38° FoV, 0.497–0.939 m, rays every 1.8 mrad (1.2 mm at the 0.653 m sweet spot), returns beyond 70° incidence dropped, range noise 0.3 mm scaled by (r/0.653)², per-capture scale error σ 0.16 %.
- **Lidar.** Livox Mid-360 mounted inverted, 360 × (−52° to +7°), 0.35° steps, σ 2 cm.

**Acceptance check.** `tests/test_drone_scan.py`: observations carry no truth keys; a box scanned in a synthetic hall flies collision-free; tracker plus overlap beats onboard odometry by more than 2× and stays under 4 mm at the footprint.

**Limits.**
- No dynamics, wind, downwash on the object, prop wash or ceiling effect; collision is a sphere test, not the product mesh (Rule 16 needs the URDF).
- The prism-to-scanner lever arm is taken as perfectly calibrated; tracker fixes are at capture instants (no latency or interpolation).
- Camera LED tracking is not ray-checked for occlusion.
- Battery swap is time only: no off-the-shelf indoor dock fits this payload class, and a human swap breaks Rule 10.
- Rays are decimated from the native 1680 × 1200 pixels to bound compute; spacing still stays under 1.5 mm.

**Obstacle avoidance (D30).** Built in the Sim as a brake-and-hold (`DroneSim._avoid`: a profile with avoidance (the Spirit's, `avoid_range_m` set) checks the whole leg, brakes within v²/2a plus latency, skips the capture and reports the sensed point); the thin-wire range model below is still the spec. Sim must model the airframe's avoidance sensor so a thin obstacle the planner never saw is either detected and braked for, or hit and logged. Model: a sensed set = map and object triangles within `detect_range_m(diameter)` of the airframe along its velocity, where wires thinner than the published minimum (12 mm on the M400) get a reduced range (assumption to calibrate; no vendor figure below 12 mm); braking distance = v² / (2 a_brake) + v · latency; on detection, stop and report `blocked` with the obstacle point to System (an observation, not truth). Collisions keep being logged as now.

**Return home.** `DroneSim.return_home()` flies the end-of-job leg at `rth_z_m` (climb, cross, descend), collision-checked, and returns `return_s` and `return_m`; `tools/drone_scan.py` adds them to the mission time and sets `rth_z_m` from the plan's transit height.

**Reusable robot config.** `configs/<name>.toml` holds one drone as the drone-platform thread recommends it (airframe, scanner, nav camera, trackers, power, dock, transit height, planner role). `load_config(name)` returns `DroneSim` keyword arguments and planner settings; a multi-robot sim makes one `DroneSim` per robot and overrides `dock_m`. Values and sources: `agents/research/drone-platform/README.md` § Sim parameter audit.

**Navigation camera.** `NavCamera` (Lucid TRT245S + 8 mm, one sensor): at each hover the airframe yaws to whichever of the four walls shows the most targets (the scanner points on its own gimbal); Sim counts surveyed wall targets in view, facing it and in line of sight, and reports a position fix with σ = 3 · mean range · 0.3 px · IFOV / √n ⊕ 1 mm lever arm, plus the scanner attitude from the same resection (`navcam_R`, σ = 1.5 · 0.3 px · IFOV / √n ⊕ 0.03° mount calibration, `navcam_att_sigma`; AC-3, [accuracy study](../../../../../agents/research/accuracy/README.md)), drawn from a separate RNG stream (assumptions in `profiles.py`), or none below 6 targets.

