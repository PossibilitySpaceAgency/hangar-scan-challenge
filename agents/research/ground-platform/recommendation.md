# Ground platform recommendation (D27) — 2026-12-17 ~18:20 PT

## Current answer (GP v2, 2026-12-17 ~21:30 PT): Spot + RIEGL VZ-600i, one 32 min sortie

Design target is ground-friendly real-world objects; the 787 is a stress case (Corey, 19:32 PT: "you're benchmarking a 787 whereas I think it's a bit of a red herring, I expect realworld targets to be much more ground-friendly. That's the design decision anyway."). Spot alone, floor only, time-boxed to 32 min including the walk back to the SE home, planned in `hangar.system.ground` (`PlanParams.budget_s`, scanner time models `VZ600I_3MM` / `X9_DOME_3MM`), Sim noise per scanner (`VZ600I_NOISE`: 1.5 mm precision, 3 mm accuracy as per-setup bias). Run: `tools/mobile_run.py --case C --arch G1 --access ground --scanner {vz600i,x9-dome} --budget-min 32 --out runs/mobile-v2`. Whole object, 3 / 100 mm:

| Object | VZ-600i: stops, time | VZ-600i 3 / 100 mm (RMS) | X9 full domes: stops | X9 3 / 100 mm (RMS) |
|---|---|---|---|---|
| Small part | 12, 19.9 min | **66.2 / 100 %** (2.5 mm) | 4 | 58.3 / 100 % (0.8 mm) |
| Guyed mast | 15, 31.0 min | **79.9 / 93.9 %** (2.5 mm) | 4 | 65.6 / 93.8 % (1.1 mm) |
| Concave machine | 19, 31.5 min | **53.0 / 97.4 %** (2.3 mm) | 4 | 32.2 / 94.4 % (1.1 mm) |
| Rocket stage by wall | 12, 22.3 min | **46.1 / 79.4 %** (2.4 mm) | 4 | 42.9 / 75.6 % (1.3 mm) |
| 787 (stress case) | 9, 30.8 min | 34.1 / 85.8 % (3.7 mm) | 3 | 19.9 / 59.2 % (1.3 mm) |

Read: the windowed VZ-600i beats X9 domes on every object in the same box, by 3-21 points at 3 mm. Its 3 mm datasheet accuracy (modelled as a per-setup range bias) roughly doubles RMS versus the X9 and costs 3 mm coverage at longer range (787 34 % here vs 45 % with the RTC-class noise used earlier), so the 3 mm advantage is smaller than the stop count suggests. VZ timing is a derived model, not measured.

**Open findings (handed to the overnight lead).**
1. Guyed mast: Spot's body touches the object at station 7, (-20.5, 10.5, 1.15), with 0.9 mm penetration. This is almost certainly a guy wire thinner than the 0.5 m envelope resolution. Station keep-out from candidate cells can't see it. Options: wider floor clearance around candidate cells, or no stations inside the candidate footprint hull for objects with unresolved thin features.
2. Return-path collisions are not swept in Sim (`execute` checks station legs only).
3. Decks (research only, `run_variants.py`): station keep-out is added, but on the rocket stage by the wall the 12 m deck walkway itself passes through the object at (-38.8, 1.2). Deck routing needs a walkway graph with blocked segments. Corey scoped the catwalk to fill-in only, so this is parked.

## Measured (787, placement a, seed 7, `--access ground`, envelope from multiview8c03)

