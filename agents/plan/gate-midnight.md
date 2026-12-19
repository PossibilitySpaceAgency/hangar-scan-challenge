# Midnight architecture gate, 12/18 00:00 PT

**Status:** Claude overnight lead's gate record (project lead, 12/17 20:56 PT: "can you take charge overnight?"). Not law. Law is only a quoted row in [design.md § Decisions](../../docs/design.md#decisions). The project lead can reverse any line here in the morning; everything below is reversible until M3 (14:30 PT freeze).

## Decision

**Build and submit the `ground-drone` stage**, as the architecture the project lead already set (D27, D32, D36–D38):

- **Discovery:** 8 fixed cameras (multiview8c03) give the envelope. E-7 (seen-empty clearing) and E-6 (ground/air assignment) are on main.
- **Ground:** one Boston Dynamics Spot with a RIEGL VZ-600i scanning windows (ROS 2 scan_pattern), resected on the wall targets, time-boxed to the drone's usable sortie (30 min, walk home to SE included).
- **Air:** two Ascent Spirits (as in the BOM), each with a Photoneo MotionCam-3D L fixed to the body (no gimbal, 45° down), a Livox Mid-360 for the survey, and a Lucid nav camera resecting the wall targets. One pack, no dock, no tether, no total station.
- **Both robots run at once** from home in the SE corner. The drone plans from its own lidar survey plus the ground plan's predicted residual, which is written before Spot moves. The slower robot's return ends the scan.
- **Fusion:** one voxel merge at 1.5 mm with per-point platform, scan and ray provenance.
- **Fallback:** fixed TLS (`--stage fixed-tls`) stays runnable as the backup PLY until M2. It's not the plan.

Run: `tools/run_scan.py OBJECT.stl --x X --y Y --yaw Θ --stage ground-drone --out runs/scan/NAME`.

## Evidence (joint runs, Judge 50k samples, seed 7, placement a)

Commit c72d0dd (drone-to-drone separation), two Spirits (one-Spirit set at 58531aa: concave 66.2 %, small 66.3 %, mast 83.5 %, rocket 57.3 %, 787 35.1 %). Every run is level 3: estimated poses, commercial sensor models and Sim contacts checked.

| Object | 3 mm | 100 mm | RMS mm | Scan time | Ground / drone min | Contacts | Points |
|---|---|---|---|---|---|---|---|
| Concave machine | 69.2 % | 98.6 % | 1.39 | 30.0 min | 29.9 / 17.6 | 0 | 23.0 M |
| Small part | 66.6 % | 100.0 % | 1.69 | 16.9 min | 16.9 / 9.9 | 0 | 1.0 M |
| Guyed mast | 85.2 % | 94.3 % | 2.17 | 28.6 min | 28.5 / 18.0 | 1 (Spot body, guy wire, 0.9 mm) | 15.0 M |
| Rocket stage by the wall | 53.6 % | 82.9 % | 2.27 | 26.9 min | 26.9 / 21.3 | 0 | 63.1 M |
| 787 (stress, D36) | 36.0 % | 86.8 % | 2.17 | 30.3 min | 29.0 / 30.3 | 0 | 69.1 M |

For comparison, Spot alone with X9 full domes on the concave machine reached 45.7 % / 96.4 % in 1.9 h (R5). Spot + Spirit with X9 domes reached 57.9 % in 2.1 h. The VZ-600i windows and the parallel drone account for the gain in time.

Memory and time (performance thread, fd80a14): the 787 joint run peaks at 5.2 GB and takes 684 s wall on 4 cores. The concave machine peaks at 3.6 GB and takes 185 s. Both fit a 12 GB host.

## Why not the alternatives

- **Mast-TLS AMR + drone recovery (the 17:45 PT recommendation):** the project lead picked Spot (D32). On the benchmark set, Spot with VZ-600i windows fits the 30 min sortie.
- **Fixed TLS (E):** 85.2 % / 95.8 % on the 787, but 12 scanners, no mobility and a 13 GB PLY. The project lead doubts fixed scanners (D19). It stays the fallback only.
- **Drone primary:** a full 787 would take ~30 one-pack Spirit sorties (fleet thread). Plain matte surfaces rule out photogrammetry.

## Known limits (the next falsifiable experiments)

1. **3 mm is bound by views, not noise** (accuracy thread, agents/research/accuracy/). Snapping every point to truth only moves the concave machine from 62.2 to 64.7 %. Down-facing surfaces (24 % of the concave machine, the belly at 0.7–1.2 m) need a low ground stance. Next: AC-2 (wider ICP pairs + ground anchors) and AC-3 (nav camera attitude).
2. **Thin wires the cameras can't see.** Spot's body grazes a 7 mm guy wire 0.9 mm deep at mast stance 8 (-21.0, 10.25), next to the wire's floor anchor. The envelope doesn't hold the wire, so no keep-out sees it. Checked 12/18 08:40 PT on ol-joint6/mast-a: the VZ-600i windows of stances 0–4 (10–26 m away, 0.3 mrad step = 3–8 mm spacing) all point at that spot, so the robot's own scanner records the wire before Spot gets there; stance 7 at 2.4 m faces away. Fix (not built, freeze 12:00 PT): plan ground stances in two rounds, far stances first, then keep every near stance and path ≥ body radius + 0.1 m from the returns already measured above 0.1 m. Falsifiable by a mast rerun that keeps the scanner returns and reports 0 contacts with 3 mm no lower than 85.2 %. Until then this is a known contact and is reported as one.
2b. **Camera-blind corners.** A small part 0.4 m from both walls in the NE corner (edge-case thread, 12/18) has 0 camera views, so the envelope has no candidate and nothing is scanned (0 %). A trial that searches every unresolved cell when there is no candidate found it (21.5 % / 100 % at 3/100 mm in 29.4 min), but Spot's floor paths then touched hangar structure twice, because floor paths aren't checked against the map. Not landed: Project lead, 12/18 10:22 PT: "I'd say that's not critical and validates that we're good."
3. **Spot-to-drone contact isn't checked.** The drones stay overhead (overhead role, transit at ≥ 18.5 m), and Spot stays on the floor. Drone-to-drone contact is checked in Sim since c72d0dd and planned holds keep centres 2 m apart; separation is planned, not live, so an avoidance stop can still close the gap (rocket stage: 0.99 m, no contact).
4. **The rocket stage against the wall reaches 82.9 % at 100 mm.** The wall side is unreachable by design.
5. **The return-path collision sweep for Spot isn't in Sim yet.** The ground thread handed it back as an open item.
