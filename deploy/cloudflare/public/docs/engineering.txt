# Engineering evidence

Measured results and the conditions that make them meaningful. All data are synthetic. No fixture is a commercial sensor. Hardware prices are screening estimates. **[Ten-object check, 2026-12-18](../.local/objects/INDEX.md#placement-a-scans).** All 20 poses clear the structure and home positions by at least 3.79 m. Ten fixed TLS and five ground-drone runs on placement a logged zero contacts, each judged on 200,000 samples. The tray yielded 4.17 million mobile points but only 32.49% coverage at 3 mm. Check below the cell dividers before increasing sampling density. **[Five large workpieces](../.local/objects/INDEX.md#large-workpiece-accuracy).** Thirty poses across all fifteen objects clear the hangar and launch points by ≥3.39 m. The orbiter and patrol vessel fixed-station runs used 40 mm target spacing and two million Judge samples apiece. They yielded 6,743,414 to 12,104,407 simulated points each with zero setup contacts. Compare separately from the first ten, which ran at 25 mm. The remaining three have reference geometry checks only.

## Legacy lab digest (2026-12-16 to 12-17)

The pre-rebuild lab (old `viewer/`, `optics`, `silhouette`, `planning`, the hull carve, `tools/*`) was deleted on 2026-12-17 (D13). Its methods are superseded by pass 1, and its raycast kernel had unexplained islands, so treat every number here as provisional. The full write-up, with methods, assumptions and reproduction commands, is at `git show c9d2aa0:docs/engineering.md`; the code is at the same commit. The fixed-station scanner path (`hangar` CLI, `recon/`, `sim/{fixed,scene,fixtures}.py`, `evaluation/`) is kept and still runs.

| Study | Key result | Still useful for |
|---|---|---|
| Raycast backends (M4) | Open3D 0.20 cast 20 M rays in 0.43 s vs EmbreeX 1.45 s; identical hits | Kernel choice; Open3D needs glibc ≥ 2.35 on Linux |
| Offline scorer vs GMR sample | 0.1232 % at 3 mm, 10.80 % at 100 mm (published 0.13 % / 10.9 %), point RMS 3.445 mm | Validates `evaluation/` as a final-cloud Judge seed |
| Four-station scanner baseline (held PLY path) | 787 at 8,192 columns: 4.52 % at 3 mm, 85.72 % at 100 mm, 0.642 mm RMS; empty hangar 0 points; byte-identical replay | First end-to-end PLY fallback |
| Registration observability | Plane 3/6 rank, two faces 5/6, corner 6/6, cylinder 4/6; a 20 mm slide on a plane has zero residual | Registration design |
| Machinery occlusion | Same excavator: 63.9 % sight alone vs 42.8 % surrounded; track zone 53.3 % → 18.2 % | Test-suite design |
| CAD arm and printer, RTC700 model | 4 low + 4 diagonal stations: arm 75.3 % and printer 45.8 % at 3 mm; extra views beat doubling density | Precision station layout |
| Repositionable next-view | Adaptive vs preset over 3 seeds: arm −0.2 to −0.4 pp, printer +1.0 to +1.6 pp at 3 mm | Next-best-view baseline; unknown-cell scoring rewards empty space |
| Fixed panoramas A4 / A3 / Mixed | 787 at 100 mm: 89.2 / 75.6 / 94.9 %; at 3 mm all < 3.5 %; a catwalk cube is missed everywhere | No fixed overview solves 3 mm |
| Silhouette carve, 8 cameras | ≥ 99.9 % surface retained on large cases; 787 candidate 17,213 m³ at 1 m pitch → 4,274 m³ at 250 mm; a 1-pixel global shift makes 126,620 m³ of phantoms until aligned | Why pass 1 needs a pose check |
| Single-camera veto | Letting any one camera's unchanged patch reject a cell drops 787 containment from 99.97 % to 88.0 % | The conservative veto rule in `system.envelope.carve` |
| Coverage optics proof | 8 cameras need ≥ 90° HFOV (91° for the site layout) for 4 views everywhere in the eave box; 6 need 103° but lose vessel recall | Design layout search |
| Twelve cameras (8 perimeter + 4 roof) | Search boundary 98.05 % ≥ 1 view; 787 96.51 % ≥ 1 view, 66.0 % ≥ 3 views | The 8-vs-12 comparison |
| Paper feasibility | A4 (four RIEGL VZ-600i) base $484k; 2 RIEGL + 4 Basler $262k; 3D RMS VZ-600i 3.2–7.0 mm, RTC700 1.6–6.5 mm over 10–40 m; uniform 3 mm pitch over 90° × 105° at 40 m needs ≥ 233 s | Pass 2 architecture selection |
| Close-range structured light (MotionCam-3D model) | Facing ≤ 3 mm recall 90.8 %; 10 ms pose delay at 0.5 m/s with 30° incidence falls to 9.3 % | Pose-timing budget for moving sensors |
| Aerial detail (Elios 3, M400 + MotionCam) | Elios 6 mm σ about a plane; a 10 m² patch needs ≥ 39 MotionCam frames | Aerial option screening |
| Rebuild baseline (legacy kernel) | Vessel 4-view: 99.986 % retained (silhouette) vs 94.139 % (Probe); empty hangar 1-pixel shift 132,728 candidates before alignment, 0 after | Numbers pass 1 should explain |

## Pass 1 envelope, first suite run — 2026-12-17

The first end-to-end run of the rebuilt pass-1 pipeline: `sim.cameras` → `system.envelope.carve` → `judge`, using the from-scratch kernel. Reproduce it with `uv run --locked python tools/run_case.py --all --faults --installation runs/design/provisional/installation.json`. The full suite takes about 2 minutes on 4 CPUs.

**Setup.** All of the following are assumptions.
- **Installation (provisional).** A stand-in until the design study writes `runs/design/recommended`. Eight cameras:
  - 4 low corners at 0.4 m inset and z 2.5 m, aimed at (0, 0, 10);
  - 4 roof drops at (±16, ±14), 1 m below the roof, looking straight down.
- **Optics.** All eight share one assumed model: 5328 × 4608 px at 2.74 µm with an 8 mm lens (85.8° HFOV), no distortion, and no mount design.
- **Sim.** Masks are downsampled 8× (666 × 576). Change is a range change above max(0.05 m, 1 % of range), standing in for appearance change.
- **Carve.** 0.5 m pitch, support ≥ 2, contradiction ≥ 1, crane as parked (x −12).
- **Judge.** 50,000 area-weighted surface samples, seed 7.

**Carve rules.** Two rules were settled by the analytic tests:
- **Exact footprints.** Footprint change and dirty counts use exact summed-area tables. Pyramid lookups inflated footprints by up to 4× and made a 6 × 4 × 3 m box hull 885 m³; exact sums gave 392 m³ (test layout, 1 m pitch).
- **Hall shell is solid.** Floor, walls and roof are solid, so a ray only has to reach a cell's near side there. Before this rule, floor cells could never be ruled out and the box hull spread across the floor. With it, the empty hall at 1 m goes from 89 % to 93 % ruled out. Interior structure (decks, rails, crane, stairs) still needs the ray to cross the whole cell.

| Case / placement | Surface retained | Candidate m³ | Candidate ÷ true cells | Regions | Unresolved m³ | E3 / E5 |
|---|---:|---:|---:|---:|---:|---|
| empty | — | 0 (false positive) | — | 0 | 10,939 | pass |
| b787 a | 100 % | 8,135 | 7.2 | 88 | 13,279 | pass / pass |
| b787 b (held out) | 100 % | 8,286 | 7.2 | 98 | 13,369 | pass / pass |
| concave-machine a | 100 % | 33 | 2.6 | 22 | 10,939 | pass / pass |
| concave-machine b (held out) | 100 % | 25 | 2.1 | 4 | 10,946 | pass / pass |
| mast-guyed a | 94.5 % | 77 | 1.5 | 23 | 11,188 | **fail** / fail |
| mast-guyed b (held out) | 92.7 % | 82 | 1.0 | 41 | 11,170 | **fail** / fail |
| rocket-stage-wall a | 100 % | 66 | 0.3 | 1 | 11,623 | pass / pass |
| rocket-stage-wall b (held out) | 100 % | 534 | 2.5 | 2 | 10,968 | pass / pass |
| small-part a | 100 % | 2 | 2.5 | 2 | 10,939 | pass / pass |
| small-part b (held out) | 100 % | 3 | 2.9 | 1 | 10,942 | pass / pass |
| fault: b787 a, one roof camera lost | 100 % | 8,884 | 7.8 | 75 | 13,947 | pass / pass |
| fault: b787 a, crane moved −12 → 0 between frames | 100 % | 11,120 | 9.8 | 131 | 13,638 | pass / pass |
| fault: b787 a, roof camera drifted 1° yaw | 100 % | 8,137 | 7.2 | 87 | 13,278 | pass / pass |
| fault: concave a, low camera drifted 0.2° yaw | 100 % | 33 | 2.6 | 22 | 10,939 | pass / pass |

The search volume is 157,938 m³ at 0.5 m pitch. The empty hangar rules out 146,998 m³ of it (93.1 %).

**Reading.**
- **No true surface is ruled out, except thin features.** The mast loses 5.5–7.3 % of its surface to contradiction: the 6–12 mm guy wires and thin dipoles are far below one downsampled pixel (about 30–60 mm at range). This is the expected honest failure. Full-resolution masks or partial-pixel coverage are the levers.
- **The 787 envelope is loose.** It is 7× the true cells and breaks into 88 regions, which is the phantom-region problem of carving with eight views.
- **Unresolved space is mostly fixed.** About 11,000 m³ is unresolved even when empty: cells beside interior structure, cells at frame edges, and the roof cavity. Shadows add about 2,300 m³ for the 787.
- **Faults widen the envelope but never cut the object.** A lost camera adds 9 % candidate volume. A crane that moved between frames adds 37 % and 43 regions, because the bridge's old and new positions both register as change. A 1° drift of one roof camera has almost no effect at 0.5 m cells.
- **Rocket-stage-wall/a** retains everything but is mostly unresolved (candidate ÷ true 0.3). It stands beside the gable wall's interior structure.

**Limits.**
- The installation is provisional and assumes one camera model for every mount.
- One ray per mask pixel at 8× downsampling.
- No lighting, shadow or texture model.
- vehicle-group has no prepared mesh and was skipped.
- Placements were chosen by hand. Rocket-stage-wall/b was moved from y 33.5 to x 37.5, y −10, because at y 33.5 the 27 m stage stood above the 24.5 m roof line.

### Mask resolution and support threshold — 2026-12-17

Same provisional installation and placements as the table above, placement a.

**Downsample sweep** (min support 2):

| Downsample (mask px) | 787 candidate ÷ true | 787 regions | Mast retained | Sim + System time |
|---|---:|---:|---:|---:|
| 8 (666 × 576) | 7.16 | 88 | 94.49 % | 9 s |
| 4 (1332 × 1152) | 7.20 | 80 | 97.28 % | 17 s |
| 2 (2664 × 2304) | 7.21 | 71 | 98.80 % | 41 s |

Resolution recovers thin features. It does not tighten the 787 hull, which is limited by the number and placement of views.

**Support threshold**, as min support 2 → 3 at downsample 8:

| Case | Candidate ÷ true cells | Regions | Surface in candidate cells |
|---|---|---|---|
| b787 a | 7.16 → 4.97 | 88 → 31 | 100 → 100 % |
| concave-machine a | 2.60 → 1.87 | 22 → 1 | 100 → 100 % |
| small-part a | 2.50 → 2.00 | 2 → 1 | 100 → 100 % |
| rocket-stage-wall b | 2.52 → 0.43 | 2 → 1 | 98.7 → 23 % |

Surface retained (candidate plus unresolved) is unchanged in every case. Min support 4 brings the 787 to 3.9× and 5 regions, but only 86 % of its surface stays candidate. **Default set to 3.**
- **Cost:** a tall object beside a wall, seen by few cameras, falls mostly into unresolved rather than candidate.
- **E5 gap:** the E5 check passes as long as there is any candidate. It should also require a minimum candidate share of the surface. Judge follow-up.

### Why visible floor stays pink across six objects — 2026-12-18

**[Camera replay](../agents/research/envelope/unresolved/candidate_los.py) using the six cases from 7dd4d62, placement a.** Count pink candidates centred at z = 0.25 m, more than 1 m from the nearest object triangle. The [comparison](../agents/research/envelope/unresolved/candidate_los.png) uses truth only for evaluation. A ray from a fitted camera through the centre reached floor or wall first for 3,214 of 3,228 such cells. This tests one line through a 0.5 m cube. The carver checks a square around it.

**Check the rays through each cube.** For 3,125 of those 3,228 cells, at least two cameras had the cube fully in frame and every sampled ray intersecting it reached the cube with an unchanged pixel. The marked vehicle cell passed in five cameras. Clearing every candidate that passed would also lose 1,664 drill press and 547 mast surface samples.
**Try a margin.** We tried margins of 0–3 mask pixels on a. Requiring an unchanged 7 × 7 patch around each ray (`--margin-px 3`) flagged 3,036/3,228 distant candidates and no sampled surface in any flagged candidate. Keeping that margin on mast b flagged all 27 distant candidates but also a real cell at (11.25, −9.75, 0.25) m with 97 surface samples. Use this evidence to prioritise verification. It cannot certify free space.

**Isolate the range lookup.** Keep every mask and vote for change. Take the minimum map range inside each projected square instead of across the larger blocks read by the image pyramid. Of the original distant floor candidates, at least one camera now contradicts 312/312 vehicle group, 3/3 small part, 25/25 rover, 71/71 mast, 3/3 rocket and 2,244/2,814 aircraft. A single contradiction moves a candidate to unresolved, two or more rule it out. The 787 also has 183 cells where all four roof windows support occupancy and all four low windows are unchanged but even the exact range test fails. See E-8 below.

**Vehicle replay.** At (9.75, 6.75, 0.25) m all eight centre rays hit floor. Recasting each changed pixel in the three supporting low windows at the simulated poses found vehicles 6.46–9.88 m farther from two cameras than the cell centre and 7.60–7.99 m nearer the third. Only the change flag reaches System. For `roof+-` the 8 × 8 window is unchanged and clears the 43.34 m threshold (minimum 43.57 m), but the 16 × 16 lookup includes nearer floor (42.48 m). Replaying the full carve with the [exact minimum for windows up to 32 pixels](../agents/research/envelope/unresolved/exact-window/README.md) changed the floor layer from 669 to 294 candidates. Of the distant 312, 308 were ruled out and four became unresolved. All 50,000 surface samples remained in candidate or unresolved space. The [ten-workpiece replay](../agents/research/envelope/split.md) tested the buffered cube rule after separating survey and clearance from the estimate. Distant floor candidates fell from 3,772 to 222 with identical sampled candidate share, initial mobile plans and fixed TLS plans and clouds. Mobile contact testing remains open.

### Floor stripes beside the 787: per-pixel reaching test (E-8) — 2026-12-18

**Status: code reverted in 23b9a53.** The carve change cut joint-run coverage (small part 66.3 → 46.3 %, mast 83.5 → 71.9 % at 3 mm) because both planners size their search from the candidate envelope. The evidence below stands; E-8 returns once the ground `search_mask` and drone `search_box` are padded (see agents/research/envelope/unresolved/e8-replan/).

The project lead (12/18): "I don't understand why ovhd cameras are leaving the regions on the floor in the candidate envelope". Diagnosis on 787 a: 4,143 candidate cells below 2 m lay more than 1 m from the aircraft. The roof cameras supported about 77 % of them, because each sees the cell only through a wing or the fuselage, and 88 % of the window shows change. The low cameras saw those cells cleanly but could not contradict them, because the bottom rows of each window hit the floor in front of the cell. The stripes are where that whole-window range test aliased against the grid. Fix in `camera_evidence`: skip pixels whose map ray ends on the hall shell before the cell's near side, and count change only on pixels that reach the cell. A first version also skipped pixels that ended on interior structure. It lost real surface on the rocket (81 % retained on b), so those pixels now block. Picture: `agents/research/envelope/unresolved/b787-floor-stripes.png`.

| Case | Candidate m³ | Unresolved m³ | Retained |
|---|---|---|---|
| 787 a | 4,558 → 4,064 | 7,895 → 4,338 | 100 % |
| 787 floor layer, candidate > 1 m from aircraft | 518 → 59 | | |
| empty a | 0 | 1,245 → 792 | n/a |
| concave a | 28 → 21 | 1,651 → 799 | 100 % |
| rocket a / b | 472 → 465 / 408 → 402 | 1,686 → 942 | 100 % / 100 % |
| mast a / b | 77 → 64 | 2,154 → 1,033 | 96.3 → 94.4 % / 97.1 → 94.4 % (E3 already failed) |

All other checks are unchanged across faults and held-out b. 787 b loses one of 50,000 Judge samples. Cost: guy-wire anchor cells on the floor are now contradicted by two or more low cameras, because a sub-pixel wire shows no change. A rule where strong support outvotes fewer contradictions (unresolved when 2 ≤ contradictions < support) brings the mast to 98.2 %, but adds about 5,000 m³ of unresolved around the 787. That rule is untested beyond this. System time on the 787 is 9 → 20 s.

### Seen-empty clearing and scan-target reach (E-7, E-6) — 2026-12-18

recommended (multiview8c03) installation, downsample 8, pitch 0.5 m. Unresolved m³, rule off → on (`CarveParams.seen_empty_views` 0 → 2; no CLI switch yet, so rerun by changing the default and `tools/run_case.py --all --faults`, then `--all --held-out`). A view counts only when the cell window is fully in frame with no NO_DATA pixel (E2). Surface retained and every E-check are identical with the rule on and off, on all cases, all faults and held-out b.

| Case | Unresolved off → on | Retained | E-checks |
|---|---|---|---|
| empty a | 9,423 → 1,245 | n/a | E5 pass |
| b787 a / b | 11,958 → 7,895 / → 8,021 | 100 % | pass |
| concave-machine a | 9,480 → 1,651 | 100 % | pass |
| rocket-stage-wall a | 9,542 → 1,686 | 100 % | pass |
| small-part a | 9,442 → 1,376 | 100 % | pass |
| mast-guyed a | 9,529 → 2,154 | 96.3 % | E3 fails, as before (guy wires) |
| crane-moved / capture-drift-1deg (787) | 15,120 → 11,539 / 13,758 → 9,607 | 100 % | pass |
| crane-unreported | 11,053 → 4,260 | n/a | E5 fails, as before (phantom crane) |

What is left on the 787 is mostly the aircraft's own shadow. `scan_targets` now cuts touching gaps into 8 m tiles: on the 787 the largest gap fell from 11,620 m³ (the whole hall bbox) to 207 m³, in 394 pieces ranked by contact with the candidate. Value shares by ground / air / explore assignment are in `agents/research/envelope/scan-targets.md` § Reachability. Diagnosis: `agents/research/envelope/unresolved/README.md`. Untested risk: an object hidden behind nearer structure over its whole window in both clean views.

## Pass 1 design study with catalog optics — 2026-12-17

**Optics** (`config/optics.toml`, built by `hangar.catalog`; undistorted pinhole, each axis cropped to the graded FOV):

| Mount | Camera and lens | Model px | FOV | Centre IFOV | Price |
|---|---|---|---|---|---|
| Low corners | Axis Q1809-LE, 41 MP mode, 9.06 mm derived from the 87° spec | 7424 × 4888 | 87 × 64° | 0.256 mrad | $7,368 (third-party) |
| Roof | LUCID TRT245S-MC + Edmund 8 mm | 5320 × 4400 | 84.7 × 74° | 0.343 mrad | $2,690 (list; lens from a search snippet) |

Eight cameras cost about $40.2k in bodies and lenses. That excludes bollards, cables, brackets, switch and installation.

**Search.** `tools/kernel_coverage.py --optics catalog`: coordinate descent over mount candidates with 13 restarts, about 11 min. It ran on the empty map at 1 m pitch (155,297 cells, 18,400 of them in the roof cavity), with the crane parked at x −12. `tools/design_study.py` then ran the mount check, coverage and crane sweep.

| Layout | ≥3 views | Cavity ≥3 | 2 views ≥60° apart | GSD p95 / max | Top blockers (cells) | P1 |
|---|---:|---:|---:|---|---|---|
| corey8_start | 75.6 % | 48.6 % | 79.6 % | 21.0 / 27.4 mm | stairs 109,471 | ok |
| **best8_corners (recommended)** | **97.8 %** | **96.8 %** | **87.8 %** | **15.6 / 26.8 mm** | crane bridge 14,498; 6 m deck 13,567 | ok |
| old12 (8 perimeter + same 4 roof) | 98.8 % | 95.2 % | 90.0 % | 14.9 / 27.2 mm | stairs 105,724; crane bridge 22,715 | ok |

With the assumed 6 mm lens, the earlier study found 99.28 % for best 8. **That lens does not exist; the real optics cost 1.5 pp.**

Recommended mounts:
- **Low:** (−39.65, −32.5, 1.0), (36.5, −35.65, 1.0) and (−36.5, 35.65, 1.0), aimed at (0, 0, 22). The fourth is at (39.65, 30.0, 4.0), aimed at (0, 0, 14), clear of the stairs.
- **Roof:** four cameras clustered at the ridge centre, (−5 or 2, ±2, 30.2), aimed outward at the far floor corners.
- **P1:** every mount is within 0.6 m (low) or 1 m (roof) of mapped structure. Clearance, service access and forklift protection for the 1 m low mounts are unverified.

**Crane sweep, evaluation only** (≥3 views / cavity ≥3):

| Crane x | −30 | −12 (parked) | 0 | +12 | +30 |
|---|---|---|---|---|---|
| best8_corners | 97.5 / 97.1 | 97.8 / 96.8 | 97.8 / 97.2 | 96.7 / 95.8 | 97.3 / 96.4 |
| old12 | 99.2 / 99.7 | 98.8 / 95.2 | 99.0 / 94.8 | 99.1 / 96.4 | 99.4 / 99.7 |

Clustering the roof cameras at the centre does not make the layout fragile to the crane. The worst position, x +12, costs 1.1 pp.

**Envelope suite on the recommended installation.** `config/layouts/recommended.installation.json`, downsample 8, 0.5 m pitch, min support 3. The old 12 ran on the same suite for comparison.

| Case | Recommended 8: retained / candidate ÷ true / regions | Old 12: retained / candidate ÷ true / regions |
|---|---|---|
| empty (unresolved m³) | 0 false positives (10,277) | 0 false positives (9,340) |
| b787 a | 100 % / 5.89 / 15 | 100 % / 5.50 / 80 |
| b787 b (held out) | 100 % / 5.68 / 26 | 100 % / 5.28 / 70 |
| concave-machine a / b | 100 % / 2.18 / 1 · 100 % / 2.18 / 1 | 100 % / 3.50 / 2 · 100 % / 2.70 / 1 |
| mast-guyed a / b | 96.2 % / 2.24 / 33 · 94.4 % / 1.06 / 48 | 95.0 % / 1.82 / 24 · 93.5 % / 1.04 / 37 |
| rocket-stage-wall a / b | 100 % / 2.11 / 1 · 100 % / 2.33 / 1 | 100 % / 2.19 / 3 · 100 % / 2.37 / 1 |
| small-part a / b | 100 % / 2.75 / 1 · 100 % / 3.75 / 1 | 100 % / 5.38 / 1 · 100 % / 3.88 / 1 |

Faults on the recommended 8 (787 a unless noted):

| Fault | Retained | Candidate ÷ true | Regions |
|---|---|---|---|
| Lost camera | 100 % | 6.03 | 14 |
| Crane moved −12 → 0 between frames | 100 % | 8.29 | 66 |
| 0.2° drift, low camera (concave) | 100 % | 2.16 | 1 |
| **1° drift, roof camera** | **99.7 %** | 5.90 | 15 |

**Reading.**
- **8 vs 12.** The recommended 8 matches the old 12 on retention. The 787 hull is about 7 % looser, but it splits into 15 regions instead of 80. The extra four perimeter cameras mainly shrink unresolved space, by about 940 m³ in the empty hangar.
- **D7.** 8 cameras are enough for the envelope by these measures. With real optics, ≥3-view coverage tops out at 97.8 %. The remainder is shadow from the 6 m deck and the crane, and stays unresolved rather than being dropped.
- **Pose drift.** A 1° drift of one roof camera is the first fault that cuts true surface (E3). The next experiment is a pose check of each camera against its background frame, before carving.
- **Crane moved between frames.** This adds 41 % candidate volume and 51 regions, because the bridge registers as change. **Fixed in 1fb9b6a:** Sim reports the crane controller's position with an assumed σ of 0.05 m, and System treats pixels on the crane at either reported position as no evidence. That brings the 787 to 6.17× and 16 regions, against 5.89× and 15 with no move, at 100 % retention.
- **Pose drift needs image content.** A drift check needs more than the binary change masks: the background frame, or its edges, must reach System so it can be registered against the map. That is an artifact change (`Measurements`) for the next pass.

## Multi-view camera layout — 2026-12-17

**Finding.** The recommended 8 (`best8_corners`) was searched on volume views (≥3 cameras per cell, cavity bonus), which is blind to direction. Its four roof cameras sit together at the ridge centre and look outward at the far corners; they overlap on 59–180 of ~3,300–4,450 cells each (2 m grid), and no roof camera sees the central floor from above. An object's top surface needs cameras above it, and two of them for any triangulation.

**Objective** (`hangar.design.multiview`). Each search cell carries 14 probe normals (6 axes, 8 diagonals). A probe counts a camera only from its front side within 75° incidence. Score = mean over probes of [1·(≥3) + 0.5·(≥2) + 0.25·(≥1)] + 0.25·(volume ≥1). Search: `tools/layout_search.py`, same products and slots (4 low corners, 4 roof), 1,868 mountable candidates, coordinate descent at 2 m from the baseline and 8 random starts; all 9 starts converge to one layout, in 50 s. Result `config/layouts/multiview8.installation.json`: low cameras unchanged except low++ (34.0, 35.65, 1.0); roof cameras at (±30, ±22, 26.3) aimed inward at (±10, ±2, 0).

**Design metrics, empty hangar, 1 m grid, crane parked at x −12** (`tools/design_study.py`):

| Metric | best8_corners | multiview8 |
|---|---:|---:|
| Probes ≥2 / ≥3 views | 47.5 / 20.7 % | 61.2 / 37.9 % |
| Up-facing probes ≥2 views, z ≤ 12 m | 36.5 % | 76.6 % |
| Floor area seen by ≥1 camera / by ≥2 roof cameras | 62.5 / 4.5 % | 99.5 / 94.4 % |
| Volume ≥3 views (old metric) / cavity ≥3 | 97.8 / 96.8 % | 92.0 / 77.3 % |
| GSD p95 | 15.6 mm | 20.5 mm |
| Cells < 3 views because of the hangar | 1.8 % (6 m deck, crane bridge) | 5.7 % (crane bridge, 6 m deck) |

Crane sweep on multiview8 (volume ≥3 / cavity ≥3): 94.6/86.5 at x −30, 92.0/77.3 parked, 94.4/86.6 at +30.

**Object surfaces, offline truth** (`tools/exposure.py`, 0.15 m samples, map + object as occluders; ≥2 views / ≥3 views / up-facing ≥2):

| Case a | best8_corners | multiview8 |
|---|---|---|
| b787 | 23.5 / 2.3 / 20.2 % | 62.5 / 43.0 / 95.6 % |
| concave-machine | 12.9 / 1.1 / 8.0 % | 42.6 / 25.1 / 51.0 % |
| small-part | 40.3 / 13.2 / 12.0 % | 79.8 / 53.8 / 78.3 % |
| mast-guyed | 67.8 / 34.7 / 57.3 % | 90.2 / 74.4 / 97.2 % |
| rocket-stage-wall | 30.0 / 17.1 / 4.1 % | 31.5 / 18.6 / 3.4 %; hangar-hidden 5.8 → 12.5 % |

**Envelope Judge, placement a** (`tools/run_case.py`, downsample 8, 0.5 m, min support 3; candidate m³ / precision / regions / retained):

| Case | best8_corners | multiview8 |
|---|---|---|
| b787 | 6,699 / 0.17 / 15 / 100 % | 4,654 / 0.24 / 78 / 100 % |
| concave-machine | 27.5 / 0.46 / 1 / 100 % | 29.8 / 0.42 / 1 / 100 % |
| rocket-stage-wall | 448 / 0.43 / 1 / 100 % | 334 / 0.42 / 1 / 100 % |
| small-part | 2.8 / 0.36 / 1 / 100 % | 2.8 / 0.36 / 1 / 100 % |
| mast-guyed | 112 / 0.29 / 33 / 96.2 % | 99 / 0.30 / 35 / 93.7 % |
| empty (unresolved m³) | 0 FP (10,277) | 0 FP (9,385) |

**Cavity weight** (`layout_search.py --cavity W`, adds W × share of roof-cavity cells with ≥3 volume views). W = 0.3 and 0.6 give the same layout:

| Layout | Probes ≥3 | Up ≥2, z ≤ 12 m | Floor ≥2 roof | Cavity ≥3 | 787 ≥3 / up ≥2 | Rocket hangar-hidden | 787 cand. m³ / regions |
|---|---:|---:|---:|---:|---|---:|---|
| best8_corners | 20.7 % | 36.5 % | 4.5 % | 96.8 % | 2.3 / 20.2 % | 5.8 % | 6,699 / 15 |
| multiview8 (W 0) | 37.9 % | 76.6 % | 94.4 % | 77.3 % | 43.0 / 95.6 % | 12.5 % | 4,654 / 78 |
| **multiview8c03 (W 0.3)** | **37.2 %** | **76.5 %** | **94.4 %** | **86.5 %** | **44.2 / 95.5 %** | **0.1 %** | **4,689 / 92** |
| multiview8cav30 (W 3) | 29.3 % | 62.4 % | 79.1 % | 96.6 % | 15.9 / 75.1 % | 5.8 % | 4,922 / 52 |

W 0.3 recovers 9 pp of cavity at almost no surface cost and removes the rocket's hangar occlusion. Concave, rocket and small part keep 100 % retention; mast-guyed is at 93.2 %. W was chosen on placement a, which is allowed; held-out placement b is the real test. **Swapped into `recommended` on the project lead's choice, 2026-12-17 13:35 PT.**

**Reading.** Overlap from above is what object surfaces need: the 787's surface with ≥3 views goes from 2 % to 43 %, and the hull tightens by 31 %. Costs at W 0: the roof cavity loses ≥3-view coverage (96.8 → 77.3 %), the 787 hull splits into 78 regions (more cameras carving), mast-guyed retention drops 2.5 pp, and the rocket by the wall loses to hangar occlusion. W 0.3 (table above) recovers the cavity to 86.5 % and the rocket; the 787 region count and mast-guyed remain. Next experiments: a region-merge check on the 787 (78–92 regions), and held-out placements once the layout is frozen.

**Held-out placements (b), recommended = multiview8c03 vs best8_corners** (`tools/run_case.py --placement b`; candidate m³ / regions / retained; model ≥3 views / up-facing ≥2):

| Case b | best8_corners | multiview8c03 |
|---|---|---|
| b787 | 6,533 / 26 / 100 % · 2.2 / 20.7 % | 4,661 / 79 / 99.998 % · 44.2 / 95.2 % |
| concave-machine | 25.6 / 1 / 100 % · 8.3 / 20.1 % | 22.4 / 1 / 100 % · 23.4 / 50.8 % |
| mast-guyed | 83.5 / 48 / 94.4 % · 45.0 / 59.9 % | 91.6 / 46 / 94.2 % · 63.4 / 92.4 % |
| rocket-stage-wall | 493 / 1 / 100 % · 19.9 / 6.1 % | 409 / 1 / 100 % · 17.2 / 6.3 % |
| small-part | 3.8 / 1 / 100 % · 25.7 / 13.5 % | 5.4 / 1 / 100 % · 31.8 / 51.2 % |

The gains hold on placements never used for tuning. Losses: small-part b candidate +1.6 m³, rocket ≥3 views −2.7 pp.

**Why the 787 splits into ~80–90 regions.** One region holds the aircraft; the rest are small (67 of 91 under 1 m³, 118 m³ in all), on the floor (z 0–1 m), a median 8 m from the aircraft, and touch no true surface. They are visual-hull ghosts: floor cells that three or more cameras see only *through* the aircraft, so the changed pixel supports them and nothing contradicts them. In best8_corners 693 of those 940 cells were already open as unresolved (fewer supporting views); the new roof views lift them to candidate and the tighter main hull no longer swallows them.

**Explain-away test (prototype, `agents/research/envelope/explain_away_prototype.py`, System outputs + installation only).** For each candidate cell outside the largest component, drop every supporting camera whose sight line first crosses another component's candidate cell (more than 1 m before the cell). If fewer than 3 supporters remain, the cell becomes unresolved (still retained, E3):

| Run | Regions | Candidate m³ | True surface in candidate |
|---|---|---|---|
| 787 a | 92 → 3 | 4,689 → 4,572 | 100 → 100 % |
| 787 b (held out) | 79 → 1 | 4,661 → 4,535 | — |
| mast-guyed a | 38 → 14 | 96 → 82 | 93.2 → 93.2 % (precision 0.29 → 0.34) |
| best8_corners 787 a | 15 → 1 | 6,699 → 6,685 | — |

No true surface left candidate in either scored case. Codex owns System; the request is in the ledger.

## Architecture comparison — Phase A, 2026-12-17

Input to the 18:00 gate (design.md § Roadmap to submission). Same cases (787 placement a, concave machine, small part, empty hangar), the same Judge (`hangar.evaluation`), and each row carries its level: **1** ideal viewpoints, **2** commercial sensor model at those viewpoints, **3** executable with estimated poses. Rows of different levels are not equals. The integration owner keeps this section; each exploration thread supplies its row with its commit.

| Architecture | Level | 3 mm | 100 mm | RMS mm | Sim time | Cost low/base/high | Sensors | Batteries | Build to M1 | Commit |
|---|---|---|---|---|---|---|---|---|---|---|
| E fixed TLS (held 4-station synthetic baseline, 787 only) | 2 (synthetic sensor, not commercial) | 4.5 % | 85.7 % | 0.64 | — | — | 4 | n/a | ported by fallback | 9004174 |
| D drone + structured light, total station + ICP (concave machine; 787 1.5 m slab) | 3 | 31.6 %; slab 44.6 % | 87.2 %; slab 51.6 % | 1.15; 2.57 | 12.6 min; slab 83 min (full 787 ≈ 12.8 h, one drone) | ≈ $30–35k per drone + 2 total stations (estimate) | 2 per drone + 2 TS | modelled (swap time only; no indoor dock) | high: planning, routing and batteries open | 216db65 |
| A / B ground mobile TLS (Husky post; MiR600 + 10 m mast), wall-fiducial resection (787 placement a) | 3 | A 56.1 %; B 76.8 %; A+B 84.8 %; A+B+C 92.1 % | A 87.9 %; B 99.4 %; A+B 99.96 % | 1.2–1.7 | 27 min A; 64 min B or A+B in parallel (assumes scan windows no TLS API is known to offer; full-dome 42 / 84 min) | ≈ $106k A; B mast and MiR600 not priced | 1 TLS per robot | not modelled | medium: mast stability, scan windows, tour split open | 38d1035 |
| E fixed TLS, 12 × RTC700 (4 bollards, 4 catwalk corners, 4 roof drops), 72-target resection (787) | 3 | 85.2 % (2.5 mm plan); 58.2 % (12 mm, fits the host) | 95.8 % | 2.30–2.87 | 33 min – 17 h (area-scan timing unpublished) | not priced in row | 12 TLS + 8 cameras = 20 | n/a | done (F1, `tools/run_scan.py`) | see § Fixed-TLS fallback |
| Ground (G2 low-mast AMR, 8 stations) + drone overhead, anchor ICP fusion (concave machine) | 3 | 49.7 % (ground alone 48.2 %) | 95.1 % | 0.89 | not summed | ground-drone assembly (hardware lead) | 1 TLS + drone (2) + 2 TS + 8 cameras = 13 | drone swaps only | prototype; FU-1..6 with Codex | `agents/research/fusion/README.md` § 6 |

Ground-mobile code was later promoted to `src/hangar/{sim,system}/ground/` (G1, Spot); the drone code is live under `src/hangar/{sim,system}/experiments/{drone,aerial}/` and the `ground-drone` stage (see [Ground + drone stage](#ground--drone-stage--2026-12-17)). Full ground-mobile table: [system.ground](../src/hangar/system/ground/README.md).


## Drone scan (Phase A) — 2026-12-17

The project lead's hypothesis: drones with commercial scanners fly over the envelope the fixed cameras find, and the scans are registered without truth poses (R8). Code: [sim.drone](../src/hangar/sim/experiments/drone/README.md), [system.aerial](../src/hangar/system/experiments/aerial/README.md), `tools/drone_scan.py`. Research notes: `agents/research/drone-scan.md`. Level 3: executable mission through the real map, estimated poses, the held `hangar.evaluation` Judge (50,000 samples, seed 7).

**Pipeline.** Envelope candidate box → Mid-360 lidar survey (two rings and a top pass) → coarse foreground map → one MotionCam-3D M capture per 0.25 m target at 0.653 m, on a Matrice 400-class airframe with a 0.55 m boom → registration → crop, floor removal, 1.5 mm voxel → PLY.

**Concave machine, placement a** (48.2 m², 282 captures, 242 m flown, 11.6 min simulated, no battery swap, 0 collisions; 173 of 456 targets had no feasible stance, mostly undersides and the floor band):

| Registration (evidence used) | 3 mm | 100 mm | RMS mm | Footprint pose error RMS / p95 mm |
|---|---|---|---|---|
| Truth poses (ceiling, not legal) | 30.6 % | 83.7 % | 1.02 | 0 |
| Onboard odometry only | 4.4 % | 85.1 % | 35.5 | 86 / 101 |
| Onboard + overlap ICP | 2.8 % | 85.3 % | 34.2 | 89 / 103 |
| Fixed cameras track the drone (σ 10 mm) | 19.9 % | 83.8 % | 5.11 | 9.4 / 15.7 |
| Cameras + overlap ICP | 27.2 % | 83.7 % | 2.08 | 7.4 / 14.7 |
| Total station prism (σ 3 mm) | 24.1 % | 83.7 % | 3.64 | 5.9 / 11.2 |
| **Total station + overlap ICP** | **30.0 %** | 83.6 % | 1.08 | 2.9 / 5.1 |

What it shows:
- **Registration is solved well enough.** Total station + ICP recovers 98 % of the truth-pose ceiling at 3 mm, and 1.08 mm RMS. ICP fixes attitude (the total station gives position only); the tracker supplies the absolute anchor ICP lacks.
- **Onboard odometry alone fails by an order of magnitude** (35–86 mm), and ICP cannot remove a common drift because nothing anchors it.
- **The 3 mm ceiling is coverage planning, not pose.** With truth poses, 69 % of the rover's surface still has no point within 3 mm: 5 % is 3–6 mm (oblique, sparse), 20 % is 6–20 mm and 43 % is 20 mm or more (surfaces never in view). The 100 mm figure is generous because a seen neighbouring part counts.

- **Planning moves the ceiling.** Letting a blocked stance tilt upward (look down from above) as well as outward raised total station + ICP to 31.6 % at 3 mm and 87.2 % at 100 mm (316 captures, 216db65).

**787, a 1.5 m slab at x ∈ [−0.75, 0.75]** (`--crop-x=-0.75,0.75 --target-spacing 0.35 --voxel 0.002`; the Judge clips the mesh exactly to the slab, 137.9 m², and scores only cloud points inside it). 2,150 captures, 1,387 m flown, 83 min simulated, 1 battery swap; 248 of 2,406 targets had no stance.

| Registration | 3 mm | 100 mm | RMS mm | Footprint pose error RMS / p95 mm |
|---|---|---|---|---|
| Truth poses (ceiling) | 46.7 % | 51.6 % | 1.19 | 0 |
| Onboard odometry only (first run, coarser Judge crop) | 0.6 % | 31.7 % | 67.2 | 328 / 418 |
| Cameras + overlap ICP | 41.2 % | 51.6 % | 2.62 | 8.3 / 15.3 |
| **Total station + overlap ICP** | **44.6 %** | 51.6 % | 2.57 | 4.3 / 6.8 |

- **Registration holds at 787 scale:** 95 % of the ceiling across 2,150 captures; onboard drift reaches 0.3 m.
- **Coverage does not.** Even with truth poses, 48 % of the slab has no point within 100 mm, so the plan never looks at it (undersides near the belly and wing root are the likely share; not yet broken down by component).
- **Collisions: 21 contact events.** Two were from a dock placed outside the wall (fixed after this run). 19 are the airframe or scanner touching the 787 on climb-over routes under the wing, because the route climbs vertically through an overhang. Collisions with the object are penalised (R11). The rover and small part had none.

**Time and batteries, extrapolated (assumption, not simulated).** About 9.3 captures per m² scanned and 2.3 s per capture (1.5 s hover and capture, plus transit) give about 19,800 captures and 12.8 h of flight for one drone on the full 787. Add 19 swaps × 5 min, or use a tether (Elistair SAFE-T 2 for M400, quote-only). With R4 (≤ 20 sensors), 8 cameras + 2 total stations leave 10: one survey drone (lidar + projector) and 8 projector-only drones, or about 1.6 h. Switching to MotionCam-3D M+ (sweet spot 0.9 m, about 1.9× the footprint) and a 0.45 m spacing would roughly halve that, to about 50 min. That is near the results-page mean of 48 min, and far from the best of 11–17 min.

**Verdict (drone as the primary scanner: not feasible by Friday; drone as a recovery tool: plausible).**
- Registration is not the blocker. Total station + overlap ICP gets within 2–5 % of truth poses. Onboard SLAM alone is 10× too coarse, and coded wall targets don't help a 0.94 m-range projector.
- The blockers are coverage planning (one view per target, no recovery pass, overhang routing), contact-safe flight under wings, autonomous batteries indoors, and time: 12.8 h for one drone, about 1.6 h with eight.
- The fixed-TLS fallback reaches 85 % at 3 mm on the whole 787 (above). The drone's best role is architecture F: fly only the surfaces the TLS stations cannot see, targeted from the TLS cloud's holes.

## Fixed-TLS fallback (F1) — 2026-12-17

Level 3 run: `tools/run_scan.py` (code: [pipeline](../src/hangar/pipeline/README.md)). The 787 at the origin, the recommended 8-camera envelope, then 12 Leica RTC700 stations (`config/stations/fixed-tls-12.json`: 4 floor bollards, 4 catwalk corners at 12 m, 4 inverted roof drops), with datasheet noise × 1.5. Poses come from resection on 72 surveyed wall targets. The Judge is `judge.cloud` (200,000 samples).

| Plan spacing | Rays | PLY points (size) | 3 mm | 100 mm | RMS mm | Scan time, lower–upper bound | Wall (4 cores) |
|---|---|---|---|---|---|---|---|
| 2.5 mm (default) | 2.40 B | 695 M (13.2 GB) | 85.2 % | 95.8 % | 2.30 | 33 min – 17 h | ~40 min |
| 6 mm | 1.39 B | 450 M (8.6 GB) | 82.5 % | 95.8 % | 2.54 | 31 min – 8.7 h | ~15 min |
| 12 mm | 0.57 B | 149 M (2.8 GB) | 58.2 % | 95.7 % | 2.87 | 33 min – ? | ~6 min |

- **Poses.** Resection error was 0.6–2.5 mm and 3–26″ per station, worst at a catwalk corner that sees targets on two walls only. 12 of 12 stations resolved after weighting targets by range.
- **Size is set by the scan spacing, not by oversampling.** 1 mm voxel thinning removed 3 % of the 2.5 mm cloud. The discrete catalog settings (0.8/1.6/3/6 mm @ 10 m) make 6 mm almost as dense as 2.5 mm. Only 12 mm fits the hosted box (12 GiB RAM, 20 GB disk), at a cost of 27 points at 3 mm.
- **Scan time is uncertain by about 30×.** The lower bound assumes every pulse lands in the window. The upper bound assumes the vertical mirror turns a full circle per column, as in a dome scan. Leica doesn't publish how area scan works. The 125–353 windows per station each carry an assumed 5 s overhead. This is the largest open risk for the 20 % time score.
- **The 100 mm ceiling (~96 %) is visibility, not density.** It is the same at every spacing. Next experiment: find which 787 surfaces are uncovered by component (Judge `components`), and test whether moving low stations off the walls raises it.

## Ground + drone stage — 2026-12-17
[Dec 18 paired rover comparison](../src/hangar/system/acquire/README.md#route-and-fleet-comparison-on-the-rover-2026-12-18) measured 53.5 m less walking, 168.9 s more scanning and 0.59 percentage points more 3 mm coverage with one drone.
The submission system (D32–D39): eight fixed cameras find the object; one Spot with a RIEGL VZ-600i and two Ascent Spirit drones with a Photoneo MotionCam-3D L scan it in parallel inside one drone sortie (80 % of a 38 min pack, about 30 minutes), all ending at the SE home. The pipeline stage flies both Spirits, each sweeping its own strip of targets with planned holds that keep their centres 2 m apart (c72d0dd, 3 mm: concave 69.2 %, small 66.6 %, mast 85.2 %, rocket 53.6 %, 787 36.0 %; one Spirit at 58531aa: 66.2, 66.3, 83.5, 57.3, 35.1 %; [joint runs](../agents/research/joint-runs/README.md)). Feature-rich objects lead (D31, D36). The 787 is a stress case and is listed last.

All rows: placement a, seed 7, cloud Judge (`hangar.judge.cloud`, 50k area samples unless noted), whole-object coverage at 3 mm / 100 mm. **Realism** says how each row was produced, so rows of different realism are not compared as equals: *pipeline* = `hangar.pipeline` end to end with estimated poses and System isolated from truth; *study* = a research script on the same Sim and Judge, with estimated poses; Spot's VZ-600i window timing is a datasheet-derived model in every row.

| Object | Configuration | Realism | 3 mm | 100 mm | RMS | Time | Source |
|---|---|---|---|---|---|---|---|
| Small part | Spot + VZ-600i + Spirit, `ground-drone` stage | pipeline | **67.1 %** | **100 %** | 2.31 mm | 19.9 min | OL checkpoint, 47b86c5 |
| Concave machine | Spot + VZ-600i + Spirit, `ground-drone` stage | pipeline | **61.6 %** | **97.7 %** | 2.26 mm | 30.0 min | OL checkpoint, 47b86c5 |
| Concave machine | Spot (X9 proxy) + 1 Spirit, residual split | study | 60.1 % | 97.8 % | 0.96 mm | 7 min flight | [fleet](../agents/research/fleet/README.md) |
| Guyed mast (20 m) | Spot (X9 proxy) + 2 Spirits | study | 76.2 % | 94.7 % | 1.25 mm | 23 min flight | [fleet](../agents/research/fleet/README.md) |
| Small part | Spot + VZ-600i windows alone, 12 stops | study | 66.2 % | 100 % | 2.5 mm | 19.9 min | [ground platform](../agents/research/ground-platform/recommendation.md) |
| Guyed mast | Spot + VZ-600i windows alone, 15 stops | study | 79.9 % | 93.9 % | 2.5 mm | 31.0 min | same |
| Concave machine | Spot + VZ-600i windows alone, 19 stops | study | 53.0 % | 97.4 % | 2.3 mm | 31.5 min | same |
| Rocket stage by wall | Spot + VZ-600i windows alone, 12 stops | study | 46.1 % | 79.4 % | 2.4 mm | 22.3 min | same |
| Concave machine | Spot G1 ground-only, `--stage ground` | pipeline | 45.7 % | 96.4 % | 1.90 mm | 114 min simulated | R5 checkpoint |
| 787 (stress) | Spot + VZ-600i windows alone, 9 stops | study | 34.1 % | 85.8 % | 3.7 mm | 30.8 min | ground platform |
| 787 (stress) | Spot G1 ground-only, 19 stops | pipeline | 28.7 % | 86.4 % | 2.90 mm | 223 min simulated | R5 checkpoint |
| 787 (stress) | 12 fixed RTC700 TLS (F1 fallback, 2.5 mm) | pipeline | 85.2 % | 95.8 % | 2.30 mm | 33 min to 17 h | [F1](#fixed-tls-fallback-f1--2026-12-17) |

Read:
- **On ground-friendly objects the system reaches 97–100 % at 100 mm in one sortie;** the rocket against a wall (79.6 %) is the exception, because its tall wall side is drone work and the drone cannot see behind it from above (below).
- **3 mm is noise-bound, not coverage-bound** in the joint stage: the VZ-600i is modelled at 4.6 mm point sigma at 10 m and the drone footprint at 4.6 mm RMS in the pipeline (2.5 mm in the drone study). A 3 mm merge voxel did not help (60.8 % vs 61.6 %). The 3 mm accuracy thread is auditing this budget.
- **The drone adds about 9–11 points at 3 mm** on the concave machine over Spot alone (53.0 % Spot study → 61.6 % joint pipeline; 49.0 → 60.1 % within the fleet study). A second Spirit adds nothing there (59.9 %) and finishes the mast plan (one pack flies 502 of 653 captures).
- **Planning from Spot's residual halves the drone's job:** on the concave machine 31 captures instead of 61 for 58.1 % vs 60.1 %.
- **Box registration, fe9b3f0 (12/18).** Reusing capture-local trees cut ICP from 5.98 to 1.16 s on the first 40 captures. Dockerfile 2 m box, seed 7, four numerical threads on macOS, one profiled scan each. Stage wall seconds before → after were cameras 6.6 → 5.9, ground 22.8 → 22.3, survey 1.1 → 1.2, drone round 1 115.5 → 70.1, fuse 38.3 → 43.1 and local Judge 19.5 → 20.7. All 455 captures and 1,381 pairs retained. Identical 200k-sample score files (82.4795% at 3 mm, 86.5525% at 100 mm, 2.397 mm RMS). Cloudflare speed and peak memory still need a hosted rerun.
**Drone positioning (D34, D35: cameras only).** v1 (M400, gimbal), drone share at 3 mm with nav camera + ICP / total station + ICP / truth poses: concave machine 42.3 / 41.2 / 45.0 %; rocket stage 24.6 / 24.9 / 25.8 % (3 contacts on the unseen wall side); 787 slab 69.9 / 72.8 / 75.7 %. The nav camera is within 1 point of a total station on feature-rich objects, so no total station. v2 (Spirit, scanner fixed 45° down, flying Spot's residual, keep-out from unseen space): concave machine 42.2 % (truth 47.2 %), 71 captures, 8.8 min, 0 contacts; rocket stage 20.4 % (truth 21.8 %), 242 captures, 17.8 min, 0 contacts ([drone platform](../agents/research/drone-platform/README.md)).

**Fusion anchor.** Concave machine, ground + drone: anchored merge 49.66 % / 95.07 % / 0.891 mm RMS against ground alone 48.15 % / 94.96 % / 1.057 mm. Under a planted 7.1 mm datum fault the unanchored union falls to 2.65 mm RMS and the anchored merge holds 0.906 mm (drone footprint 7.2 → 2.0 mm) ([fusion](../agents/research/fusion/README.md)). [Report calibration](../agents/research/run-report/README.md#operator-uncertainty-calibration-2026-12-18) reduced RMS prediction error in all seven odd-scan comparisons. Predicted 3 mm-grade rose from 6.2% to 100% on the tray, 9.1% to 53.6% on the mast and 0.2% to 82.8% on a 787 subsample. Clearing faces and gaps that scanner rays crossed, and an expected rather than cut 3 mm share, then moved 7 of 9 good fresh runs to pass while weak ones stay review or fail ([verdicts](../agents/research/run-report/README.md#verdicts-that-track-the-judge-2026-12-18-claude)).

**Ground pose.** Spot's scanner resects on the wall targets in its own scan: 0.3–0.8 mm and under 7″ per station on the 787, no odometry in the loop.

**Open.** Joint pipeline runs on the mast, rocket stage and 787; continuous (not sampled) clearance checks; vendor confirmation of VZ-600i window overhead (about 70 s per stop is derived from the datasheet); held-out placement b for the joint stage.
