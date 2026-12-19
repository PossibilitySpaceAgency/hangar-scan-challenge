# Exact window minimum (E-9): the real cause of stray floor candidates (2026-12-18)

Up: [unresolved](../README.md)

`carve.camera_evidence` read each cell's minimum map range from a power-of-two pyramid at the smallest level that covers the window in at most 2 × 2 blocks. That footprint can be nearly 4× the window. For a floor cell, the wider footprint takes in floor nearer than the cell's near side, so the contradiction fails. Which cells fail follows the block grid, and that produces the stripes. `exact-window-min.patch` takes the exact minimum for windows under 32 px. The rule is unchanged; only the approximation goes.

On small part a (part x 4.82–5.18, y 4.70–5.30, z 0–0.9), 18 candidate cells became 10. All 8 removed cells were floor cells 0.5–1.6 m from the part, with support of 3–4 and 0 contradictions before the patch and 2–3 after. Of the 10 left, 8 are the cells the part occupies; the other 2 sit above it at z 1.0–1.5 and are kept because the test uses the cell's bounding sphere (0.43 m).

Envelope suite (`run_case --all --faults`, then `--all --held-out`): every E-check is the same as on main. 787 a candidate goes from 4,558 to 4,143 m³ and unresolved from 7,895 to 4,986 m³. Mast retained moves from 96.3 to 95.0 %, and mast already failed E3. System time is unchanged.

Joint ground-drone, placement a, 50k samples, run with main b1d9b99 → with the patch:

| Case | 3 mm | Ground s | Contacts |
|---|---|---|---|
| small part | 66.6 → 46.4 % | 1,012 → 262 | 0 → 0 |
| mast | 85.2 → 78.2 % | 1,713 → 692 | 1 → 2 |
| concave | 69.2 → 60.3 % | 1,795 → 430 | 0 → 1 |

Not landed: the planners size their work from the envelope (see `../e8-replan/`). Land after the ground time-box fill from the "Fix scan path planning and robot choice" thread is on main and these three hold.

With the planner's time-box fill (`--stage-config agents/research/path-eval/ground-drone-fill.json`, main 701e9e5), main → with the patch: small part 73.1 → 63.3 % (Spot 1,731 → 423 s, drone 690 → 200 s), mast 85.3 → 85.2 % (contacts 1 → 2), concave 70.4 → 67.7 % (contacts 0 → 1). Still held: the fill stops early on a tight envelope, and the drone `search_box` is the candidate bbox.

With fill and the 0.8 view-quality cap (`ground-drone-fill-q08.json`, main d49cbc3), without → with the patch (3 mm / 100 mm / RMS mm, contacts):

| Case | Without | With |
|---|---|---|
| small part | 71.7 / 100 / 1.92, none (Spot 1,738 s, drone 690 s) | 67.9 / 100 / 2.35, none (Spot 825 s, drone 200 s) |
| mast | 86.3 / 94.3 / 2.17, none | 83.4 / 92.6 / 1.94; Spot body touches the object at station 16 and drone-1 hits drone-2 three times (228.8, 235.5, 268.5 s, up to 0.56 m). Sim min separation 0.238 m in round 1; plan meta separation shows min_gap_m 0.238 with 1 unresolved conflict and 151 captures dropped |
| concave | 70.4 / 98.5 / 1.88, none | 70.7 / 98.7 / 2.27, none |

Still held. Mast falls under c72d0dd (85.2) and adds contacts, and the small part's drone still shrinks with `search_box`.
