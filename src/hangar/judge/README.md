---
id: judge
part: judge
stage: score
status: experimental
track: core
owner: codex
inputs: [envelope, object mesh, private run data]
outputs: [score, model coverage]
depends_on: [artifacts, kernel, site]
spec: ../../../docs/design.md#acceptance-checks
serves: [ENV.COV, ENV.COV.truth, ENV.RUN.truth, SCORE, SCORE.case, SCORE.time, SCORE.coll, SCORE.env, SCORE.curve]
tests: [tests/test_judge.py, tests/test_path_planning.py]
---
# Judge

Up: [hangar](../) · Spec: [design § Acceptance checks](../../../docs/design.md#acceptance-checks) · [design § The firewall](../../../docs/design.md#the-firewall)

**Children.** [cloud](cloud/README.md): the final-cloud Judge (3 and 100 mm coverage, RMS, per component). `paths.py` grades robot paths per run (time, climbs, oversampling, tour waste, each platform's marginal 3 mm gain; `tools/eval_paths.py`, [path-eval](../../../agents/research/path-eval/README.md)).

**Purpose.** Score the envelope against offline truth. Nothing here feeds back into Design or System.

**Contract.** In: an `Envelope`, the placed object mesh (world metres) or none for the empty hangar. Out: a JSON-able dict, written as `score.json` by the case runner.

**Behavior.** Samples 50,000 area-weighted points on the true surface and looks up the class of the cell holding each. Reports the surface share per class, the share retained (candidate or unresolved), true cells, candidate precision and candidate cells divided by sampled surface cells, regions touching the object, and volumes. For the empty hangar it reports candidate volume as false positives.

**E3 by group.** Envelope metric v2 applies the existing 99.9% floor to aggregate retention and each mesh component (vertices rounded to µm, connected by shared vertices). Groups with fewer than 1,024 samples get a separate 2,048-point area draw. An optional Judge-only `thin_features` mapping supplies a list of zero-based triangle indices per label for independent 2,048-point draws. No labels means no feature-level evidence. A group without samples above the floor cannot pass. These checks are sampled, not proofs of survival. They never alter the global draw. Old unversioned reports use `candidate_to_true_volume` for the cell ratio now called `candidate_to_surface_cells`. Their region and retention checks are not comparable.

**Model coverage** (`exposure.py`, D25). Samples the true surface every ~0.15 m and gives each sample a camera bitmask (front side, ≤ 75° incidence), with and without the hangar as occluder, plus bounding-box occlusion on the empty hangar. `run_case.py` writes it as `exposure.{json,npz}` beside `score.json`; it is shown in the UI labelled truth.

**Owns.** E3 (surface retained ≥ 99.9 %), E5 (retained, open space below half the search volume, at least half the true surface in candidate cells; empty hangar has no candidates). E2 is exercised by the fault cases.

**Limits.** Cell-level: a sample inside an EXCLUDED cell (within the structure margin) counts as lost, which flags S2 problems rather than hiding them. A region receives credit only when its 26-connected candidate cells intersect sampled surface cells. No bounding-box credit.

For evaluation only, the case runner also requests `score.npz`. It pairs the above-floor area samples used in the aggregate score (`points`, world metres) with `class` (envelope code, −1 outside the grid). Both arrays are empty for an empty scene.
