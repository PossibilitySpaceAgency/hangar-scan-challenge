# Independent ground and drone planner review

Reviewed the [spec](planner-spec.md) against a8efd3c on Dec 18. The baseline is the
[recorded c72d0dd gate](../joint-runs/README.md). All percentages below are simulation
measurements from our own Judge. A saved placement says little about an unseen one.

## Decision after the five-case check

**Keep [Guard](codex-guard.json) opt-in. It fails the idle-time requirement.**
The [comparison](codex-results.json) uses the same config, placement a, seed 7
and 50,000 samples for all five. The checker confirmed the recorded case
identities and sampling. Every score and time target passed. There were no
logged contacts or unresolved schedule conflicts. The longest mission left
81.1 seconds. Summed drone vertical travel fell from 1,572.2 to 1,298.9 m.
Stationary transit rose from 285.29 to 401.40 drone-seconds. This proxy
counts repeats of the same position during transit, including waits after
avoidance. It excludes scan dwell. Vertical travel comes from eval_paths.py.

| Case | 3 mm target % | Measured % | Mission s | Vertical m | Stationary s | Closest drone pair m | Closest Spot to drone m |
|---|---:|---:|---:|---:|---:|---:|---:|
| Small | 70 | 70.366 | 723.3 | 0 | 0 | No flight | 2.134 |
| Concave | 69 | 69.602 | 916.8 | 365.4 | 174.29 | 2.511 | 2.279 |
| Mast | 85 | 86.298 | 1448.7 | 219.3 | 140.74 | 1.209 | 1.741 |
| Rocket | 53.566 | 57.050 | 1084.3 | 267.6 | 84.15 | 2.400 | 2.254 |
| 787 | 36 | 36.282 | 1718.9 | 446.6 | 2.22 | 2.509 | 3.000 |

The 2.5 m planned gap narrowed to 1.209 m on the mast. Sampled contact
checks do not establish continuous clearance. Launch commits varied during
concurrent development. Mast started with the Guard changes in the working
tree before 005bc5d and before the walked-path check in 9d36970. An independent
[Density](codex-density.json) mast run with that check also gave 86.298%,
1,448.7 s, zero contacts and 2.28 m Spot clearance. The other Guard cases
used the updated check. The 787 comparison uses the original reference
mesh and placement, independent of the later object suite changes.

**Next test.** Density cut concave stationary transit from 174.29 to 46.29 s
and removed all 71 dropped captures, but gave 68.630% at 3 mm. Small held
70.366%. Do not pool those scores with Guard. Test [Fill](codex-fill.json)
on concave alone to see whether up to 32 ground stops can recover the lost
coverage while keeping stationary transit under 58 s. The trial stopped
before scoring to reduce Mac load. A separate near-home test should cover
a support disk overlapping the starting cell. See the [passing review](../../audits/handoff-review-codex-planner-2026-12-18-1013.md).
The implementation check passed 314 tests with one slow test skipped.

## What the intermediate trials established

The aircraft penalty affects selection only. The scan charges actual time.
Ten stops without the penalty yielded 33.074%. With the penalty the planner
recovered the reference station locations. Mast clearance alone failed at
2.1 and 3 m. At 4.2 m the planner lost access to home and the empty plan
failed in Sim. Upstream changes 8982d6f and 34844ae address empty missions.

The 45% height disk removed the wire contact, but a drone still hit at
20.75 m (84.472%). The 40% disk with a higher crossing brought back a
ground contact (84.966%). Combining the larger disk, extra stops and
unresolved-height crossing gave the mast result above. These are heuristics
based on public envelope shape. The mast trial preceded 9d36970, which
made the simulator check Spot against drones along walked paths. Its
floor pad rule is also active on newer main. Our optional rule adds a
grid margin and compares alternative final approaches.

On mast, nominal waits were 26 s but stationary transit reached 140.74 s
on executed tracks. Density caps candidate repeated views at
20 per square metre of estimated base target area. Reject a full batch if
either total vertical travel or stationary transit fails to improve, a
score misses, time exceeds 1800 s or a contact occurs.

## Priority by expected 3 mm gain per engineering hour

The estimates are for a first implementation and check, excluding unattended runs.
They are engineering forecasts, not measured hourly rates. A point is one percentage
point of surface within 3 mm. Gains overlap.

