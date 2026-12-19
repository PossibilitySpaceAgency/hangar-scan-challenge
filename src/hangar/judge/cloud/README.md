---
id: judge.cloud
part: judge
stage: score
status: experimental
track: core
owner: codex
inputs: [final PLY, object mesh]
outputs: [cloud score]
depends_on: []
spec: ../../../../docs/design.md#submission-readiness
serves: [SCENE.assume.thresh, SCORE, SCORE.cov, SCORE.rms]
tests: [tests/test_judge_cloud.py]
---
# Judge: final cloud

Up: [judge](../) · Spec: [design § Submission readiness](../../../../docs/design.md#submission-readiness)

**Purpose.** Score the final stitched PLY against the true object surface, the way the challenge says it will be scored. This is the `Score` artifact. It is never the system's own `CoverageEstimate`, and nothing here feeds back into Design or System.

**Contract.** In: the placed object mesh (world metres) and a PLY whose vertex element has `x, y, z` (any other properties are kept as provenance). Out: a JSON dict with schema `hsc.cloud_score/1`. CLI: `python -m hangar.judge.cloud OBJECT.stl CLOUD.ply --out score.json`.

**Behavior.**
- Samples 200,000 area-weighted points on the true surface with a fixed seed unrelated to any Sim seed.
- `coverage_3mm`: share of samples with a cloud point within 3 mm (the brief's rule). `coverage_100mm`: within 100 mm (what the results page reported). Both carry a Wilson 95 % interval.
- `rms_mm`: RMS point-to-mesh distance over points within 100 mm; points beyond 100 mm are counted and excluded, as the brief says.
- Per connected mesh component: area, area-weighted centroid (`centroid_m`), bounding box (`bbox_m`) and coverage at both thresholds for the 50 largest (U7: a viewer can point at the worst-covered parts), and a count over *all* components of those with no coverage at all (and of those too small to get a sample), so a lost wheel or wire can't hide inside an area average.
- Flags non-finite points and points outside the hangar interior. Lists the PLY's provenance fields.
- `coverage_per_rms_pct_per_mm`: the results page's coverage/accuracy ratio.

**Independence.** Uses Open3D point-to-mesh distance and nearest-neighbour search directly. It shares no code with `hangar.kernel`, which Sim and System both use, so a raycaster bug can't make the score agree with itself.

**Coverage map.** `coverage_map.write(folder, mesh, cloud, seed, samples)` re-uses the Judge's surface samples and writes `coverage-map.npz` + `coverage-map.json` (missed area grouped into regions, each with centroid and facing). The pipeline calls it after `score.json` and on rejudge; `tools/coverage_map.py RUN_DIR` rebuilds it for an old run. For a ground + drone cloud (fuse `mask`: bit 1 ground, bit 2 drone), `add_ground_only` scores the points the ground robot contributed to on the same samples and adds `dist_ground_mm` to the npz and `ground_only` (3 mm, 100 mm, missed m²) to the json, for the UI's Spot alone vs Spot + drone view; `iter_ply_xyz(..., where=(field, bits))` does the filtering. Approximate where both robots saw a voxel, since the fused point averages them. Evaluation only: System never reads it.

**Scale.** `score_files` memory-maps a binary PLY and streams it in 250k-point chunks, and each chunk only queries surface samples not yet covered at 3 mm. Measured: 19.3 M points in 15 s at 0.59 GB peak RSS (4 cores), so memory stays flat for any cloud size.

**Limits.** Coverage counts every triangle by area, hidden or not, as the brief does. Mesh components are face-connected, so a part modelled as several touching but unjoined shells counts as several. The PLY parser rejects list properties in the vertex element.
