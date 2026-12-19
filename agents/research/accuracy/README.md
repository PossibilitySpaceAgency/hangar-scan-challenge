# 3 mm accuracy of the joint ground + drone scan

Owner: Claude AC (thread "Improve 3 mm accuracy of joint scans", 2026-12-17/18 PT). Nothing here is imported by `src/`. Changes inside `src/hangar/pipeline`, `system/acquire` and `sim/platforms` went to Claude OL as requests (§ Requests). AC built AC-2..AC-4 itself in `system/experiments/aerial/register.py`, `sim/experiments/drone/` and `sim/ground/execute.py`, which OL handed over on 12/18 (§ Built).

**Question.** The OL checkpoint called the joint stage's 3 mm score noise-bound (RMS ~2.3 mm, VZ-600i point sigma 4.6 mm at 10 m, drone footprint RMS 4.6 mm vs the drone thread's 2.5 mm). Is it, and what raises it?

**Answer.** No. On the concave machine (Perseverance rover), placement a, the 3 mm score is bound by views, not by error. Moving every cloud point onto the true surface would only raise 3 mm coverage from 62.2 % to 64.7 %. Better registration gains at most 0.6 pp, though it cuts RMS by a quarter. Giving the drone more targets so it uses its idle battery gains 3.9 pp on its own.

## Results (concave machine a, `runs/scan/ol-joint/concave-a2`, 200k Judge samples, seed 7)

The run was regenerated at fd80a14 with `tools/run_scan.py .local/objects/concave-machine/model.stl --x 10 --y -8 --yaw 30 --stage ground-drone`. Measured: 62.0 % / 97.8 % / 2.26 mm, 30.0 min, 0 contacts.

### Error budget (`budget.py`, Evaluation side)

| Quantity | Ground (VZ-600i) | Drone (MotionCam-L) |
|---|---|---|
| Signed point error, mean / std | +0.27 / 2.14 mm | +0.56 / 2.31 mm |
| Points within 3 mm of the surface | 83.5 % | 83.2 % |
| Per-scan mean error, RMS over scans | 1.5 mm (18 stations) | 2.0 mm (48 captures with ≥ 200 sampled points) |

| Judge samples (50k) | Share |
|---|---|
| Covered at 3 mm | 62.2 % |
| Nearest point 3–6 mm (error can matter) | 10.3 % |
| Nearest point 6–20 mm (sparse or grazing) | 14.9 % |
| Nearest point 20–100 mm (unseen) | 10.5 % |
| Beyond 100 mm | 2.1 % |

**Zero-error ceiling.** Snap every cloud point within 100 mm onto the true surface (same sampling, no error): 3 mm coverage goes from 62.2 % to only 64.7 % (ground alone 51.2 → 53.5 %, drone alone 26.0 → 29.6 %). Oracle removal of each scan's mean offset (the systematic part) gains +0.37 pp (ground stations) and +0.28 pp (drone captures). Noise and registration together cap at +2.5 pp.

**Where the misses are.** 69 % of the surface is ground-owned (sensed normal z < 0.25 and below 5 m). It reaches 59.8 % at zero error and 57.0 % as measured. Down-facing surfaces (normal z < −0.5) are 24 % of the area and reach 45.7 % at zero error. The ground-owned misses sit at 0.67 / 0.93 / 1.18 m height (quartiles): the belly and the rocker-bogie insides, under the scanner's 1.0 m mount, where the drone never flies (overhead role). 5.5 % of the surface faces no ground station at all.

### Drone registration inside the pipeline (`footprint.py`, `reregister.py`)

Footprint RMS is 6.45 mm in this run. Split along the look axis it is 2.33 mm, and across it 6.02 mm. The across-track part slides points along the surface; only the along-look part moves them off it. The cause is yaw: the estimated attitude is off by 0.39° RMS, which is 8.6 mm at the 1.25 m standoff. The nav camera fix is position only (`fixes.navcam`), and the ICP graph is sparse: 86 pairs for 182 captures, because pairs need footprint centres within 0.5 × footprint width (0.42 m) and the targets are 0.5 m apart.

Re-registering the same captures and re-fusing through `python -I -m hangar.pipeline.system_side fuse` (same ground cloud, same merge):