| Order | Change | Expected gain on affected cases | Cost | Why |
|---|---|---|---|---|
| 1 | Fleet choice and second views with quality capped at 0.8 | 3–6 points on small, 0–2 on concave and mast | 0.5–1 h | Flags exist. Test their combination and keep Spot for tall shapes with low structure. |
| 2 | Search both departure times before accepting greedy holds | 0–3 points where a strip loses captures | 1–2 h | Keeps the view set and waypoint order. A safe shift can save a climb, an exit wait or a string of dropped views. |
| 3 | Match residuals by normal and distance, verify ambiguous matches against the actual Spot windows | 0–3 points on mixed tops and sides | 2–4 h | A dense side currently suppresses a nearby unseen top. Keep uncertain assignments eligible for both. |
| 4 | Balance strips by feasible capture time, including return | 0–2 points on uneven strips | 2–4 h | Try the current boundary and two neighbouring cuts, then score complete held tours. |
| 5 | Narrow Spot windows while keeping two useful views | 0–1 point if another stop fits | 2–3 h | The first trials used the older 70 s overhead. A narrower sweep can remove observations inside a coarse hull. |
| 6 | Lower local transit and change tour order | Uncertain, prior trials lost coverage and hit another drone | 3–6 h | First verify the whole corridor, holds and both exits. A shorter route alone does not justify this. |

## Findings by failure mode

- **A larger planned separation can produce a smaller gap.** In the 3 m
  [pilot](codex-balance.json), the rocket's second strip dropped 238 captures and
  waited 720 s at exit. Its planned minimum was 1.628 m with one unresolved conflict.
  The mast lost 100 captures and also had one unresolved conflict. Reject that
  configuration despite no contact in those pilot logs. The pad and cross-robot checks
  changed in 231f14f during this pilot, so use new runs for acceptance.
- **Exit and survey conflicts can still fly.** In acquire/deconflict.py, _place accepts
  a conflict on a non-scan leg. The exit branch can retain an unresolved trial.
  _exit_high compares only the return after the climb. The climb itself needs a check.
  _gap samples at 0.25 s. Time stamps delay an early vehicle but cannot catch a late
  one. The simulator also interpolates some corners by distance while the planner
  charges acceleration on each segment. Keep checking actual tracks.
- **The ladder optimizes before scheduling.** acquire/drone.py chooses a dense
  uncut tour, then _hold drops the last 5% when the return misses the budget.
  budget_cut adds the number of trim iterations to the number of removed legs.
  Count legs consistently. Equal target counts in partition ignore blocked stances.
  Its zero-target branch returns only one strip even when two drones need to return.
- **Reach and ownership disagree.** ground/plan.py uses 6 m for sides. fleet.py
  and aerial/plan.py use 5 m. residual_targets suppresses the nearest spatial
  match regardless of normal, range, actual window or whether a pose was rejected.
  The residual is a plan, so the acquisition stage cannot yet verify completed work.
- **The ground route is locally greedy.** _greedy_budget estimates the walk by
  distance to the nearest selected stop, tries only eight picks and permanently
  blocks failed insertions. A station can become cheaper after a later tour changes.
  _tour uses nearest neighbour including a final return without optimizing that
  edge. Score insertions with both adjacent legs and the home edge. Reuse grid
  searches while the traversable mask is identical. visibility and quality repeat
  raycasts, and fleet.choose can plan the same all-face mission twice.
- **Height has safety dependencies.** _route_over checks the horizontal crossing
  but can exceed the height checked by the stance's sky column. The all-role _route
  can return a failed climb and lacks map and free-space checks. The trial disables
  the drones-only branch with ground_min_share zero. Avoid lowering hold heights
  until vertical segments and return paths are explicitly validated.
- **Clock mismatch.** The nominal usable pack is 1,824 s. Cameras add 2 s to the
  slower mission. The gate's 787 took 1,819.5 s. The [stagger trial](codex-stagger.json)
  allows 1,797 s for Spot and 1,794.36 s for drone planning. Actual elapsed time
  remains the acceptance measure.

## What changed

