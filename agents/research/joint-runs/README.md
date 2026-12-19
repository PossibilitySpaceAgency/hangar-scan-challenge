# Joint ground + drone runs (gate set, two Spirits)

Summaries, reports and viewer trajectories (`motion.json`, hsc.motion/1) of the `ground-drone` stage at placement a, so other machines see the results without re-running. PLYs aren't committed (14–70 M points each); regenerate one with the run command, or from the UI with a Run job (scan jobs now default to `ground-drone`).

Run (any case, ~3–10 min on 4 cores; the 787 peaks near 2–5 GB):

    tools/run_scan.py OBJECT.stl --x X --y Y --yaw YAW --stage ground-drone --samples 50000 --out runs/scan/ol-joint6/CASE

Commit c72d0dd (denser drone ladder and drone-to-drone separation), two Spirits + MotionCam-L flying in parallel with Spot + VZ-600i in a 30 min box, Judge 50k samples, seed 7. One-Spirit 3 mm numbers (58531aa) in brackets:

| Case | 3 mm | 100 mm | RMS mm | Scan time | Contacts |
|---|---|---|---|---|---|
| concave-a | 69.2 % (66.2) | 98.6 % | 1.39 | 30.0 min | 0 |
| small-a | 66.6 % (66.3) | 100.0 % | 1.69 | 16.9 min | 0 |
| mast-a | 85.2 % (83.5) | 94.3 % | 2.17 | 28.6 min | 1 (Spot body on a guy wire, 0.9 mm) |
| rocket-a | 53.6 % (57.3) | 82.9 % | 2.27 | 26.9 min | 0 |
| b787-a (stress, D36) | 36.0 % (35.1) | 86.8 % | 2.17 | 30.3 min | 0 |