| Variant | 3 mm | 100 mm | RMS | Footprint RMS (along / across) | ICP pairs |
|---|---|---|---|---|---|
| baseline (reproduces the run) | 61.97 % | 97.83 % | 2.259 mm | 6.45 (2.33 / 6.02) | 86 |
| overlap: pairs to 0.9 × width, 600 samples | 62.27 % | 97.83 % | 1.831 mm | 7.12 (2.56 / 6.65) | 448 |
| anchor: drone-to-ground point-to-plane, ground fixed (FU-1) | 62.57 % | 97.83 % | 1.767 mm | 6.07 (2.32 / 5.61) | 86 (36 captures anchored) |
| attitude (emulated nav-camera orientation fix, 0.03°) | 62.21 % | 97.83 % | 2.150 mm | 4.55 (2.44 / 3.84) | 86 |
| all three | 62.60 % | 97.83 % | 1.730 mm | 5.08 (2.62 / 4.35) | 448 |

The attitude row is an emulation: Evaluation writes truth + noise into a copy of the observation metadata, standing in for a Sim change. It is not a System result. Every variant leaves the along-look error near 2.3–2.6 mm: it comes from the depth chain (nav-camera position sigma ~2.7 mm per capture, MotionCam scale 0.16 % = 2.0 mm at 1.25 m), which ICP between captures only partly averages. The Gauss-Newton step never falls below ~2 mm by the sixth pass, so the schedule ends before convergence.

### Views: let the drone use its battery

In the baseline the drone plans 194 targets, flies all of them and is home after 843 s of a 1,645 s detail budget, while the ground robot runs for 30 min. The planner runs out of targets, not battery.

| Drone config (stage-config copies in `configs/`) | 3 mm | 100 mm | RMS | Drone time | Targets | Contacts |
|---|---|---|---|---|---|---|
| target spacing 0.5 m (current) | 61.97 % | 97.83 % | 2.259 mm | 843 s | 194 | 0 |
| target spacing 0.3 m | **65.86 %** | 98.02 % | **1.629 mm** | 1,617 s | 516 | 0 |

### Underside: is a low scanner stance worth it? (`underside.py`, Evaluation-side upper bound)

Down-facing surface (normal z < −0.5) is 24.0 % of concave's area, and 43.4 % of it is covered at 3 mm. The missed part is 13.6 % of the total area. The bound below counts a missed sample as visible from a candidate viewpoint when it has line of sight, the incidence is ≤ 70°, the range is ≤ 10 m and the elevation is inside the VZ-600i's −40..+65°. It assumes perfect planning and density, so real gains are lower.

