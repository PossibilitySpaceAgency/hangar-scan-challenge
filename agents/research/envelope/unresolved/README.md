# Unresolved envelope cells: diagnosis and fixes (2026-12-18)

Corey (12/18): "There seems to be in UI envelope issues, obviously not good pixels that'd waste a ton of scan time. Algo? Sim? If we can't figure that out we'd need to add a pre=process during scan to cancel bad regions."

## Cause: the algorithm (carve classification), not the sim or the UI

UI jobs on multiview8c03, placement a, current main (E-1 explain-away is live). The candidate class is fine: 96 % of the 787 candidate volume is within 3 m of the aircraft. The problem is **unresolved**:

| Case | Candidate m³ | Unresolved m³ | Unresolved > 6 m from object |
|---|---|---|---|
| empty hangar | 0 | 9,423 | all |
| 787 | 4,558 | 11,958 | 10,232 |
| concave machine | 28 | 9,480 | 9,413 |
| rocket | 472 | 9,542 | most |
| small part | 2 | 9,442 | most |
| mast | 77 | 9,529 | most |

About 9,400 m³ is unresolved **with nothing in the hangar**. These are static blind cells: the floor skin, a band under the roof, both catwalk decks and around the crane. In those cells the contradiction test in `carve.camera_evidence` fails: it needs the background range across the cell's whole pixel window to lie beyond the cell, and near the floor, walls or interior structure part of that window lands on a nearer surface. The 787 adds about 2,500 m³ of shadow, which is space every camera sees only through the aircraft.

`scan_targets.json` turns all of this into a single gap of 11,620 m³ spanning the whole hangar bbox (`gaps[0]`), so a planner would spend scan time there. The UI draws unresolved as 12 %-opacity points, which reads as haze over the whole hall.

## Fix 1 (System, no scan cost): "seen empty" — landed 12/18 as `CarveParams.seen_empty_views`; measured on main in docs/engineering.md

Mark an unresolved cell ruled out when at least two cameras view it (`views >= 2`) and none sees any change in its window (`support == 0`). An opaque object in the cell would project change pixels into that window from any camera that views it, including when the object itself is in front.

| Case | Unresolved m³ cancelled | Truth cells lost | Judge surface samples in cleared cells |
|---|---|---|---|
| 787 | 4,100 of 11,958 | 0 | 0 of 49,984 |
| concave | 7,881 of 9,480 | 0 | 0 |
| rocket | 7,904 of 9,542 | 0 | 0 |
| small part | 8,118 of 9,442 | 0 | 0 |
| mast (guy wires) | 7,427 of 9,529 | 0 | 0 |

Risk: low-contrast object pixels classified NO_CHANGE. The existing contradiction rule carries the same risk.

## Fix 2 (scan time): two lidar setups first — not built; a planner choice in `system/acquire` (Claude OL)

Evaluation-only line-of-sight estimate using truth occupancy. Rays are stopped by the object only; hangar structure is ignored. Range is 0.6–80 m. Setups are chosen greedily from floor (1 m) and deck (7 m) perimeter positions. This runs after Fix 1.

| Case | 1 setup | 2 setups | Left (all near the object) |
|---|---|---|---|
| 787 | 64 % | 95.6 % | 343 m³ |
| concave | 99.5 % | 100 % | 0 |
| rocket | 95.9 % | 97.9 % | 35 m³ |

Pictures: `b787.png`, `concave-machine.png`, `rocket-stage-wall.png`. Each shows the top view and the side view as now, after Fix 1, and after Fix 2. Diagnostic scripts were scratch and are not committed. The method above is complete enough to rerun.
