# Ground + drone cloud fusion (spec and prototype)

Up: [agents/research](../) · Production home (Codex): [system.fusion](../../../src/hangar/system/fusion/README.md) · Inputs: [system.mobile](../../../src/hangar/system/experiments/mobile/README.md), [system.aerial](../../../src/hangar/system/experiments/aerial/README.md), [scan targets](../envelope/scan-targets.md) · Ledger: "Ground + drone cloud fusion (FU)" in [COLLAB.md](../../COLLAB.md)

**Status.** Proposal plus a working prototype (Claude FU thread, 2026-12-17). Not System code: Codex productionizes it per the requests at the bottom. Nothing here is law.

**Purpose.** The submission is one ground robot plus one drone ([D27](../../../docs/design.md#decisions)). This turns the ground robot's TLS scans and the drone's structured-light captures into **one object-only PLY in the hangar world frame**, with per-point provenance, inside the hosting size limits.

## 1. Frames and registration

One frame: the hangar map's world frame (metres, z up). Both platforms tie into it through **one survey control network**: the coded wall targets, the fixed cameras' calibration and any total-station setup are surveyed together, so neither platform defines its own datum. Under D34 the drone's absolute fixes are only 10 mm class, so **the anchor terms below are the drone's precision reference**, not a refinement.

| Block | Pose source | Typical error (sim) | Role in fusion |
|---|---|---|---|
| Ground TLS stations | Wall-target resection per station (weighted Kabsch, 3σ / 6σ check gates) | ≤ 0.6 mm, ≤ 3″ | **Anchor**: held fixed |
| Drone captures | Joint Gauss-Newton: onboard prior, gravity tilt, odometry, tracker fixes (fixed cameras by default per [D34](../../../docs/design.md#decisions), σ 10 mm; total-station prisms only if the smooth-surface test needs them), drone-drone overlap ICP | 1.5–4 mm at the footprint with total stations, 4 mm RMS / 9 mm p95 with cameras only (concave machine) | Adjusted |

**Cross-platform overlap ICP (anchor terms).** Added to the drone's joint adjustment, every pass: for each capture, 300 sampled points, nearest neighbour in the ground cloud (thinned to 4 mm, normals from 16 NN), point-to-plane residual, gated by the same schedule as drone-drone ICP (50 → 4 mm), normals within 32° (|dot| > 0.85), Huber at 2σ with σ = √(0.8 mm² + σ_ground²), at least 30 pairs or the capture is not anchored. Jacobian only on the drone capture; ground poses do not move. Rationale: the ground block is an order of magnitude better determined, and moving it would let drone errors leak into it.

**Why not merge first and ICP after.** Rigid ICP of the whole drone block onto the ground cloud fixes a common datum offset but not per-capture errors; per-capture ICP alone has no gauge on captures with little overlap. Putting anchor terms inside the existing joint adjustment does both: tracker fixes and odometry carry the gauge across captures that never overlap ground, and anchored captures pull the block.

**Overlap is planned, not hoped for.** The access split (D27, ground/drone threads) gives ground the down-facing and side surfaces below ~5 m and the drone the up-facing and high surfaces, with **3–6 m sides scanned by both** (J2). Fusion requires that band: the drone planner must keep ≥ 10 % of captures overlapping ground-owned surface, spread across the object (request FU-4).

**Accept or reject a capture.** A capture whose anchor residual (median point-to-plane RMS) exceeds 3× its σ, or whose anchor correction exceeds 3× its prior footprint σ, keeps its tracker-only pose and is flagged in `fuse.json` (not yet implemented in the prototype; request FU-1).

## 2. Per-point uncertainty

| Platform | σ (1-sigma, m) | Source |
|---|---|---|
| Ground | √(TlsSpec.point_sigma(r)² + (0.5 mm × fit_rms_sigma)²) | `config/sensors.toml` row (derated 1.5×), resection fit |
| Drone | √((noise·(t/t_opt)²)² + (scale_σ·t)² + σ_reg²) | Sensor profile (nominal, public), σ_reg = capture's anchor residual (≥ 0.5 mm), else 3 mm |

## 3. Merge, dedup and thinning

- **Voxel merge.** One output point per occupied voxel (1.5 mm default). Its position is the **inverse-variance weighted mean** of every return in the voxel; its σ is 1/√Σw. Duplicates within and across platforms collapse here.
- **Size budget, and why the voxel is the lever.** Hosting is a standard-4 container (12 GiB RAM, 20 GB disk; `src/hangar/service/README.md` § Hosting). The 3 mm Judge needs a point within 3 mm of every surface sample, so a regular grid can go up to about 4 mm spacing before coverage collapses. On the concave machine the merge voxel costs little at 3 mm (measured, § 6): 1.5 mm gives 49.67 % with 8.9 M points, 3 mm gives 48.79 % with 3.2 M, and 4 mm gives 47.74 % with 1.9 M. The 100 mm score is unchanged. **Rule:** step the voxel up the ladder 1.5, 2, 3, 4 mm until the PLY fits the budget, and never go past 4 mm. The 787's surface (about 5,000 m², from the 138 m² of the 1.5 m slab) at 3 mm is about 0.5 G points. That is about 14 GB with full provenance at 28 B/point, or 6.5 GB as a lean PLY (x, y, z, sensor at 13 B/point) with provenance in a sidecar file. **So the full 787 cannot meet a 70 M point / 2 GB cap at 3 mm coverage; the budget is the 20 GB disk and the download, not RAM** (the merge and the Judge both stream). Default output: lean PLY plus `provenance.npy` (same order) whenever the full-provenance PLY would pass 2 GB; Codex's first G1 787 run already passed 70 M points at 2.5 mm (ledger, R5).
- **Streaming (prototype) and out of core (production).** Each voxel keeps exact partial sums (Σw, Σw·x, best σ and its provenance, count, platform mask), so chunks merge in any order (`merge_stream`). The prototype holds one partial per occupied voxel in RAM. Production spills partials to per-tile files, for example 1 m tiles by key, and reduces one tile at a time.

## 4. Output

Binary little-endian PLY, world metres. The first four properties match the sample `scan.ply` (float x, y, z, uchar sensor) so any reader of the sample reads ours; provenance follows:

| Property | Type | Meaning |
|---|---|---|
| x, y, z | float | Merged position |
| sensor | uchar | Index into `fuse.json` `sensors` (`ground:station-3`, `drone:<model>`) |
| platform | uchar | 0 ground, 1 drone (of the lowest-σ return) |
| scan | uint | Station or capture index |
| ray | uint | Ray or pixel index within that scan (lowest-σ return) |
| sigma_mm | float | Merged 1-σ |
| n | uchar | Returns merged (capped 255) |
| mask | uchar | Bit 0 ground contributed, bit 1 drone contributed |

`fuse.json` beside it: sensors table, per-capture registration report (anchored, residual, correction), voxel used, point counts per platform. Per-sensor pose estimates stay in `poses.json` (`hsc.poses/1`, per scan for the drone).

## 5. Prototype

| File | What |
|---|---|
| `drone_capture.py` | Flies the parked drone experiment (System plan, Sim flight) and saves captures, onboard poses and tracker fixes; truth to `private.json` |
| `fuse_prototype.py` | System side: ground loader with σ, anchor index, drone joint adjustment with anchor terms, world crop/band, weighted voxel merge, provenance PLY |
| `run_fusion.py` | Builds the variants and scores each with the cloud Judge (`hangar.judge.cloud`, 50k samples, seed 7); `--ts-offset-mm` injects a total-station datum fault |

Reproduce (concave machine, placement a):

```sh
uv run --locked python tools/run_case.py --case concave-machine --placement a --out runs/cases
uv run --locked python tools/mobile_run.py --case concave-machine --arch G2 --access ground --envelopes runs/cases
uv run --locked python agents/research/fusion/drone_capture.py --case concave-machine --role overhead --out runs/fusion/concave-machine/a/drone
uv run --locked python agents/research/fusion/run_fusion.py --ground runs/mobile/concave-machine/G2-ground --drone runs/fusion/concave-machine/a/drone \
    --voxels 0.0015,0.002,0.003,0.004 [--fixes cameras] [--ts-offset-mm 5,-4,3]
# 787 slab (about 15 GB RAM peak; the drone flight is 1,686 captures)
uv run --locked python tools/run_case.py --case b787 --placement a --out runs/cases
uv run --locked python tools/mobile_run.py --case b787 --arch G2 --access ground --envelopes runs/cases   # its Judge step ran out of memory here; the System cloud is written first
uv run --locked python agents/research/fusion/drone_capture.py --case b787 --role overhead --crop-x=-0.75,0.75 --target-spacing 0.35 --out runs/fusion/b787/a/drone-x-0.75_0.75
uv run --locked python agents/research/fusion/run_fusion.py --case b787 --crop-x=-0.75,0.75 --ground runs/mobile/b787/G2-ground \
    --drone runs/fusion/b787/a/drone-x-0.75_0.75 --drone-thin 0.0015 --voxels 0.003 [--ts-offset-mm 5,-4,3]
```

The earlier in-memory runs (the "first point per voxel" rows in § 6) came from `run_fusion.py` at ec44850. The current runner streams and merges by weight only.

## 6. Results

Cloud Judge (`hangar.judge.cloud`, 50k samples, seed 7), concave machine, placement a, recommended camera layout. Ground: G2 low-mast AMR, ground access, 8 stations, 6.0 M points. Drone: MotionCam-3D M on the overhead role, total stations on the low catwalk, 125 captures, 10.3 M points. All variants at a 1.5 mm voxel (budget not binding). "Drone share" is the drone-owned surface (normal z ≥ 0.25 or above 5 m, the D27 split).

**Nominal (wall targets and total stations share one datum):**

| Variant | Points | MB | 3 mm | 100 mm | RMS mm | Drone share 3 mm | Drone footprint error RMS / p95 mm |
|---|---|---|---|---|---|---|---|
| Ground only | 5.36 M | 150 | 48.15 % | 94.96 % | 1.057 | 68.8 % | — |
| Drone only (anchored) | 5.27 M | 147 | 28.23 % | 79.96 % | 0.647 | 48.5 % | 1.54 / 2.76 |
| Union, first point per voxel (parked fusers' rule; in-memory `merge`, run at ec44850) | 9.23 M | 258 | 49.94 % | 95.07 % | 1.037 | 70.7 % | 1.82 / 3.15 |
| Union, weighted merge, no anchor | 9.23 M | 258 | 49.92 % | 95.07 % | 1.022 | 70.7 % | 1.82 / 3.15 |
| **Anchor ICP + weighted merge** | 8.78 M | 246 | **49.66 %** | **95.07 %** | **0.891** | 70.6 % | **1.54 / 2.76** |
| Anchor ICP, first point per voxel | 8.78 M | 246 | 49.67 % | 95.07 % | 0.898 | 70.6 % | 1.54 / 2.76 |

**Fault: total-station datum off by (5, −4, 3) mm = 7.1 mm** (stations set up apart from the wall-target survey):

| Variant | 3 mm | 100 mm | RMS mm | Drone footprint error RMS / p95 mm |
|---|---|---|---|---|
| Union, no anchor (first or weighted) | 49.13 % | 95.08 % | 2.65 | 7.20 / 8.58 |
| **Anchor ICP + weighted merge** | **49.65 %** | 95.07 % | **0.906** | **2.00 / 3.56** |

What it shows:
- **The anchor terms are the part that matters.** They cut drone footprint error 16 % nominally (1.82 → 1.54 mm) and 72 % under a datum fault (7.2 → 2.0 mm), and hold fused RMS under 1 mm in both. All 125 captures anchored; median anchor residual 0.49 mm. Cost: 7 s, the same as the drone adjustment without them.
- **Without the anchor a datum fault is invisible to the drone's own checks** (its fixes and ICP agree with each other) **but costs 0.5 pp at 3 mm and 2.5× the RMS.** The anchor is cheap insurance; FU-1 makes it the default.
- **The weighted merge barely matters at these sigmas** (RMS 0.898 → 0.891 mm). Keep it for the provenance (`sigma_mm`, `n`, `mask`), not for the score.
- **The drone adds little on this object** (+1.5 pp at 3 mm, +0.1 pp at 100 mm): the G2 mast already sees the 2.5 m machine's top. The 787 slab below is the case where the drone should pay.
- Anchoring loses 0.28 pp at 3 mm against the unanchored union: aligned drone points fall into the same voxels as ground points (both-platform voxels 1.50 → 1.84 M), so the cloud has 0.45 M fewer points. The unanchored "gain" is misregistration thickening the surface, not coverage.

**D34 default: drone tracked by the fixed cameras only (σ 10 mm), concave machine** (`results/concave-machine-a-cameras.json`, `--fixes cameras`):

| Variant | 3 mm | 100 mm | RMS mm | Drone footprint error RMS / p95 mm |
|---|---|---|---|---|
| Union, no anchor | 49.94 % | 95.07 % | 1.536 | 4.25 / 8.80 |
| **Anchor + weighted merge** | 49.67 % | 95.07 % | **0.945** | **2.91 / 3.94** |

With cameras-only tracking the anchor is what holds the fused RMS under 1 mm: it cuts the p95 footprint error by 55 %. The 787 slab has not been rerun with cameras only (next experiment).

**Merge voxel sweep, concave machine, anchor + weighted merge** (streaming merge, `results/concave-machine-a-voxel-sweep.json`):

| Voxel | Points | MB | 3 mm | 100 mm | RMS mm |
|---|---|---|---|---|---|
| 1.5 mm | 8.87 M | 248 | 49.67 % | 95.07 % | 0.883 |
| 2 mm | 6.12 M | 171 | 49.51 % | 95.07 % | 0.922 |
| 3 mm | 3.23 M | 91 | 48.79 % | 95.07 % | 0.928 |
| 4 mm | 1.93 M | 54 | 47.74 % | 95.06 % | 0.907 |

**787, placement a, 1.5 m slab x ∈ [−0.75, 0.75]** (`results/b787-a-slab.json`). The Judge clips the mesh to the slab and scores only points inside it, as in `tools/drone_scan.py`. Ground: G2, ground access, 17 stations, 249.8 M points over the whole aircraft (`runs/mobile/b787/G2-ground/system/report.json`), 10.3 M of them in the slab. Drone: overhead role, MotionCam-3D M, 0.35 m target spacing, 1,686 captures, 275 M raw points (186 M after a 1.5 mm thin per capture). Voxel 3 mm, streaming merge.

| Variant | Points | MB | 3 mm | 100 mm | RMS mm | Drone share 3 mm | Ground share 3 mm |
|---|---|---|---|---|---|---|---|
| Ground only | 6.18 M | 173 | 45.13 % | 98.65 % | 1.544 | 31.5 % | 57.5 % |
| Drone only (anchored) | 7.94 M | 222 | 37.32 % | 38.22 % | 0.480 | 74.8 % | 1.6 % |
| Union, weighted, no anchor | 13.63 M | 382 | 74.79 % | 99.23 % | 1.082 | 91.5 % | 58.3 % |
| **Anchor + weighted merge** | 13.63 M | 382 | **74.79 %** | **99.23 %** | **1.080** | 91.5 % | 58.3 % |

Registration on the slab: 586 of 1,686 captures (35 %) found enough ground overlap to anchor, with a median residual of 0.93 mm. Drone footprint error is 3.46 mm RMS without anchors and 3.45 mm with them (p95 6.04 → 5.97 mm), and both adjustments take about 100 s.

What the 787 adds:
- **The second platform is where the score comes from on a tall object: +29.7 pp at 3 mm** (45.1 → 74.8 %) and +0.6 pp at 100 mm. Fused RMS falls from 1.54 to 1.08 mm because the drone's close-range points are 0.5 mm class. The ground robot covers 58 % of its own share and the drone 75 % of its share, so they barely overlap (0.49 M both-platform voxels out of 13.6 M), which is what the D27 split intends.
- **Without a datum fault the anchor changes nothing here.** The overhead role leaves only 35 % of captures touching ground surface, and the total stations already agree with the wall targets in Sim. See the fault run below and FU-4.

**787 slab, total-station datum off by (5, −4, 3) mm** (`results/b787-a-slab-ts-fault.json`):

| Variant | 3 mm | 100 mm | RMS mm | Drone share 3 mm | Drone footprint error RMS / p95 mm |
|---|---|---|---|---|---|
| Union, no anchor | 61.96 % | 99.23 % | 2.511 | 66.3 % | 7.80 / 11.04 |
| **Anchor + weighted merge** | **74.78 %** | 99.23 % | **1.108** | **91.5 %** | 7.09 / 10.73 |

- **On the 787 a datum fault costs 12.8 pp at 3 mm without the anchor, and the anchor recovers all of it** (74.78 % against 74.79 % nominal). Fused RMS goes from 2.51 to 1.11 mm. This is the result that justifies FU-1.
- **The anchor corrects the error along the surface normal, not along the surface.** Footprint position error barely moves (7.8 → 7.1 mm) while every surface score recovers. Point-to-plane terms on the flat wing and fuselage skins only constrain motion along the normal. Sliding along a smooth skin does not change the Judge's score, but it would misplace edges and small features. Remedies: anchor on surfaces with varied normals (wing-to-body junctions, edges and nacelles), which FU-4 should prefer when picking overlap captures, and a total-station datum check against two wall targets at every setup (FU-5).

## 7. Requests to Codex (filed in the ledger)

| # | Owner | Request | Done when |
|---|---|---|---|
| FU-1 | Codex (System) | When a ground stage has run, the drone stage's registration adds anchor terms against the ground cloud (`_anchor_terms` in `fuse_prototype.py`, params `AnchorParams`), ground poses fixed. Reject a capture's anchor correction beyond 3× its prior σ and report it | Concave machine, datum fault (5, −4, 3) mm: drone footprint RMS ≤ 2.5 mm, fused RMS ≤ 1.0 mm (prototype: 2.0, 0.906) |
| FU-2 | Codex (System) | `system.fusion` merges all stages: per-point σ (§ 2), inverse-variance voxel merge, out-of-core by tile, voxel ladder 1.5, 2, 3, 4 mm (never coarser) until the output fits the disk budget, PLY schema of § 4 (sample-compatible first four properties), lean PLY + provenance sidecar past 2 GB | `fuse.json` lists sensors and per-platform counts; a full 787 run fits the 20 GB disk with a voxel ≤ 4 mm; Judge reads the PLY unchanged |
| FU-3 | Codex (pipeline) | Run acquisition stages in order ground → drone, and hand the drone stage's System side the ground cloud and poses (System-side files only) | Pipeline runs both stages on one case and writes one `cloud.ply` |
| FU-4 | Claude DP (drone planner) | Keep ≥ 10 % of captures on ground-owned surface in the 3–6 m band, spread along the object, so every drone leg has anchors | `register` report: anchored captures ≥ 10 % and in every 5 m of the object's length |
| FU-5 | Codex (Sim, faults) | Add a tracker datum fault (a few mm, common to all drone fixes, cameras or total stations) to `config/cases.toml` `[[fault]]` as a comparison fault | Fault suite reports drone footprint error with and without anchors |
| FU-6 | Codex (System) | Thin-edge guard in the merge: returns in one voxel with opposed normals (dot < 0) stay separate points | A 1 mm plate scanned from both sides keeps both faces within 3 mm |

## Limits

- Sim shares one datum between wall targets and total stations unless `--ts-offset-mm` injects a fault; a real site has a survey error between them, which is what the anchor terms exist for.
- The ground cloud is taken as truth-quality anchor; a mis-resected station would pull drone captures with it. Resection already rejects at 3σ / 6σ.
- The weighted mean assumes both returns sample the same surface. Across a thin edge (a wing trailing edge, under 1.5 mm thick) it can average the two sides; an edge test (normals opposed within a voxel → keep both) is a production item.
- Coverage on the concave machine is limited by planning (deep cavities), not fusion.
