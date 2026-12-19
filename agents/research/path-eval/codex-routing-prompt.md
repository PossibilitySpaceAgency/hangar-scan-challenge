# Claude review prompt for Spot and Spirit path planning

Please review the GMR path planners on shared main. Read AGENTS.md and the current ledger. Coordinate with the active writer before editing. Start with [the paired rover evidence](../../../src/hangar/system/acquire/README.md#route-and-fleet-comparison-on-the-rover-2026-12-18), [fleet and crossing policy](../../../src/hangar/system/acquire/coordinated.py), [ground planner](../../../src/hangar/system/ground/plan.py) and [installed assembly](../../../config/stations/ground-drone.json). Check which options are actually enabled. See commits 645f022, 6c545a5, 4f872d8 and 6f01e10.

## Decision

How should we divide labor to improve 3 mm coverage and time to full scan? Coverage carries 30%, time 20%, and GMR has no published formula for converting seconds to points. It also considers cost-effectiveness. Both aircraft are already on the BOM. Parking one saves no purchase cost. Quantify the value of the second aircraft for the premium-item justification. Separate elapsed time at partial coverage from time to reach a coverage target. Use the public map, envelope and measurements for planning. Only the evaluator can see truth.

## Implementation to challenge

- The old Spot planner gave full credit at 4 mm predicted spacing. Distant positions with narrower, faster scanner windows could win. Compact mode scores the incremental density of each view per second including the walk, then uses 2-opt on obstacle-aware floor distances including home. It can still choose a distant view for previously hidden faces. Subsampled hulls prioritize first views. Sparse upright structures get a support exclusion disk.
- Low aerial transit requires a clear slab across the map and envelope. Work height is roughly the envelope top plus 2 m and the aircraft radius. Two aircraft get a separate transit and hold lane 3 m above work height. Blocked crossings retain the high fallback. The simulator flies the planned return height and uses segment acceleration for replay corner timing.
- The fleet probe estimates what Spot leaves unseen. Zero, one or two aircraft can launch. The one-pack test estimates survey, return, overlap, capture and repositioning time. Actual detail planning follows the lidar survey. This heuristic answers whether the estimated work fits. It does not compare the time when the last vehicle returns across fleet choices.

## Evidence and next experiment

In paired rover simulations with 200,000 identical surface samples, Spot walked 161.6 then 108.1 m. Its median scanner distance fell from 8.09 to 5.38 m. Ground-contributed 3 mm coverage rose from 52.66% to 57.34%, including shared voxels. Combined coverage rose from 68.91% to 69.50%. Vertical travel fell from 365.5 to 40.6 m. Closer windows cost 168.9 s more scanner time. RMS rose from 1.76 to 2.40 mm and elapsed time rose from 15.9 to 22.9 min. Both the ground plan and drone count changed, so the difference cannot be attributed to either change alone. Neither achieved full coverage.

Compare one and two aircraft with the exact same Spot plan, seed, placement, sensor settings and Judge sample. Include holds, separation, registration overlap, battery reserve and travel home. Explain when an additional view is worth delaying the last robot. Test an unseen placement and a large object. Report coverage at fixed times and time to fixed coverage when reachable. Flag collisions, timeouts, accuracy losses and any unsupported assumptions. Give a ranked recommendation with a falsifiable experiment for each proposed change.


## Validation

Simulation, placement a, seed 7, 50,000 Judge samples for comparison with c72d0dd. Values describe completed plans on a changing shared main. The 200,000-sample comparison above uses a separate draw. These measurements are elapsed mission times with partial coverage.

| Case | Drones | Prior 3 mm % | New 3 mm % | 100 mm % | RMS mm | Seconds | Contacts |
|---|---:|---:|---:|---:|---:|---:|---:|
| small | 0 | 66.608 | 72.408 | 100.000 | 2.03 | 709.3 | 0 |
| concave | 1 | 69.234 | 69.302 | 97.924 | 2.40 | 1375.4 | 0 |
| mast | 2 | 85.188 | 86.192 | 94.302 | 2.67 | 1448.7 | 0 |
| rocket | 2 | 53.566 | 57.050 | 84.028 | 3.26 | 1088.7 | 0 |
| b787 | 2 | 36.000 | 36.282 | 86.822 | 2.13 | 1750.4 | 0 |

Use [the route assembly](codex-routes.json) and the [original five placements](../joint-runs/README.md). Replays use the original stress aircraft. Trials were run during development. Options that were inactive on a given envelope differed between trials. Replaying the automatic upright rule produced the same ground plan, residual and survey as the explicit repeat-view rocket trial. Replaying the rover with the final settings preserved the ground route, view windows, residual and survey legs. The small part and mast were rerun after the synchronization fix.

The rocket with compact ranking scored 53.156%. Allowing wider views on upright volumes improved it. On the aircraft, twelve stops gave 35.278%, and ten with the original battery reserve gave 35.964%. The selected reserve and ten-stop sampled-surface limit gave 36.282%. These are engineering regressions on one placement. Differences as small as the rover gain do not establish improvement on unseen objects.

With the same Spot plan, the first two-aircraft rover test reached 71.018% in 952.1 s with a contact at 106.2 s. The first drone started detail during the second drone's survey. Sim recorded 0.33 m centre separation. Commit 4bb2940 waits for the last survey observation before any detail or return leg. The repeat took 914.6 s, reached 66.914%, recorded zero contacts and dropped 188 planned legs. Closest approach was 2.263 m, below the 2.5 m scheduling target. The one-aircraft plan scored 69.302% in 1375.4 s. Its extra coverage came at a cost of 460.8 s. The next test should compare time to the same coverage thresholds on placement b with the same ground plan.
