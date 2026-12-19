# Independent review of Codex's route and fleet planning (12/18)

Reviewer: Claude (thread "Review Codex planner and drone-count tradeoff"), at Corey's request, read-only on planner code.
Code reviewed: 645f022, 6c545a5, 4f872d8, 6f01e10 on main 6dfe87e. Conventions, not law. Every number below is our own Sim and Judge, so it says little about an unseen placement.

## Verdict

**Update 12:15 PT.** While this review ran, Codex made the trial keys the default at f57f90d (merged a74455f, Corey approved after the five cases cleared c72d0dd at 3 mm). That gate compares 3 mm against c72d0dd. It does not compare last-return time against the default it replaced. Below, "previous default" is the 6dfe87e config ([prev-default.json](review-cfg/prev-default.json)). Reruns of the new default (rover with 1 and 2 drones, 787 new vs previous) are queued in Claude's container.

1. **On the rover, the new default is slower for no coverage gain.** The previous default reached 69.15 % with the last robot home at 952 s. Codex's trial, which the new default chooses on the rover (one drone, compact Spot), reached 69.23 % at 1,375 s and RMS 2.41 vs 1.75 mm. The two coverage intervals overlap. Codex measured 69.30 % at 1,375.4 s with the final settings. Either the second aircraft has to work under compact (item 3), or `size_fleet` has to compare finish times (item 2). Until then the rover pays 7.1 min.
2. **`size_fleet` optimises the wrong thing.** It keeps one aircraft whenever the estimated work fits one pack. With both Spirits already bought, the question is when the last robot gets home. Holding Spot's plan fixed, the second Spirit gave **+2.2 pp at 3 mm and 9.4 min sooner** on the previous default's Spot plan (69.15 % at 952 s vs 66.95 % at 1,518 s).
3. **On a small object the second Spirit is fragile, and that is the bug to fix.** Strips are split in space, and they overlap on a 6.5 × 7 m box. In both of our two-drone runs with compact Spot, Spirit 2 lost 190–200 captures to separation drops and flew 0 and 17 captures. Codex's own repeat dropped 188 legs. Fix the split; don't park the aircraft.
4. **Compact Spot helps the ground share, not the union.** Ground-alone 3 mm rose from 49.4 to 56.4 %, but the drones re-cover the same tops and sides. The 1.5 mm saturation asks for about twice the density the 3 mm test needs (see § Farther views). Doubling ground points also raises point-weighted RMS.
5. **787: the new default is a clear gain, not a regression.** At the same revision (34a5bf5) it reached 36.02 % (95 % CI 35.81–36.23) with the last robot home at 1,577 s. The previous default reached 30.27 % (30.07–30.47) at 1,786 s. Both runs flew two drones with 0 contacts. Spot does the work: 10 stops in 19.4 min reach 33.7 % alone, against 16 stops in 29.7 min for 27.7 %. The drones add only 2.2–2.6 pp. The previous default's 36.0 % at c72d0dd no longer reproduces on current code, so judge it against the same-revision pair.

**Bottom line.** Keep the new default. It gains 5.8 pp and 3.5 min on the 787, and Codex's table shows gains on small, mast and rocket against c72d0dd. Fix its one measured loss, the rover-class time, by making the second Spirit work on small boxes (recommendation 2). Don't revert compact.

## What the live assembly enables

As reviewed, at 6dfe87e. Since f57f90d the new default turns on compact, size_fleet, low_transit, stagger_strips, first_views_if_sampled (10 stops, 60 s penalty), the 0.45 support disk with 12 extra stations, reserve_pads, over_sparse_supports, separation 2.5 m and reserve 0.213.