The [joint adapter](../../../src/hangar/system/acquire/coordinated.py)
delegates drone scheduling to the original stage unless drone.stagger_strips is enabled for two
nonempty detail strips. It compares the original schedule with delaying either
strip in 2 s steps up to 180 s, through return and landing. Between each pair of
successive corner times it projects the origin onto the relative motion segment.
This also tests the waiting and parked positions. A direct shift must pass the
existing scheduler without a climb, hold, unresolved conflict or dropped capture.
It can spend extra time only to restore captures or address a conflict.
If no shift fits and the original plan includes a climb or unresolved conflict,
the planner tries giving the other aircraft priority. This second option uses
the existing sampled check, allows holds and climbs, and rejects lost captures
and unresolved conflicts. The search
uses public survey estimates, and never uses the uploaded object or a score.
It is open loop. It does not repair an unsafe incumbent when no alternative fits.

The [window diagnostic](codex-windows.py) measures the time difference at the same
stations if each sampled hull face retains its two best spacing-based views, with
a 3° margin. Unassigned stations keep their full window. No raw cloud or residual
is changed. It tests the size of the opportunity, without claiming a score gain.

## Five-case measurement after the scanner timing change

[Policy](codex-policy.json) uses 2.5 m planned separation, whole-strip scheduling,
automatic fleet selection, a 0.8 quality cap and first views on undersampled
hulls. Placement a, seed 7, 50,000 samples. Vertical travel is the sum for
both aircraft from tools/eval_paths.py. Stationary seconds count adjacent
identical positions starting in transit in motion.json, excluding deliberate
capture dwell. This is a proxy for idle time. The reference predates the
cross-robot check, so the old log cannot establish an absence of such contacts.

| Case | Reference 3 mm % | Trial 3 mm % | Mission s | Contacts | Vertical m before → after | Stationary s before → after |
|---|---:|---:|---:|---:|---:|---:|
| Small | 66.608 | 70.366 | 723.3 | 0 | 241.5 → 0 | 12.01 → 0 |
| Concave | 69.234 | 69.602 | 916.8 | 0 | 358.9 → 365.4 | 62.28 → 174.29 |
| Mast | 85.188 | 86.974 | 1066.4 | 1 | 262.0 → 202.8 | 18.21 → 2.03 |
| Rocket | 53.566 | 57.594 | 1084.3 | 1 | 269.3 → 267.6 | 190.54 → 84.15 |
| 787 | 36.000 | 32.542 | 1786.1 | 0 | 440.5 → 426.4 | 2.25 → 2.23 |

**Reject.** Total vertical travel fell 310 m and stationary transit fell 22.59 s.
Keeping both drones home on small accounts for most of the vertical saving.
The concave mission got worse on both measures. Its scheduler dropped 71
captures. Spot hit a mast support at station 11. On rocket, a 72 s delayed
departure cleared the aircraft pair (2.400 m measured minimum), but Spot
passed within 0.793 m of a landed drone at 738.5 s. A successful separation
report between the aircraft misses this conflict. A planned gap is not a
guaranteed executed gap.

The scanner changed from 70 to 10 s fixed overhead per stop in fc1d42d.
The earlier [stagger](codex-stagger.json) runs yielded 72.384, 70.540,
85.812, 58.304 and 30.874% in table order, with zero recorded contacts.
The mast still lost 227 captures. Keep these as historical diagnostics.
During the policy batch bf19bca also capped candidate targets times views at
700 for densification. This affected concave and subsequent runs. The earlier
mast asked for 767 × 3 potential views but planned only 307 legs after
rejections and scheduling. Apply a memory limit to feasible captures across
both strips before accepting a denser plan. Keep a separate bound on planning
work. The base rung currently bypasses the densification limit.

At the policy stops the window diagnostic yielded mean savings of 3.44,
3.79, 3.78, 1.81 and 0.38 s per stop respectively. Even the largest single
saving in this study was 11.73 s. This weakens the case for 20–40 s savings
while preserving two useful views. Keep the current windows.

## Reproduction

Run tools/run_scan.py with the placement from each recorded summary,
`--stage ground-drone --seed 7 --samples 50000 --stage-config CONFIG` and
`--out ROOT/CASE`. Use small, concave, mast, rocket and b787 as CASE names.
Run `.venv/bin/python agents/research/path-eval/codex-check.py ROOT CONFIG`.
The [checker](codex-check.py) verifies placement, object, sampling, seed
and config, and evaluates both motion records. It also rejects unresolved
conflicts and any drop below the saved score, a stricter comparison on
concave and mast than the rounded thresholds. A nonzero exit means the
batch failed or could not be evaluated. The experimental flags added here
remain off in the submission config. Other threads changed fleet and
scanner defaults during testing.
