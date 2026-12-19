---
id: system.mobile
part: system
stage: planning
status: experimental
track: core
owner: codex
inputs: [envelope, hangar map, scan observations, fiducial survey]
outputs: [scan plan, residual.json, cloud]
depends_on: [system.envelope]
spec: ../../../../docs/design.md#phase-a-explore-until-midnight-pt-thu
serves: [SCAN, SCAN.PLT.arch, SCAN.PLT.arch.ground]
tests: [tests/test_mobile.py]
---
# Ground mobile scanners (G1 and comparison carriers)

Up: [system](../README.md) · Sim side: [sim.mobile](../../sim/ground/README.md) · Runner: `tools/mobile_run.py` · Product research: `agents/research/ground-mobile.md`

**Purpose.** Plan stations for a commercial TLS on a ground carrier from the envelope, localize each station from wall targets, and fuse the scans into one world-frame cloud.

**Question (design § Phase A).** With the envelope from the fixed cameras, how many stations or robots, and how long, does a commercial TLS on a ground carrier need to cover the object, undersides included? What do pose error and registration cost?

**Architectures.** The pipeline runs G1 with an X9 Premium and charges full-dome time. The comparison script uses a Leica RTC700 windowed-scan proxy with RTC360 noise for all carriers, including G1 and G2. Compare the prices against the current catalogue before selecting equipment.

| Id | Carrier (commercial) | Scanner heights | Price, carrier + scanner (USD) |
|---|---|---|---|
| G1 | Boston Dynamics Spot with fixed X9 | 1.0 m | See ground-drone assembly |
| G2 | MiR600 with GEROH SPM 280-8 low mast | 2, 4, 6 m | n/r |
| A | Clearpath Husky A300 with a fixed post | 1.6 m | ~25k + 81k |
| B | MiR600 with a GEROH KVK 10 electric mast (2.5 → 10 m, 50 kg head, 83 kg) | 1.8, 5, 10 m | MiR600 n/r + mast n/r + 81k |
| C | Spidercam-class cable robot, scanner hung inverted (RTC levels inverted) | 14, 18 m | n/r + 81k |
Prices: Husky €22.5k (Generation Robots), RTC700 $80,992 (distributor). n/r = not researched or not published. Details and sources in the research note and `config/`.

**Contract.**
- **Planner residual** (`residual.json`, `hsc.coverage-residual/0-experimental`). Each row gives a world face centre in metres, normal, ground ownership and predicted dense coverage. This is planned visibility. The drone also needs localized measurements to verify coverage.
- **Plan** (`plan.py`). In: the envelope and the map only. Targets are the exposed faces of the *search cells*: survey seeds plus unresolved survey cells within 2 m of one. The base, route and mast use a separate mask from clearance evidence with its own 2 m neighbourhood. Unresolved space far from any candidate is a camera blind spot, not the object. Candidate stations sit on a 2 m floor grid within 25 m of the envelope, at each head height. A station must keep the base (radius + 0.5 m) clear of every low obstacle cell and the raised mast clear of the map (catwalks, crane) and of every obstacle cell; this is how the planner finds the drivable space under a wing. A face is *dense* from a station when it is unblocked (map plus search cells as occluders) and the expected spacing `step·r/√cos` is at most 4 mm. A greedy set cover adds stations by new dense faces until a station adds under 1 % or 20 are used. A nearest-neighbour tour from the charger orders them, with Dijkstra paths on a 0.5 m floor grid. Each station gets the az/el window of the faces it sees, plus 3°. Out: `plan.json` (`hsc.scanplan/0-experimental`), with stations, windows, floor paths and the planner's own coverage estimate.
- **Localise** (`localize.py`, Rule 8). 152 coded target panels on the four walls (every 8 m, at 1.5, 4, 9 and 16 m), surveyed once with a total station (0.5 mm). Per station a weighted Kabsch fit of the fitted target centres gives world_from_scanner. Every fifth target is a check; the fit is rejected beyond 3σ RMS or a 6σ check. No nominal-pose fallback.
- **Fuse** (`fuse.py`). A return is kept when it lies inside the dilated search cells and clear of the map by 8 mm + 0.3 mm/m of range. Out: `cloud.ply` (world metres, per-point station index), `rays.u64`, `report.json`.