| Option | Live | Note |
|---|---|---|
| Stage classes `coordinated.GroundStage` / `SystemStage` | **yes** | Wrappers are live. With their keys off they reproduce the reference (rover 952.3 s, same as Codex's 5280ea9 row). |
| `ground.fleet.auto`, `ground.fill: "solo"` | **yes** | 505cb08 |
| `ground.compact`, `ground.size_fleet`, `drone.low_transit` | no | the 6c545a5 trial |
| `first_views_if_sampled`, `support_radius_fraction`, `sparse_margin_fraction`, `reserve_pads`, `over_sparse_supports`, `stagger_strips` | no | |
| `SystemStage.plan` writes `return_height_m`; Sim flies it | **yes**, no-op | equals `rth_z_m` 18.5 unless low_transit |
| Sky column checked against the hangar map (4f872d8, `aerial/plan._sky`) | **yes**, unconditional | safety fix (catwalk clip); no five-case gate recorded |
| Replay corners timed by acceleration profile (4f872d8) | **yes**, unconditional | changes logged tracks and so Sim contact checks, not plans |

## Claims checked

| Codex claim | Check | Result |
|---|---|---|
| Trial: walk 161.6 → 108.1 m, median range 8.09 → 5.38 m | eval_paths on rerun | holds: 165.5 → 111.7 m, 8.11 → 5.42 m |
| Ground-contributed 3 mm 52.66 → 57.34 % | eval_paths ground alone | holds in direction: 49.4 → 56.4 % (different samples) |
| Combined 68.91 → 69.50 % | Judge, 200k samples | 69.15 → 69.23 %. **No measurable gain:** intervals [68.95, 69.35] and [69.02, 69.43] overlap |
| 15.9 → 22.9 min, cannot separate fleet from Spot policy | fixed-Spot pairs below | separated now: aircraft count drives time; compact Spot changes nothing in the union with two working aircraft |
| "Fleet planner can select zero, one or two drones" | code | true only with `size_fleet`; live `fleet.py` picks 0 or the configured 2 |
| One-pack estimate is a feasibility heuristic | `size_fleet` on the rover envelope | estimate 1,720.9 s vs usable 1,824 s → one drone. Flown: 1,373 s. Spot was home at 913 s, so the choice made the drone the critical path by 461 s |
| "It still permits distant views that add coverage" | code | yes, but the fleet probe (`fleet.choose`) runs before `compact` is applied, so the fleet decision and `drone_need_m2` come from the non-compact Spot plan |

## Measured: rover (concave-machine), placement a, seed 7, 200,000 Judge samples

Runs at 6dfe87e in Claude's cloud container, one at a time; the two "new default" rows at a134778 (f57f90d config, with 4bb2940's survey sync). The new default reproduces trial-d1 exactly, and its forced two-drone run reproduces Codex's repeat (66.914 %, 188 dropped legs): `stagger_strips` and 2.5 m separation do not save Spirit 2. Configs: [review-cfg/](review-cfg/). "Same Spot plan" was checked by diffing `ground/plan-0.json` stations.

| Run | Spot policy | Drones | 3 mm % (95 % CI) | 100 mm % | RMS mm | Spot home s | Last drone home s | **Last return s** | Spirit 2 captures dropped | Contacts |
|---|---|---|---|---|---|---|---|---|---|---|
| live | default | 2, high transit | **69.15** (68.95–69.35) | 98.57 | 1.75 | 797 | 950 | **952** | 38 | 0 |
| live-d1 | default | 1 forced | 66.95 (66.7–67.2) | 98.1 | 2.05 | 797 | 1,516 | 1,518 | – | 0 |
| trial-d1 (= Codex trial) | compact | 1 (size_fleet) | 69.23 (69.02–69.43) | 98.1 | 2.41 | 913 | 1,373 | 1,375 | – | 0 |
| trial-d2 | compact | 2, low transit | 66.87 (66.66–67.08) | 98.3 | 2.31 | 913 | 737 | 915 | **190 of 190** | 0 |
| compact-d2 | compact | 2, high transit | 67.14 (66.93–67.34) | 98.3 | 2.31 | 913 | 839 | 915 | **200** | 0 |
| trial-d0 | compact + fill | 0 forced | 56.92 (56.7–57.1) | 97.07 | 3.10 | 915 | – | 917 | – | 0 |
| **new default** (a134778) | compact | 1 (size_fleet) | 69.23 (69.02–69.43) | 98.1 | 2.41 | 913 | 1,373 | **1,375** | – | 0 |
| new default, 2 forced (stagger, 2.5 m) | compact | 2, low transit | 66.93 (66.72–67.14) | 98.3 | 2.32 | 913 | 748 | 915 | **188** | 0 |

