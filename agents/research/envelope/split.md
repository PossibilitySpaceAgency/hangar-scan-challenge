# Floor candidates and scan coverage · 18 December 2026

**Distant pink cells fell from 3,772 to 222.** Across ten workpieces, the bottom layer had 4,987 candidates before review and 1,210 after. A distant cell has its centre at z = 0.25 m and more than 1 m from the closest object triangle. This distance is an offline diagnostic. Some air inside a large shell can also meet it.

![Top-down floor candidates before and after camera review for the ten workpieces](split.png)

| Workpiece | Floor before → after | Distant before → after | Surface in pink before → after | Fixed TLS 3 mm | Fixed TLS 100 mm |
| --- | ---: | ---: | ---: | ---: | ---: |
| air-compressor | 34 → 17 | 11 → 0 | 100.000% → 100.000% | 10.49% | 99.44% |
| b787 | 3101 → 330 | 2814 → 180 | 100.000% → 100.000% | 19.84% | 95.64% |
| battery-tray | 43 → 26 | 12 → 1 | 100.000% → 100.000% | 6.77% | 97.12% |
| concave-machine | 97 → 64 | 25 → 1 | 100.000% → 100.000% | 7.72% | 96.86% |
| global-hawk | 620 → 148 | 475 → 30 | 100.000% → 100.000% | 13.00% | 84.99% |
| hull-block | 824 → 441 | 368 → 5 | 99.950% → 99.950% | 7.20% | 95.40% |
| industrial-arm | 34 → 18 | 13 → 0 | 100.000% → 100.000% | 9.97% | 97.01% |
| marine-propeller | 65 → 46 | 12 → 0 | 100.000% → 100.000% | 14.83% | 97.69% |
| nacelle-inlet | 104 → 72 | 28 → 4 | 100.000% → 100.000% | 15.91% | 96.66% |
| truck-cap | 65 → 48 | 14 → 1 | 100.000% → 100.000% | 13.00% | 100.00% |

## What was held fixed

- Replayed the saved camera masks and installations for `suite-*-tls25-a` on placement a. With the same calibration and map, the original envelope classes equal both new planning arrays cell for cell. Survey regions and scan target files matched. The revised estimate uses two registered views in which every sampled ray through a cube reaches its entry and the surrounding 7 × 7 mask patch shows no change. That only moves the cell to unresolved.
- Compared ground plans, fleet decisions, residuals and initial drone plans under the original joint platform configuration before and after the split (4b44bed and cc61860). All ten matched byte for byte, including three cases with no drone plan. The subsequent 383a915 reads structural exclusions from survey. Those exclusions are identical because only candidate → unresolved changed. Later route policy edits are outside this comparison.
- Regenerated both fixed scanner plan rounds with saved poses and 25 mm target spacing. Re-fused the saved returns and compared each PLY by SHA-256. Identical plans and clouds allow one pair of coverage scores per row, from the baseline 200,000-sample Judge. [Counts, scores and cloud hashes](split.json) record the comparison. This checks for regressions at that spacing. Absolute 3 mm coverage remains low.
- Evaluated both envelopes separately using the same 50,000 surface draws per case with `derived_seed(7, "judge")`. Judge excludes samples below the floor. All scored samples stayed candidate or unresolved. Mesh data enter only evaluation.
- No new mobile sorties or contact measurements. Test placement b with the fleet policy held fixed and compare trajectories, contacts and both coverage scores before changing any margins. A previous mast trial on b moved a real surface cell to unresolved, which is why motion clearance remains conservative.

## Prompt for Claude

> Codex landed the floor fix in hsc.envelope/2. Use cls and regions for the pink object estimate, survey and survey_bounds for targeting and fusion, and clearance for motion checks. Two clean camera views can demote a floor voxel to unresolved. Never turn that demotion into permission to drive or fly there. Preserve the v1 fallback for saved runs. See agents/research/envelope/split.md for the ten paired comparisons. When comparing route changes, hold the camera inputs and fleet policy fixed and report both coverage thresholds and contacts separately.