Two drones help where the drone was short of time (concave, 787) and cost 3.7 pp on the rocket stage (57.3 → 53.6 %; 2.2 pp from the split itself, 1.5 pp from separation; cause not diagnosed yet). The denser ladder (6ac9c6a) moved concave 68.4 → 69.4 %, mast 83.3 → 85.0 % and small 68.2 → 66.4 %. Before c72d0dd the two Spirits passed 0.1–0.6 m apart (centres) on concave, small, mast and rocket, which nothing checked; Sim now logs drone-to-drone contacts and the plan keeps centres 2 m apart (Sim minimum 1.97–2.5 m, except 0.99 m on the rocket stage after drone 1's avoidance stops, still no contact) for 0–1.5 pp at 3 mm. Engineering checks on synthetic objects, not commercial sensor results. Evidence and limits: [gate-midnight.md](../../plan/gate-midnight.md).

## E-8 with padded search (not landed, 12/18 ~00:20 PT)

E-8 carve (`agents/research/envelope/unresolved/e8-replan/e8-carve.patch`), plus the ground 1 m target pad (`target-pad-plan.patch`) and a 1 m drone `search_box` pad (`e8-drone-pad.patch`, config `drone.search_pad_m`), all on 6ac9c6a, two Spirits, placement a:

| Case | 3 mm (base) | 100 mm | Scan time (base) | Contacts (base) |
|---|---|---|---|---|
| small-a | 71.5 % (66.4) | 100 % | 7.4 min (16.9) | 0 (0) |
| concave-a | 60.5 % (69.4) | 98.2 % | 13.5 min (30.0) | 0 (0) |
| mast-a | 80.6 % (85.0) | 92.6 % | 21.1 min (28.6) | 3 (1) |

Spot stops after about 7 minutes on the small part and the concave machine: with the tighter envelope (concave unresolved 1,651 → 799 m³) the ground planner runs out of target faces long before the 30 min box. The pads don't restore them. The next experiment is to make the ground planner spend the leftover box on second views of the faces it has, instead of padding the envelope.

## Cloud cross-check on the freeze pin c436e50 (12/18, OL)

Default `ground-drone` config at the freeze pin, Judge 50k samples, seed 7, cloud dev box. Placement b was reserved for validation. Small-part b informed a deconfliction fix (2e10c31) and is a regression case. Stopped at 13:13 PT when Corey took the benchmark to local runs on the Mac; these rows are a cross-check for those, not the published table.

| Object | Placement | 3 mm | 100 mm | RMS mm | Scan time | Contacts | Spot–drone min |
|---|---|---|---|---|---|---|---|
| Small part | a | 72.4 % → 73.0 % (one-drone floor, aa64f33) | 100 % | 2.03 → 1.87 | 11.8 min | 0 | 2.48 m |
| Small part | b | 75.0 % → 82.1 % (one-drone floor, aa64f33) | 100 % | 2.08 → 1.99 | 14.7 min | 0 | 1.95 → 1.57 m |
| Concave machine | a | 69.0 % | 98.1 % | 2.41 | 22.9 min | 0 | 1.24 m |
| Concave machine | b | 71.1 % | 98.6 % | 2.28 | 20.0 min | 0 | 2.28 m |
| Guyed mast | a | 86.3 % | 94.3 % | 2.69 | 24.1 min | 0 | 2.28 m |
| Guyed mast | b | 87.0 % | 96.5 % | 2.33 | 23.3 min | 0 | 2.48 m |
| Rocket stage | a | 57.1 % | 84.0 % | 3.25 | 18.1 min | 0 | 2.25 m |

Rocket b and the 787 pair were not run here. Same commit and seed should give the same numbers on the Mac; a difference means an environment dependence worth chasing.

## Suite at the freeze pin c436e50

The 15-object gallery suite, placement a, default `ground-drone` config with the scan code at c436e50 (the local playback batch, ledger "Codex local playback → UI and hosting"), seed 7, Judge 200,000 samples, run serially on Corey's machine. Source: each run's `scan/summary.json` under `runs/r/<run>/` there (not committed; PLYs are 90–230 MB), indexed by `runs/local-playback/verified.json`. Drones = drones that flew captures. 0 contacts in every run.

| Object | Run | Drones | 3 mm | 100 mm | RMS mm | Time min |
|---|---|---:|---:|---:|---:|---:|
| Marine propeller | 7acaa5a578996895bf71 | 1 | 91.6 | 97.9 | 1.96 | 24.3 |
| Portable air compressor | cloud aa64f33 (was 3c9122c05adbcf74941e: 0 drones, 75.0 %) | 1 | 77.7 | 99.5 | 2.78 | 10.5 |
| Engine inlet ring | 3893d1e802d0d4dda745 | 2 | 74.8 | 85.9 | 2.77 | 16.0 |
| ABB IRB 6700 arm | 2a18508a8c672dc19503 | 1 | 71.9 | 97.3 | 2.27 | 14.4 |
| Perseverance rover | 6b6aece0c83461687ecf | 1 | 69.5 | 98.0 | 2.40 | 22.9 |
| Global Hawk UAV | 45af6c107de65a2a9bcd | 2 | 68.8 | 85.7 | 1.99 | 26.7 |
| Pickup truck cap | cloud aa64f33 (was 5bf0bb5603c92c872703: 0 drones, 55.7 %) | 1 | 63.1 | 100.0 | 3.15 | 15.7 |
| Ship hull block | f77a06c352d951423161 | 2 | 42.7 | 77.6 | 3.21 | 28.0 |
| Boeing 787-10 | 56e00da482b38f7216a6 | 2 | 36.2 | 86.9 | 2.11 | 25.9 |
| Process vessel | a6d3e53d9ee610fc7b45 | 2 | 36.1 | 82.2 | 2.34 | 23.7 |
| Patrol vessel | 7f9c7b4b42cfd32c8729 | 2 | 33.9 | 66.6 | 2.38 | 21.8 |
| Space Shuttle orbiter | 0425b87862dbc2f6cb7f | 2 | 32.6 | 71.3 | 2.86 | 19.3 |
| Welded battery tray | cloud aa64f33 (was 6c18a78529b0eeb66949: 0 drones, 32.4 %) | 1 | 64.6 | 99.2 | 2.92 | 13.0 |
| Crawler-transporter | d263729d8a280a64e6c1 | 2 | 7.7 | 40.4 | 2.57 | 28.6 |
| Steel truss bridge | ec53ff125fb14d2b5593 | 2 (Spot no stops) | 0.8 | 1.8 | 2.81 | 23.2 |

Reproduce a row: `uv run --locked python -m hangar.pipeline scan --stage ground-drone .local/objects/<case>/model.stl --x X --y Y --yaw YAW` with the placement a pose from `config/cases.toml`, at c436e50. The one-drone floor (bbaa67a, after the freeze, Corey 14:14 PT; aa64f33 makes that lone drone finish by Spot's planned return) changed the three 0-drone rows. They were rerun in Claude's cloud container at aa64f33 with the same pose, seed and 200,000 samples; scan times are unchanged and 0 contacts. A first rerun without the return cap (bbaa67a) filled the pack: truck cap 63.9 % at 25.0 min, air compressor 78.9 % at 24.6 min.
