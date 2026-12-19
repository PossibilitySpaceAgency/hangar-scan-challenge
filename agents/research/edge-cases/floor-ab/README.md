# Floor-support patch A/B (12/18 ~12:10 PT)

Up: [edge cases](../)

`agents/research/path-eval/handoff/floor-support.patch` applied to c7d08e4 (not committed). "off" = stage config with `ground.floor_support_min: 0`, "on" = default 4. Same commit, seed 7, Judge 50k, one run at a time. `results.txt` holds the numbers; each folder holds summary.json and score.json.

| Case | 3 mm off → on | Contacts off → on |
|---|---|---|
| near wall (38, 0, 0) | 48.85 → 48.85 % | 0 → 0 |
| flat plate (-15, -12, 40) | 37.35 → 39.46 % | 3 Spot-object → 0 |
| small-part a | 72.33 → 72.33 % | 0 → 0 |
| concave a | 69.09 → 69.09 % | 0 → 0 |
| mast a | 84.89 → 85.01 % | Spot-object (0.60 m, station 11) + drone-crane → drone-crane only |

Verdict: **keep**. The patch removes every Spot-object contact seen and costs nothing. Codex's 11:32 PT near-wall drop (51.8 → 48.7 %) is identical with the patch off, so other changes on main caused it, not this patch. Still open (not the patch): drone-2 airframe touches the crane girder by 9 mm at (-14.69, 5.02, 20.75), t 479.9 s, mast a, both arms.