Coverage over the mission ([curve.py](review-cfg/curve.py): each fused point is stamped with the end of its capture; 50k samples; a voxel both robots hit keeps one robot's stamp):

| Run | 5 min | 10 min | 15 min | 20 min | Time to 65 % | Time to 68 % |
|---|---|---|---|---|---|---|
| live (2 drones) | 42.9 | 63.8 | 69.3 | 69.3 | **622 s** | **717 s** |
| live-d1 | 25.2 | 56.2 | 62.0 | 64.5 | 1,209 s | not reached |
| trial-d1 | 28.4 | 53.0 | 65.7 | 69.1 | 840 s | 1,103 s |
| trial-d2 | 38.3 | 61.3 | 66.7 | 66.7 | 762 s | not reached |
| trial-d0 | 29.1 | 46.5 | 57.0 | 57.0 | not reached | not reached |
| new default | 28.4 | 53.0 | 65.7 | 69.1 | 840 s | 1,103 s |
| new default, 2 forced | 38.5 | 61.2 | 66.8 | 66.8 | 762 s | not reached |

What this measures:

- **The second aircraft is a time lever at equal captures.** Live with two drones flew 418 captures (236 + 182) and trial-d1 flew 422, at nearly equal coverage. One aircraft needs the whole sortie for the same work. The ladder densifies until a pack is full, so a single drone runs long whatever Spot does.
- **The single drone's tail is nearly worthless.** trial-d1 reached 99 % of its final coverage at 1,106 s and flew to 1,373 s. live-d1 reached 95 % at 1,173 s and flew to 1,516 s.
- **Drones add about 12 pp on the rover** (57 % Spot alone vs 69 %). Spot alone stopped at the 20-station cap after 915 s of a 1,797 s box, so `max_stations` binds before time when the drones stay home.
- **Interference is real on small boxes.** The strips overlap in y (live: Spirit 1 y −12.2…−7.3, Spirit 2 −9.1…−5.4) and both start at about 158 s. On the live residual Spirit 2 survived with 136 s of holds. On the compact residual it held 200 s and then dropped almost every capture. The cause in `deconflict.py`/`partition` is not confirmed (see the experiments below).
- **RMS is a point-mix effect.** It is weighted by points. Spot's own points are about 3.1 mm (Spot alone), the MotionCam's about 0.5 mm. Compact Spot keeps 12.0 M ground points instead of 6.7 M, so RMS rises with no change in geometry. It still costs on the accuracy line of the score.

## How to compare 0, 1 and 2 drones

**Objective.** Let T = max(T_Spot, T_drone,k), the time the last robot is home, and C = predicted 3 mm coverage. GMR publishes weights (coverage 30 %, time 20 %) but no conversion. Score as linear on 0–100 % and on 0–T_ref, so 1 min is worth λ = 66.7 / T_ref pp. T_ref = 30 min (our box) gives 2.2 pp/min. T_ref = 120 min (a tripod crew) gives 0.56 pp/min. Report (C, T) and the break-even λ instead of picking one T_ref. Rover, measured: two drones beat one at every λ ≥ 0 on the live plan (+2.2 pp, −9.4 min). Codex's trial vs live: +0.08 pp for +7.1 min, which pays only if λ < 0.011 pp/min (T_ref > 100 h).

**Decide after the lidar survey, on full plans, not before launch on an estimate.** Detail planning plus deconfliction already runs in seconds. Plan n = 1 and n = 2 both, then compare the deconflicted results:

| Term | Where it comes from now | What to change |
|---|---|---|
| Scan windows | Spot `est_s`; drone `capture_s` × captures | already in the plans |
| Repositioning | planner leg-time model with acceleration (Sim now uses the same profile, 4f872d8) | none |
| Interference | `deconflict` holds and **dropped captures** | score the plan *after* deconflict: dropped captures are lost coverage, holds are time |
| Registration overlap | each Spirit has its own ICP chain; anchor targets ≥ 10 % on the shared band | reject n = 2 if a strip falls under a minimum chain (e.g. < 50 captures; compact-d2 flew a 17-capture chain) |
| Battery reserve | 20 % reserve, holds come out of it, 5 % trims | keep. Compare at the same reserve, and count trims as dropped captures |
| Ladder | densest rung that fits a pack | for each n, stop at the rung where finish ≤ max(T_Spot, base-rung finish) unless predicted Δcoverage / Δt beats λ |

Choose n to maximise C − T/λ, with T as a tiebreaker. Keep 0 as now (`fleet.py`, drone-able surface under 1 m²).

**When the second aircraft is worth it.** It is worth flying whenever one aircraft would finish after Spot and the two-drone plan keeps its captures after deconflict. That held on the rover live plan, and in the earlier fleet sims on the mast (one pack flew 502 of 653 planned captures). It is not worth flying when T_drone,1 ≤ T_Spot (time unchanged, only risk added), or when the deconflicted n = 2 plan drops more captures than n = 1 cuts.

## When Spot should accept a farther view

The VZ-600i model is a line scanner at a fixed 0.3 mrad step. Window time scales with azimuth width (about W/r), and spacing is s = 0.3 mm/m × r / √cosθ. The Judge counts a surface sample if any point lies within 3 mm. Spot's points scatter about σ ≈ 3 mm (Spot-alone RMS 3.1 mm), so a sample needs several points within its 3 mm disc, N ≈ π(3 mm)² / s². At normal incidence:

| Range | Spacing | N | P(covered), p = 0.68 per point |
|---|---|---|---|
| 5.4 m | 1.6 mm | 11 | ≈ 1.00 |
| 8.1 m | 2.4 mm | 4.9 | ≈ 0.996 |
| 13 m | 3.9 mm | 1.9 | ≈ 0.88 |

This is an assumption-laden model: independent points, range noise only, no edge effects. It says a view saturates around s ≈ 2.5–2.7 mm, about r ≤ 9 m × √cosθ, not at 1.5 mm (r ≤ 5 m × √cosθ) as in compact. The old 4 mm full-credit rule (r ≤ 13 m × √cosθ) was too lax. So:

- **Accept the farther view** when the face's predicted spacing stays at or under about 2.5 mm, and always for faces the drones will re-cover (up-facing, above head height). There the closer view only duplicates drone points and adds RMS.
- **Go closer only for ground-only faces** (down-facing, low sides: 61 % of the rover's faces), at grazing incidence, or where it removes an occluder. Value a view by its marginal gain on faces nobody else will cover, per second including the walk.
- Fit the saturation from data before tuning it (experiment E3).

## Regressions and risks

- **787 (measured, 34a5bf5, 200k samples).** New default: 36.02 %, 100 mm 86.93 %, RMS 2.12 mm, last return 1,577 s, Spot home 1,163 s, Spirit 2 dropped 0 captures, closest pair 12.9 m. Previous default: 30.27 %, 89.30 %, RMS 3.11 mm, 1,786 s, Spot home 1,784 s. On faces, union 3 mm up/side/down was 10.4/47.8/51.4 % new vs 9.8/34.1/47.6 % previous: the new default gains on sides. The previous default's 100 mm is 2.4 pp higher (wider, farther Spot views). `low_transit` fell back on the 787 (transit 19.75 m), as expected.
- **Edge cases (from the record, not rerun):** Codex's floor trial left near-wall at 51.8 → 48.7 % (rejected, c7d08e4). The edge-case thread owns the plate patch A/B.
- **4f872d8 is live without a five-case gate.** The rover is unchanged (952.3 s, 69.15 %). Mast and 787 under the hangar-map sky check are not rerun.
- **`size_fleet` sits 103 s under the pack on the rover**, so a slightly larger residual flips the decision. A discontinuous rule on a heuristic estimate will swing between placements.
- **Spot with drones home is capped by `max_stations` = 20**, not by time (trial-d0 used 915 of 1,797 s).

## Ranked recommendations, each with a falsifiable test

| # | Change | Expected | Test that would refute it |
|---|---|---|---|
| 1 | Keep the new default (787 +5.8 pp and −3.5 min at the same revision). From now on, gate defaults on (3 mm, last return) against the default they replace, not 3 mm against c72d0dd. That gate would have caught the rover's +7.1 min | no loss | same-revision pairs on the other three original cases: new ≥ previous on 3 mm, or ≤ on last return |
| 2 | Fix Spirit 2's drops on small boxes. Strips split the *targets* at the box midline, but stances stand off about 1 m outward, so on the rover the two stance regions overlap by about 2 m in y (live run: Spirit 1 y −12.2…−7.3, Spirit 2 −9.1…−5.4, midline −8.25). Below a long side of about 2 × (separation + horizontal standoff) ≈ 8.6 m, split by angular sector around the box centre (opposite sides of the object, both sweeping the same way) instead of strips | recover the ~2.3 pp the forced two-drone runs lost; compact + 2 drones near 69–71 % at ~915 s (Codex's pre-sync run reached 71.0 % in 952 s, with a contact) | rover, new default with 2 forced and sector split: Spirit 2 drops < 40 captures, 3 mm ≥ 69.0 %, 0 contacts, closest pair ≥ 2.5 m |
| 3 | Replace `size_fleet` with plan-both-and-compare after the survey, deconflicted, objective C − T/λ | never worse than the better of n = 1 / n = 2 | rover, mast, rocket: the choice must match the better of the forced runs |
| 4 | Stop the drone ladder at Spot's finish unless the rung's predicted gain per second beats λ | single-drone tails cut by 4–8 min for < 1 pp | trial-d1 with the stop: last return ≤ 1,120 s and 3 mm ≥ 68.5 % |
| 5 | Saturate Spot's view quality at ~2.5 mm, not 1.5 mm, and weight ground-only faces | most of compact's ground gain without its extra mirror time | E3 calibration below, then the rover with the new saturation: ground-alone ≥ 54 % with Spot home ≤ 840 s |
| 6 | Raise `max_stations` when the drones stay home | Spot-only objects use their box | small part a Spot-only: 3 mm rises with stations > 20 inside 1,797 s |

**E3 (calibration, Evaluation side).** From existing ground-only runs, bin sampled surface by predicted spacing s/√cosθ and measure 3 mm hit rate per bin. The model predicts > 99 % below 2.5 mm, falling to about 88 % at 3.9 mm. If the measured knee sits at 1.5 mm, compact's saturation was right and recommendation 5 is wrong.

**Diagnose the Spirit 2 drops first.** The stance-overlap explanation in item 2 is inferred from capture positions, not traced. Log the first scan leg in `deconflict._place` that returns no legs for the forced two-drone new-default run. If Spirit 1 is within 2.5 m of that stance at its planned time, the overlap explanation holds. If the conflict is with the detour lane after a drop, it is a different bug.

## Reproduce

```
.venv/bin/python tools/run_scan.py .local/objects/concave-machine/model.stl --x 10 --y -8 --yaw 30 \
  --stage ground-drone --seed 7 --samples 200000 --stage-config agents/research/path-eval/review-cfg/<cfg>.json --out runs/review/<id>
.venv/bin/python agents/research/path-eval/review-cfg/curve.py runs/review/<id>
.venv/bin/python tools/eval_paths.py runs/review/<id> --samples 50000
```

Retention keeps one PLY under `runs/` (`runs/retention.rotate`). Copy or move each cloud out before the next run, or the curve and per-platform checks lose it (the trial-d1 and trial-d2 per-platform numbers above come from runs scored before rotation).