"Ground-owned" = down-facing surface at any height plus side-facing surface below 6 m (56 % of the 787's area). Judge: versioned cloud Judge, 20k area samples. Time: one robot, windowed scans (see risks). The scanner model in all three runs is the shared TLS_3MM proxy (0.3 mrad step, RTC-class noise), not an X9-specific model.

| Config | Head | Stations | Ground-owned 3 mm | Ground-owned 100 mm | Whole object 3 mm / 100 mm | RMS | Time | Pose err max | Collisions |
|---|---|---|---|---|---|---|---|---|---|
| **G1 Spot + X9** | 1.0 m | 13 | **76.5 %** | **99.6 %** | 52 / 87 % | 1.44 mm | **27 min** | 0.76 mm | 0 |
| A Husky + X9 post | 1.6 m | 16 | **77.2 %** | **99.7 %** | 55 / 90 % | 1.33 mm | 34 min | 0.67 mm | 0 |
| G2 MiR600 + low mast | 2 / 4 / 6 m | 11 | 49.4 % | 90.6 % | 41 / 90 % | 1.34 mm | 33 min | 0.61 mm | 0 |

By facing at 3 mm: G1 down 75 %, side 74 %; A down 76 %, side 78 %; G2 down 44 %, side 64 %. The drone-owned remainder is in each run's `residual.json`.

Planner-side check against the envelope contract (`score_targets.py`, truth-free, share of `scan_targets.json` patch area seen at scan density): under 21.5 / 20.5 / 11.4 % (G1 / A / G2), ground-owned 18.4 / 20.4 / 14.2 %. Same ranking. The absolute values are low because patches are the loose envelope hull (about 4× the true volume), not the surface.

## Scorecard

| | G1 Spot + X9 | A Husky + X9 post |
|---|---|---|
| Coverage (ground-owned) | 76.5 % @3 mm, 99.6 % @100 mm | 77.2 % @3 mm, 99.7 % @100 mm |
| Time, windowed / full dome | 27 min / ~95 min (13 × 6:08 X9 domes), needs 1 Dock cycle (+50 min) | 34 min / ~115 min, no charge (8 h battery) |
| Cost (USD) | Spot 74.5k (2020 list) + X9 38–50k (Nebraska DOT bid, list) + Dock (quote) ≈ 115–135k + Dock | Husky ~25k (€22.5k) + X9 38–50k + post/integration ≈ 65–80k |
| Risk | X9-on-Spot integration unverified (turnkey kit is X7, finest 4 mm @ 10 m, still ≤2 mm at the 2–5 m ranges under the wing); 90 min battery; scan trigger via FieldLink (closed) unless X9 SDK access | Our own integration (mount, power, trigger); flat floors only |
| Mast stability | none | none |
| Scan-window API | none found for any TLS; full dome assumed in the conservative time | same |
| Real-world flexibility | Stairs, steps, ramps, outdoor, docking autonomy; sold for site scanning today | Wheeled, rugged outdoor base, ROS 2; no stairs |
| Catalog/BOM | All three in catalog and priced (X9 $50.4k list, Dock estimate); filled in `config/assemblies/ground-drone.toml` | All in catalog |

## Open risks and next experiments

1. Spot Dock has no public price; the BOM carries a $15-40k estimate.
2. Confirm an X9 (not X7) Spot payload kit with Trimble, or plan the X7 at its 4 mm @ 10 m setting and re-run with `--step-mrad 0.4`.
3. Full-dome timing in `tools/mobile_run.py` (Phase A next-experiment 1), so the scorecard time is not the windowed best case.
4. Held-out placement b and the concave machine with `--access ground`.
5. The ground-owned 3 mm gap (~24 %) is mostly grazing sides and deep gear bays; test a second low station ring or the Spot Arm (head to 1.8 m, ≤5 kg: too light for a 6 kg X9, so only for a lighter sensor).

## Update 2026-12-17 ~18:50 PT: Spot picked (D32); shrinking the drone's share (D33)

Spot's floor job stays `--access ground`. The new part is that Spot also walks the 6 m and 12 m perimeter catwalk decks (variant D1, `run_variants.py`), head 1.0 m above the deck and behind the 1.1 m guardrail. Union scores come from `union_score.py` (Judge-side; truth is for evaluation only, D25).

| Case | Spot floor (ground) 3 / 100 mm | Spot decks 3 / 100 mm | Floor + decks 3 / 100 mm | Up-facing, floor + decks, 3 / 100 mm |
|---|---|---|---|---|
| 787 | 52.3 / 86.8 % | 14.6 / 78.7 % | **60.7 / 99.97 %** | 30.8 / 100 % |
| concave machine | 46.9 / 96.5 % | 2.0 / 89.4 % | 47.3 / 97.1 % | 41.4 / 99.6 % |
| rocket stage by wall | 47.9 / 77.4 % | 42.4 / 80.3 % | **62.7 / 85.5 %** | 3.1 / 41.4 % |

Other variants on the 787 (all surfaces targeted, no split):
- Floor Spot aimed at everything: 42.8 / 86.0 %, up-facing 7.4 % at 3 mm. Spreading effort to tops from the floor costs underside coverage and gains little.
- Floor Spot on a 1.8 m pole: 53.0 / 89.9 %, up-facing 15.6 % (12 % without). Not worth a pole.
- Decks with a 1.8 m head (clears the rail): 15.2 / 84.4 %, up-facing 20.6 / 99.7 %. The rail costs little.

**Read.** At 100 mm, Spot on the floor plus the decks covers the 787 almost completely (99.97 %), so the drone is only needed for the 3 mm score on up-facing surfaces (about 69 % of them, roughly a quarter of the airframe) and on high sides. On the rocket stage by the wall the decks are the main view (42 % at 3 mm alone). On the concave machine (low, central) the decks add almost nothing. The drone's 3 mm share depends on the object, which supports D33's point that the 787 shouldn't set the system's size.

**Planner gaps found.** (1) The planner's own estimate undercounts what the decks see (3 % of up-facing target faces vs 21 % by the Judge): it tests 4 mm spacing on the loose envelope hull, while long grazing views still land within 3 mm of the true surface. (2) Deck stations ignore keep-out. On the rocket stage by the wall, one 12 m deck station collides with the object. Deck legs are straight lines with stairs untimed, so deck time and collision counts are not meaningful yet. (3) The greedy stop (1 % of targets) left only 5 deck stations on the 787. A denser deck plan should raise the 3 mm tops share.

Residual for the drone (truth-free; floor OR deck dense): `b787-a-spot-floor-deck-residual.json`.

**Next experiments.** Deck keep-out and stair timing in a real deck route; a lower greedy stop for deck stations; held-out placement b; full-dome timing.

**Corey, 18:57 PT:** "The point of spot is to get close to the envelope, I don't want to plan on catwalk unless it adds value while drones need to run. I imagine our stop point for all is drone batteries." So Spot's plan is the floor job (`--access ground`). Deck stations are an optional fill-in, added only while the drone is still flying and only where they add coverage the drone hasn't already got. The whole job ends when the drone's batteries run out. The 787 floor job is 27 min with windowed scans and about 95 min with full domes; the deck numbers above measure what the fill-in could add, not a planned phase.

**Corey, 18:58 PT:** "All bots need to budget for return to home (SE corner)". The ground planner's tour ends at the last station with no return leg. Measured on the 787 Spot floor plan (floor-grid Dijkstra): out 28 m, return 162 m, so return adds about 2.7 min at 1 m/s. Floor job with return: about 30 min windowed, which fits one Spot battery (about 60 min powering a payload). Full domes: about 98 min with one mid-job Dock return. Open: the planner's home is (-36, -32) m. That was the SW corner: the UI axes are +x east, +y north. Home is now (+36, -32), the SE corner (b04a4b1). With home at (+36, -32), out + back is 166 m instead of 190 m, so time barely changes. The return leg belongs in the tour cost and in `_timing` (Codex's path).

**Time box (drone thread, 19:02 PT).** One drone sortie is 32 min including its return home, and the plan uses one sortie. That is the stop point for the whole job. Spot's 787 floor job with return is about 30 min only if the X9 can scan windows. With full 3 mm domes (6:08 each) it is about 98 min, and only about 4 stations fit in 32 min. So the catwalk fill-in gets no time on the 787. The scan-window question (or a coarser full-dome setting where 3 mm isn't needed) now decides Spot's coverage. Next experiment: rank floor stations by coverage per minute under a 32 min budget with full domes, and measure the loss.

**Time-box result (787, 19:25 PT).** Full 3 mm domes in a 32 min box fit 4 stations: 4 × (6:08 scan + 1 min setup) + 4.4 min walk + ~3 min return ≈ 36 min, so slightly over. Spot's ground-owned coverage falls from 76.5 / 99.6 % (13 windowed stations) to 47.0 / 83.8 % at 3 / 100 mm. Coarser domes (8 mm @ 10 m, 1.5 min) don't rescue it: the planner's 4 mm density test rejects most faces at that step, so it keeps 3 stations and reaches 11.6 / 77.0 %. To fix, the density test would have to follow the coverage threshold being chased. Runs: `--max-stations 4` and `--max-stations 10 --step-mrad 0.8` under runs/mobile-tb4 and runs/mobile-tb8. Options: a TLS that scans windows (none found), a second drone sortie (66 min fits about 9 full domes), or accept the 3 mm loss under the wing.

**One sortie, no dock (Corey 19:03 PT: "I don't want to buy a finicky dock, but I'll buy high endurance drone/battery").** Rules only require real battery life and charge time to be modelled and returns to the charger to be shown (rules 3 and 16); they set no time limit. Time-boxed plans (`budget_plan.py`, 32 min including the walk back to the SE home):

| Scan mode | Stops | Used | Spot's share 3 / 100 mm | Whole 787 3 / 100 mm |
|---|---|---|---|---|
| Full 3 mm dome (X9, 6:08) | 3 | 27.0 min | 30.9 / 79.4 % | 19.9 / 59.2 % |
| Window scans (upside, no TLS found) | 15 | 31.8 min | 76.6 / 99.7 % | 52.7 / 88.5 % |

Ranking by coverage per second and by raw coverage picked the same 3 stops; a 4th dome does not fit with the return leg. A higher-endurance drone lengthens the box directly: each extra 7 min buys about one more full dome.

**Scanner swap: RIEGL VZ-600i (19:35 PT).** The hardware thread found an open windowed-scan API (`agents/research/hw-scanner-window.md`). In the same 32 min box, with time from width alone (120 s per 360° at the 3 mm @ 10 m density, plus 10 s start/stop and 60 s setup), Spot fits **9 stops: 68.6 / 99.4 % of its share** (whole 787 44.8 / 85.1 %), against 30.9 / 79.4 % for X9 full domes. The BOM line is now `riegl-vz-600i` (price estimate $90-150k). Caveats: Sim still uses the RTC-class noise model and 0.3 mrad step. The VZ-600i's vertical field is −40° to +65°, which Sim doesn't model, so faces almost straight overhead are optimistic. Window timing is the hardware thread's derived model, not measured. Run: `budget_plan.py b787 vz`.
