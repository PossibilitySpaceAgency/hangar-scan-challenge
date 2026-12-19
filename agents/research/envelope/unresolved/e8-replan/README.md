# E-8 floor-stripe fix vs the joint scan (2026-12-18)

Up: [unresolved](../README.md)

E-8 (`e8-carve.patch`, was cfce21c, reverted in 23b9a53) clears false floor candidates beside objects. On the joint ground-drone scan it cut small part a from 68 % to 46 % at 3 mm.

**Not a soundness bug.** On small part a, E-8 moved 8 cells from candidate to unresolved. All 8 are empty floor cells at z = 0.25 m, 0.49–1.57 m from the part (cell radius 0.43 m). Support was unchanged at 3–4; 4–5 low cameras now contradict them. The candidate region shrank from 3.0 × 2.5 × 1.5 m to 1.0 × 1.0 × 1.5 m around a 0.36 × 0.6 × 0.9 m part.

**Cause: the planners size their work from the envelope.** The ground planner (`system/ground/plan.py`) targets faces of the search cells and stops once no station adds new densely seen faces. The drone survey box is the candidate bbox (`acquire/drone.search_box`). A tight envelope has few faces, so both stop early.

| Run (small part, x 5 y 5, 50k samples) | 3 mm | Ground s | Drone detail s |
|---|---|---|---|
| main (no E-8) | 68.2 % | 1,012 | 269 |
| E-8 | 46.3 % | 260 | 83 |
| E-8 + second-view gain in `_greedy_budget` (`second-view-plan.patch`) | 53.0 % | 413 | 83 |
| main + second-view gain | 69.9 % | 1,770 | 284 |

The false haze was acting as a "look from more sides" prior. **Next (planner owner):** make the ground and drone plans fill the time box from the object's own extent, e.g. pad the search box and target faces by a fixed margin, or add view-angle diversity per face. Re-land E-8 only once the small part holds ≥ 66 % and the mast ≥ 83 % with it.
