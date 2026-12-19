# Envelope → scan planning contract: `hsc.scan_targets/1` (proposal)

Owner of the contract: Claude CE (Envelope milestone). Producer: System, `src/hangar/system/scan_targets` (E-5; E-6 reach and E-7 gaps landed 12/17 by Claude EH). The prototypes in this folder are kept for the record. Consumers: the ground-robot and drone platform threads, and the Scan stage UI.

**Truth-free.** Built from System's envelope, the installation and the hangar map only. Planners may read it at test time.

## File

| Key | Content |
|---|---|
| `frame` | Hangar map metres, z up, floor z = 0 |
| `installation`, `envelope` | Layout name; envelope grid (`origin_m`, `pitch_m`, `shape`), volumes by class, and the `envelope.npz` file with per-cell `cls` (0 excluded, 1 ruled out, 2 candidate, 3 unresolved) |
| `keep_out` | Classes a platform must not enter (candidate and unresolved) and a margin in m. Collision planning uses the envelope grid inflated by the margin, plus the map |
| `regions[]` | Candidate components: `id`, `cells`, `volume_m3`, `bbox_min_m`, `bbox_max_m`, `centroid_m`, `mean_support`. After E-1, small ghost regions become unresolved |
| `patches[]` | Candidate boundary faces in 2 m bins per face direction: `centroid_m`, `normal` (axis unit vector, outward), `area_m2`, `faces_toward` (`known_empty`: next to ruled-out space, so likely a real outer surface; `unknown`: next to unresolved space), `camera_views` (fixed cameras that see it within 75°), `uncertainty` (`high` when it faces unknown space or has fewer than 2 views), `access`, `viewpoint_hint_m` (centroid + normal × 2.5 m), `viewpoint_free` (that point is ruled-out space at least 0.5 m from structure), `priority` (area × 2 when uncertainty is high), `id` |
| `gaps[]` | Unresolved components touching a candidate, cut into 8 m tiles (E-7) so that no gap spans the hall: `volume_m3`, `contact_m2` (faces shared with candidate), `centroid_m`, bbox, `access`, `rank` (by contact, then volume). These are spaces that only a moving sensor can settle |
| `value_by_assign` | Total patch `value` per assignment (ground, air, explore) |
| `params` | Bin size, standoff, ground reach, gap tile size, and the reach ranges, heights, clearance and value rule |

**Reachability, assignment and value (E-6; prototype `reach_prototype.py`).** These are added to every patch:
- `reach: {ground, air}` gives the best viewpoint found for each platform class, or null if there isn't one. A valid viewpoint sits within 60° of the patch normal. It is in known-empty envelope space, at least 0.5 m from the map, and has a sight line that crosses only known-empty cells and no map triangle. Ground: Spot + Trimble X9 (D32), sensor at 0.85–1.15 m on the floor, or 6.85–7.15 / 12.85–13.15 m on the catwalk decks (within 1.95 m of a wall), at 1–10 m from the patch. Air: drone + MotionCam-L, anywhere above 0.8 m, at 1–3 m.
- `reach.ground_coarse` is a second tier for 100 mm-class views. It gives the most head-on deck station (7.0 or 13.0 m, every 2 m around both catwalks) within 30 m and 80° of the patch normal, with a clear sight line. `assign` ignores it; it is for planners that trade 3 mm for 100 mm coverage. On the 787 it reaches 46.5 % of boundary area and 60 % of up-facing area, and covers 32 % of the value assigned air or explore. This agrees in direction with the ground thread's Sim (decks alone: 78.7 % of the true surface at 100 mm, 14.6 % at 3 mm).
- `assign` is `ground` if a ground viewpoint exists, else `air`, else `explore` (the patch faces space nobody may enter yet). The drone therefore gets what the ground robot can't reach, rather than a cut by height.
- `value = area_m2 × 1.5` when uncertainty is high, else `area_m2`. Planners rank sorties by value per Wh, using their own travel and battery model. `params` records the ranges, heights and clearance.

Measured on recommended, placement a, with E-1 and E-7 (share of value, ground / air / explore): 787 39 / 44 / 17 %; concave machine 63 / 35 / 3 %; rocket by the wall 29 / 49 / 22 %; small part 80 / 20 / 0 %. System places ground viewpoints at the sensor heights in 16 azimuths × the ground ranges, since the scanner tilts; the prototype (26 fixed directions, before E-7) gave 25 / 57 / 18 % on the 787; most of the shift is side patches off the 0.85–1.15 m band that got no ground view, the rest is E-7 changing which patches face unknown space. The best viewpoint is the most head-on, less 0.01 per metre of range.

**Access hints.** These are the old height-based hints. `assign` supersedes them. `under` = normal points down, so view from below (a low ground sensor). `overhead` = normal points up (a drone, or a roof sensor). `ground` = a side face at z ≤ 2.5 m (a ground robot's mast). `elevated` = a side face above 2.5 m (a drone, a lift or a tall mast). These are hints for allocation, not plans.

## Measured on multiview8c03, placement a (prototype)

| Case | Patches | Area m² by access (under / overhead / elevated / ground) | High-uncertainty area | Viewpoint free |
|---|---|---|---|---|
| b787 | 4,948 | 992 / 1,892 / 1,836 / 1,398 | 1,442 m² | 56.5 % |
| concave-machine | 90 | 1 / 28 / 0 / 54 | 6 m² | 36.7 % |
| rocket-stage-wall | 484 | 34 / 54 / 450 / 34 | 201 m² | 53.7 % |

Read for platforms: on the 787, about a third of the boundary area is overhead or under (drone and low ground robot respectively), and the large elevated share is wing and fuselage sides above 2.5 m. The rocket by the wall is mostly elevated, which is drone work.

## Limits (prototype)

- The patches are the envelope boundary, not the object surface. The envelope is a loose hull (candidate ÷ true about 4 on the 787), so real surfaces lie inside the patches. A planner should treat a patch as a direction to look from, not a surface to range.
- Axis-aligned normals only. Bins are 2 m.
- Gaps are cut into 8 m tiles, not by line of sight. A tile can still hold two separate pockets of one component.
