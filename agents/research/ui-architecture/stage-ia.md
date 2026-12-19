# Stage IA and Coverage views: proposal for Corey, then the Codex prompt

Status: proposal, 2026-12-17 ~13:35 PT, Claude camera-eval thread. Corey reviews before Codex builds. Panel internals (groups, typography, pills) belong to the selection-panel spec: `/mnt/project-files/ui/selection-panels/codex-prompt.md` and `selection-panels-fr.md` §2a/§2b. This page owns only the stage tree and the Coverage views.

## 1. Stage tree

```
[ Scene > Envelope: Sensors · Placement · Coverage · Run > Scan: Sensors · Platforms · Motion · Cloud > Score ]
```

| Super-stage | Sub-stage | Question | Notes |
|---|---|---|---|
| Scene | — | What are we searching, and what is in the way? | Unchanged |
| **Envelope** (find the object) | Sensors | Which cameras and lenses? | Today's Sensors stage, camera modality only |
| | Placement | Where do they go? | Layout picker (best8_corners, multiview8, multiview8c03), mounts, site mods |
| | **Coverage** (new) | What does each camera paint, where do views overlap, what does the hangar hide? | Views in §2. Design-time, empty hangar, no object |
| | Run | Given only the images, where could the object be? | Today's Envelope stage |
| **Scan** (capture the surface) | Sensors | Which scanners? | TLS, mobile lidar, structured light, from the catalog |
| | Platforms | What carries them? | Fixed, crane, ground robot, drone (framed `sim.platforms`) |
| | Motion | Where do they go, and in what order? | Stations or trajectories, collisions, battery (framed `system.planning`) |
| | Cloud | What did we capture? | Fused PLY, provenance, gaps |
| Score | — | How did it do against truth? | Adds an **Exposure** overlay (offline truth, §2.4) |

Why: Sensors, Placement and Coverage form one decide-and-check loop for the cameras. A choice of sensor only means something once you see what it covers from where it is mounted. Scan repeats the same loop for scanners and adds motion. The stage strip shows super-stages, and the active super-stage expands to its sub-stages.

## 2. Coverage sub-stage views (data on main, from `runs/design/<layout>/`)

1. **Painted surfaces.** The hangar mesh is drawn as `painted.npz` points. Colour by `views` (overlap count 0–5+), or by one camera: selecting a camera lights up the samples where `mask` has its bit set. The results panel lists, per camera, the m² painted (`stats.per_camera_m2`), the overlap histogram in m² (`stats.overlap_area_m2`) and **floor seen by ≥2 roof cameras** (`stats.floor_roof_views_ge2_pct`, the top-down overlap check).
2. **Overlap / multi-view volume.** Slices or voxels from `multiview.npz`, with a selector for `min_probe_views` (worst direction), `up_views` (top-down) or `probe_views[d]` (one of 14 named normals). Headline numbers: `stats.probe_ge{1,2,3}_pct` and `stats.up_ge2_z_le_12m_pct`.
3. **Hangar occlusion.** `cell_class` (seen, hidden by hangar, out of frame) and `lost_views`, coloured by `main_blocker` part. Report from `occlusion.json`: `hidden_by_hangar_pct`, `below_3_views_because_of_hangar_pct`, and a `by_part` table.
4. **Exposure (Score only, labelled offline truth).** `runs/cases/<case>/<pl>/exposure.{json,npz}`: object surface samples with `mask`, `views` and `mask_without_hangar`; `stats.unseen_because_of_hangar_pct`; `stats.bounding_box_occlusion` (the occlusion report for the object's box).

Compare mode shows two layouts side by side with the deltas.

## 3. Sensors toolbar placeholders (disabled, tooltip names the roadmap item)

Modality (camera · TLS · mobile lidar · structured light) · Shortlist · Lens and mode · **Optics fit** (GSD at range, FOV, from catalog) · **Trade table** · **Comparator** (optional framed module: sensor/platform side-by-side on the same coverage metrics) · **Price confidence** (from the catalog tiers) · **Calibration check** (`system.calibration`, planned) · **Sim profile** (noise and derate, Codex `sim_profiles.toml`).

---

## Codex prompt (send after Corey approves §1–§3)

You own `ui/`, `src/hangar/ui/` and `tests/test_ui*.py`. Read this file and the selection-panel prompt (`ui/selection-panels/codex-prompt.md`) for the panel internals.

1. **Endpoints** in `src/hangar/ui/server.py`, following the existing coverage routes:
   - `GET /api/multiview/<layout>` → `runs/design/<layout>/multiview.json`; `GET /api/multiview/<layout>/<array>.bin` serves arrays from `multiview.npz` (same `X-Dtype`/`X-Shape` headers as coverage).
   - `GET /api/painted/<layout>` and `/api/painted/<layout>/<array>.bin` → `painted.{json,npz}`.
   - `GET /api/occlusion/<layout>` → `occlusion.json`.
   - `GET /api/exposure/<case>/<placement>` and `.../<array>.bin` → the case's `exposure.{json,npz}`. Serve them only to Score, labelled offline truth.
   - The JSON `arrays` key lists every array with its dtype and shape. Bitmasks are uint32, and bit k is camera k in installation order. Producers: `tools/design_study.py <installation.json>` and `tools/exposure.py --case C --placement P --installation I`.
2. **Stage strip**: super-stages with sub-stages as in §1. Sub-stages that don't exist yet are present but disabled, with a tooltip.
3. **Coverage sub-stage**: the four views in §2, a camera selector (one, several or all) and a layout compare.
4. **Sensors toolbar**: the placeholders in §3, disabled, each with a tooltip.
5. Gate: `npm run check --prefix ui` on real data from `runs/design/{best8_corners,multiview8c03}`. Handoff entry in `.local/COLLAB.md`.