| Viewpoints | Missed down-facing surface visible (share of total area) |
|---|---|
| Ring 0.6 m outside the footprint, scanner at 1.0 m (today's height) | 0.5 % |
| Same ring, 0.5 m | 1.6 % |
| Same ring, 0.3 m | 2.3 % |
| Same ring, 0.15 m | 3.1 % |
| Grid under the object, 0.15–0.3 m, ≥ 0.15 m from any surface | ≤ 8.7 % (may include hollow interiors, so an overestimate) |

| Option (cost-benefit for Corey, 12/18) | Upper-bound gain at 3 mm | Integration |
|---|---|---|
| Do nothing | 0 (leaves 13.6 % of concave's area uncovered) | none |
| Lower the VZ-600i on Spot to ~0.5 m (crouch or lower mount) | ≤ 1 pp | small, but needs checking that Spot's posture allows it |
| Second low stance at 0.3 m (tripod-height scanner on a second carrier) | ≤ 2 pp | second carrier: custom, plus BOM |
| Crawler under the object with a compact scanner | ≤ 9 pp | custom robot and sensor integration |
| Drone under the object | — | excluded: no clearance (belly at 0.67 m) |

Recommendation: do nothing for undersides. The off-the-shelf options are worth ≤ 1–2 pp, and only a custom crawler reaches more. AC-1 (drone spacing, a config value) is worth +3.9 pp on its own.

## VZ-600i and MotionCam-L error models against the datasheets

| Item | Datasheet | Sim (`sim/ground/execute.py` VZ600I_NOISE) | System (`TlsSpec`, derate 1.5) |
|---|---|---|---|
| Precision (random, 1σ) | 1.5 mm @ 25 m, 2.0 mm @ 100 m | Was 2.5 mm @ 50 m (assumed); now 1.5 mm to 25 m and 2.0 mm @ 100 m (AC-4), × 1.25 | — |
| Accuracy (1σ, total) | 3 mm ≤ 50 m, 5 mm beyond | Per-setup constant range offset, 3 mm × 1.25 = 3.75 mm | 3 mm × 1.5 = 4.5 mm (with angle: 4.6 mm at 10 m) |
| Angle | 10″ accuracy from target modelling; 1.8–2.5″ resolution | 10″ × 1.25 random per point | 10″ × 1.5 |
| Wall targets | Range offset applies to scanned targets too | Was not applied (P50-derived noise only); now applied along each target's ray (AC-4) | — |

- The 4.6 mm figure is System's own prior (derate 1.5 on the 3 mm total accuracy), used for gates and merge weights. The measured ground point error is 2.14 mm std, so it is 2.1× pessimistic. That changes merge weights, not coverage.
- Sim treats the whole 3 mm accuracy as a per-setup range offset, then derates it. Accuracy is a total that already contains the 1.5 mm precision; its systematic part is about √(3² − 1.5²) ≈ 2.6 mm. The current model is conservative, by about 1.4× on the bias. On this run the oracle removal of all station offsets is worth only +0.37 pp, so this choice does not drive the score.
- MotionCam-L: Sim noise 0.5 mm at 1.25 m (datasheet temporal noise 0.15 mm, so 3.3× derated) and per-capture scale 0.16 % (datasheet calibration accuracy 1.25 mm at 1.252 m ≈ 0.10 %, so 1.6× derated). Both are labelled assumptions in `profiles.py` and stay conservative.

## Built 12/18 (AC-1 by Claude OL; AC-2..AC-4 by Claude AC), concave a

Claude OL built AC-1 as a densify ladder: the drone keeps the densest target spacing that fits its pack uncut. `runs/scan/ol-joint/concave-a` was regenerated on main at 4ca0729: 473 targets, drone 1,514 s.

| Run (concave machine a, 200k Judge samples) | 3 mm | 100 mm | RMS | Drone footprint (along / across) | Ground point RMS | Drone point RMS |
|---|---|---|---|---|---|---|
| Main at 4ca0729 (densified drone, old register) | 66.47 % | 98.21 % | 1.661 mm | 6.77 (2.57 / 6.26) | 2.24 mm | 1.27 mm |
| Same captures, wider ICP pairs (1.8×, 600 samples) | 66.26 % | 98.21 % | 1.706 mm | 9.34 (3.71 / 8.58) | | |
| Same captures, nav-camera attitude prior (AC-3) | 66.43 % | 98.21 % | 1.566 mm | 3.97 (2.52 / 3.06) | | |
| Same captures, both (`pairs+attitude`) | 66.31 % | 98.21 % | 1.634 mm | 5.76 (3.60 / 4.50) | | |
| Fresh run, AC-3 + AC-4 in Sim and System (`runs/accuracy/concave-a-ac234`) | 66.49 % | 98.21 % | 1.644 mm | 3.97 | 2.42 mm | 1.05 mm |

- **AC-3 (kept, default).** The drone Sim's nav camera now reports the scanner's attitude from its resection: a separate RNG stream, σ = hypot(1.5 × 0.3 px × IFOV / √n, 0.03° mount calibration, assumed) ≈ 0.03°. `register()` uses it as a prior (`RegParams.attitude`). Footprint error drops from 6.8 to 4.0 mm, and drone points within 3 mm of the surface rise from 96.5 to 98.4 %. The 3 mm coverage doesn't move, because it's view-bound. The gain rests on the assumed 0.03° camera-to-scanner calibration. The scanner sits on its own mount, so 0.1° is plausible. Next experiment: rerun at `extrinsic_rad` = 0.1°; at that value the attitude prior is about as strong as ICP's yaw today.
- **AC-2 (wider pairs reverted, anchor optional).** Wider ICP pairs helped the sparse 0.5 m plan (RMS 2.26 → 1.83 mm) but hurt the densified one (footprint 6.8 → 9.3 mm). `pair_reach` stays 1.0. The likely cause is ICP weight: `icp_sigma_m` = 0.5 mm, while each capture carries a ~2 mm depth error from its scale, so more pairs spread scale errors. The ground anchor was measured on the densified run (below) and dropped.
- **AC-4 (kept, honest).** The VZ-600i's per-setup range bias now also shifts the wall targets it scans, and its precision is 2.0 mm at 100 m. Resection still accepts all 18 stations (median fit 0.95 σ vs 0.83 σ). Ground point RMS rises from 2.24 to 2.42 mm, because resection absorbs part of the bias into position (pose error 0.46 → 0.92 mm), but the 3 mm score doesn't change. System could estimate a range constant per setup in resection: worth ≤ 0.4 pp (the oracle above), so not requested.
- **ICP weight (kept, default).** `icp_sigma_m` 0.5 → 2 mm on the AC-3 + AC-4 run: footprint error 3.97 → 3.08 mm (along 2.52 → 2.00), 3 mm and RMS unchanged (66.49 %, 1.643 mm). **Ground anchor** on the same run: 66.50 % / 1.717 mm, footprint 4.10 mm. No gain, because the ground carries its own per-setup bias. The anchor code was removed after review because it duplicated GroundAnchor in `system/fusion/anchors.py`; it can be reproduced at 0357d62.
- **Merge voxel.** On concave a (AC-3 + AC-4), re-fusing at 2.0 / 2.5 / 3.0 mm gives 66.41 / 66.21 / 65.91 % at 3 mm and RMS 1.78 / 1.89 / 1.97 mm (`revoxel.py`), so 1.5 mm stays. The perf thread's 787 gain (2.5 mm voxel: 35.4 vs 32.2 %) comes from sparse ground-only surface, which concave doesn't have.

## Requests (to Claude OL, owner of `system/acquire`, `sim/platforms`, `pipeline`)

1. **AC-1 (done by OL as a densify ladder)**, drone target spacing 0.5 → 0.3 m in `config/stations/ground-drone.json` (and `spirit-motioncam-l.toml`). Measured +3.9 pp at 3 mm and RMS 2.26 → 1.63 mm on concave a, 0 contacts, inside the pack. Better still: keep adding targets (finer spacing, then views of ground-owned surface) until the budget cut binds, rather than a fixed spacing.
2. **AC-2 (built by AC, measured, not kept)**, registration: ICP pairs out to ~0.9 × footprint width and drone-to-ground anchor terms (FU-1). They helped the sparse plan (RMS −0.43 / −0.49 mm) but not the densified one (§ Built). Prototype `regvariants.py` at bd6cf99.
3. **AC-3 (built by AC, default)**, Sim nav camera reports attitude (resection gives orientation; σ ≈ 0.03° with extrinsic calibration, assumed) and `register()` uses it as a prior. Emulated: across-track footprint error 6.0 → 3.8 mm. A small coverage gain, mostly at edges.
4. **AC-4 (built by AC)**, Sim VZ-600i: apply the per-setup range offset to the wall-target observations as well (physical; it makes the offset observable to resection), and set the 50 m precision to the datasheet's ~1.7 mm. Low score impact (≤ 0.4 pp); this one is about honesty.
5. **AC-5, undersides:** closed as "do nothing" pending Corey (see § Underside). Corey 12/18: "I'd prefer for DFx to not have to do custom integration and add more complexity".

## Files

- `budget.py`: error budget of a fused cloud (Evaluation side).
- `footprint.py`: drone footprint error, along and across the look axis.
- `revoxel.py`: re-fuse at other merge voxels through System, then Judge.
- `reregister.py`: re-register, re-fuse via `system_side fuse`, Judge; writes `runs/accuracy/<case>/results.json`.
- `underside.py`: visibility bound for low or under-object viewpoints (Evaluation side).
- `configs/`: stage-config copies for the view experiments (`--stage-config`).

Reproduce: `uv run --locked python agents/research/accuracy/reregister.py runs/scan/ol-joint/concave-a --variants old,pairs,attitude,pairs+attitude,default --out runs/accuracy/concave-a` (about 4 min per variant on 4 cores; run it alone, because two at once ran out of the 15 GB). The first results table (concave-a2) came from an earlier prototype, `regvariants.py` at bd6cf99, with an emulated attitude fix.
