# Envelope milestone: artifacts for the UI and the scan stage

Owner: Claude CE. Every JSON lists its arrays under `arrays`, with dtype and shape. Bitmasks are uint32, and bit k is camera k in installation order. `runs/` is gitignored, so generate the files, which takes seconds per command:

```
uv run --locked python tools/design_study.py config/layouts/{best8_corners,recommended}.installation.json
uv run --locked python tools/run_case.py --case b787 --placement a      # any case and placement (D25)
uv run --locked python agents/research/envelope/scan_targets_prototype.py runs/cases/b787/a
```

| File | Schema | State | Use |
|---|---|---|---|
| `runs/design/<layout>/coverage.{json,npz}` | `hsc.coverage` | Stable | Views per cell, GSD |
| `runs/design/<layout>/multiview.{json,npz}` | `hsc.multiview/1` | Stable | Full-grid `probe_views` (14 × nodes), `min_probe_views`, `up_views`, `camera_mask`, `up_mask`, `cell_class` (0 seen, 1 hidden by hangar, 2 out of frame, -1 outside), `lost_views`, `main_blocker`; `stats` |
| `runs/design/<layout>/painted.{json,npz}` | `hsc.painted/1` | Stable | Map surface samples: `points`, `normals`, `part`, `area_m2`, `mask`, `views`; `stats.per_camera_m2`, `overlap_area_m2`, `floor_roof_views_ge2_pct` |
| `runs/design/<layout>/occlusion.json` | `hsc.occlusion/1` | Stable | Hangar occlusion %, `by_part` |
| `runs/cases/<c>/<p>/envelope.{json,npz}` | `hsc.envelope` | Format stable; region count changes after E-1 (92 → ~3 on the 787) | Classes, support, regions |
| `runs/cases/<c>/<p>/score.json` | — | Stable; `score.npz` (true-surface `points` plus envelope `class`) coming in E-4 | Envelope against truth |
| `runs/cases/<c>/<p>/exposure.{json,npz}` | `hsc.exposure/1`, truth (D25) | Stable | Model samples: `points`, `normals`, `area_m2`, `mask`, `views`, `mask_without_hangar`; `stats`, including `bounding_box_occlusion` |
| `runs/cases/<c>/<p>/scan_targets.json` | `hsc.scan_targets/1`, truth-free | Prototype until E-5 | What scan planning reads: [scan-targets.md](scan-targets.md) |

Until E-4 lands, draw envelope vs truth by looking up each exposure point's class in `envelope.npz` `cls` (grid in `envelope.json`). Endpoint requests E-2, E-4 and E-5 are in `agents/COLLAB.md` § Envelope milestone requests.

## Cardinal roof cameras (Corey 12/18: "Move roof cams to N, E, W, S", then "don't rotate their fov, just reposition")

`roof_cardinal.py` moves the 4 roof cameras of multiview8c03 to N/S (0, ±33, 24.2 m) and E/W (±38, 0, 30.6 m), aimed at the hangar centre, no roll. Low cameras unchanged. Layout: `layouts/cardinal8_roll0.installation.json` (roll 90 kept for reference, slightly worse).

| Metric | multiview8c03 | cardinal8_roll0 |
|---|---|---|
| Hangar probes ≥3 views (design, 1 m) | 37.2 % | 47.3 % |
| Volume ≥3 views (design) | 92.4 % | 98.6 % |
| 787 a surface ≥3 views (truth) | 44.2 % | 42.8 % |
| 787 b surface ≥3 views | 44.2 % | 42.2 % |
| Rocket a ≥3 / up ≥2 | 22.6 / 4.0 % | 22.6 / 6.2 % |
| Concave a ≥3 | 23.5 % | 22.2 % |
| Mast a ≥3 | 77.0 % | 78.4 % |
| Small part a ≥3 | 54.2 % | 58.7 % |

Verdict: better on the empty-hangar design metric, a wash on real objects (±2 pts). Not swapped into recommended.