**Results** (seed 7, placement a, Judge = the legacy evaluator, deleted under D29, 20k area samples; time is one robot, simulated, with windowed scans):
| Case | Arch | 3 mm | 100 mm | RMS mm | Stations | Time | Pose error max | Collisions |
|---|---|---|---|---|---|---|---|---|
| 787 | A | 56.1 % | 87.9 % | 1.23 | 14 | 27 min | 0.6 mm, 6″ | 0 |
| 787 | B | 76.8 % | 99.4 % | 1.34 | 20 (cap) | 64 min | 0.8 mm, 5″ | 0 |
| 787 | B, cap 30 | 78.9 % | 99.5 % | 1.37 | 23 | 73 min | | 0 |
| 787 | C | 46.2 % | 63.1 % | 1.73 | 12 | 20 min | | 0 |
| 787 | A + B (two robots) | 84.8 % | 99.96 % | 1.30 | 34 | 64 min in parallel | | 0 |
| 787 | A + B + C | 92.1 % | 99.96 % | 1.41 | 46 | 64 min in parallel | | 0 |
| concave machine | A / B / C | 53.3 / 46.7 / 10.7 % | 96.1 / 94.2 / 90.0 % | 1.0–1.9 | 11 / 7 / 7 | 14 / 19 / 8 min | ≤ 0.6 mm | 0 |
| small part | A / B / C | 70.7 / 65.0 / 30.9 % | 100 % | 0.7–1.2 | 7 / 5 / 4 | 9 / 15 / 5 min | ≤ 0.4 mm | 0 |
| empty hangar | A | no candidates, so no stations and 0 points | | | 0 | 0 | | 0 |

**Ground + drone split (D27, `--access ground`).** The planner targets only faces a ground robot owns beside a drone (down-facing, or side-facing below 6 m), keeps only stations reachable from home, and writes `residual.json` (`hsc.coverage-residual/0-experimental`) for the drone planner. 787, ground-owned area at 3 / 100 mm: G1 Spot + X9 at 1.0 m 76.5 / 99.6 % in 27 min; A Husky post 1.6 m 77.2 / 99.7 % in 34 min; G2 MiR600 + low mast 2-6 m 49.4 / 90.6 %. Pick and scorecard: `agents/research/ground-platform/recommendation.md`.

787 at 3 mm by surface facing (up 36 %, side 30 %, down 35 % of area): A 16 / 82 / 75 %, B 79 / 91 / 62 %, C 91 / 46 / 0 %, A+B+C 99 / 97 / 81 %. The low head (A) sees undersides best; the mast (B) gets the tops of the wings and fuselage; the overhead pass (C) gets the crown.

**Time caveat.** Only the RTC360 has a found software trigger (Cyclone 3DR scripting), and it has no scan-window parameter. With full domes at 3 mm (~100 s each) instead of windows, the 787 takes about 42 min (A) and 84 min (B).

**Verdict.** Feasible, and the strongest result so far on the 787: two ground robots (A + B) reach 85 % at 3 mm and 99.96 % at 100 mm in about an hour, with sub-millimetre resected poses and no collisions. Fiducial resection solves registration for any carrier that holds still to scan (0.3–0.8 mm, under 7″). The open risks are not geometry: no TLS has a documented scan-window API, a 10 m mast on a MiR600 has no stability data, and the overhead carrier (C) has no published price or accuracy.

**Next experiments.** (1) Re-run with full-dome timing and the RTC360 trigger path. (2) Drop fiducials to a sparse set and measure pose and RMS degradation. (3) Parallel tour split for k robots instead of the union estimate. (4) Held-out placement b.
**Limits.** Level 2–3: executable with estimated poses, but the sensor model has no mixed pixels, edge effects or reflectance dropout, and the hangar is exactly its STL (real walls differ, which matters only for the fusion band). The coverage figures count hidden internal faces of the meshes. Target noise borrows the P50 target-acquisition spec. RTC700 remote control has no verified public API. Mast tip-over and sway on a mobile base are unmodelled.
