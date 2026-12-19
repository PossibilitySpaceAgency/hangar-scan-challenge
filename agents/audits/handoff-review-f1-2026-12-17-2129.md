Verdict: FAIL — f1 (dbd31ea..1823c77, F1 fixed-TLS fallback paths)

**Range.** `dbd31ea..HEAD` (HEAD 1823c77) limited to the F1 claim: `src/hangar/artifacts/scans.py`, `src/hangar/sim/scanners/`, `src/hangar/system/{acquire,localization,fusion}/`, `src/hangar/pipeline/`, `tools/run_scan.py`, `tests/test_scan_pipeline.py`, `config/stations/fixed-tls-12.json`. The scope was set by the caller, and every changed path falls inside the ledger claim (`.local/COLLAB.md:282`). `c63ce5e` (manifest `track:` lines) touched these READMEs from outside the claim, and the ledger acknowledges it at `.local/COLLAB.md:317`.

**check.sh.** I didn't run it: the caller told me not to, because a long scan job was using the CPU. The caller reports it green at 1823c77. I ran no scan pipeline either.

**Focus asked for.** Firewall and truth leaks (Rules 7/8), physics and units in the TLS model and resection, and README claims against the code.

## Truth and firewall: holds

- I checked these and found them sound (Observed):
  - System steps run as `python -I -m hangar.pipeline.system_side` with `cwd=public/` (`src/hangar/pipeline/run.py:38-47`).
  - `private.json` and `sim-log.json` are written only after the last System step, which is fuse (`run.py:164-172`). During System steps `private/` is empty.
  - The Sim keeps the true station poses and true targets to itself (`sim/scanners/tls.py:80-93, 203-209`).
  - System localizes only from `obs/<sid>/targets.npz` (instrument-frame centres plus public target ids) and the surveyed layout (`system/localization/resection.py:284-300`).
  - Planning and fusion raycast the map only (`hangar.scene()`), never the object (`acquire/fixed_tls.py:162,184`; `fusion/cloud.py:72,87`).
  - Pose error is computed on the Judge side (`run.py:61-76`).

## Physics and units: checked

- Spacing to step converts mm@10 m to rad via /10 000 (`artifacts/scans.py:258`), which is correct. 10″ goes to rad via /3600 and deg2rad (`:272`), also correct.
- The envelope grid origin is a cell centre (`artifacts/envelope.py:40`), so fusion's `rint` index is correct (`fusion/cloud.py:90`).
- Kabsch: H = Σ w·x·yᵀ and R = V·diag(1,1,det)·Uᵀ map instrument coordinates to site coordinates. The weights are applied consistently to the centroids and to H, and the reflection guard is correct (`resection.py:260-271`).
- The angle jitter (add N(0,σ) to all three components of a unit vector, then renormalize) gives σ per transverse axis, as the docstring says (`tls.py:142-143`).

## Findings

| # | Finding | Location | Grade | Block/note | Smallest fix |
|---|---|---|---|---|---|
| 1 | **Scan time is optimistic for a spinning-mirror TLS.** Duration = rays / 2 Mpts/s + 5 s, as if every pulse lands in the window. The RTC700 sweeps a vertical mirror continuously over its 300° field of view, so a window E° tall receives only about E/360 of the pulses in each column. The time for a narrow window is then understated by up to 360/E (about 18× for a 20° window). The catalog says area-scan duration is unpublished (`config/sensors.toml:31-32`), yet the code presents the figure as "instrument time". `summary.json` `scan_time_s` carries this bias. | `sim/scanners/tls.py:170`; `system/acquire/README.md:23`; `pipeline/run.py:123-137` | Inferred (Leica's area-scan mechanics aren't published; the spinning mirror is in the catalog row) | block | Either model the time as columns × ⌈2π/step⌉ / rate + overhead, capped at the full-dome time, or label the current number a lower bound in the README, the code and the summary `note`. Grade it `assumption`. |
| 2 | **The fusion README is stale on downsampling.** It says "Points are not deduplicated or downsampled", but `thin.py` (voxel thinning) and `FuseParams.voxel_m` landed in 3b6955b, and `system_side.py:324-327` applies them. The README body doesn't mention `thin.py` at all. | `system/fusion/README.md` (Limits); `system/fusion/thin.py`; `fusion/cloud.py:40-41` | Observed | block | Replace that sentence with one on optional voxel thinning (`fuse.voxel_m`: one real return per voxel, no averaging), and link `thin.py` in the Code line. |
| 3 | **The 787 result exists only in a commit message.** 85.2 % at 3 mm, 95.8 % at 100 mm and 2.3 mm RMS appear in 3b6955b's subject. The section `docs/engineering.md` "Fixed-TLS fallback" promised in the claim doesn't exist, and README § State doesn't mention F1. That breaks one home per fact and leaves the evidence unrecorded once this session ends. The commit also doesn't say whether this run used voxel thinning. | `docs/engineering.md` (missing); `README.md`; claim at `.local/COLLAB.md:282` | Observed | block | Add the section: the command, seed, spacing, `voxel_m`, points, scores, pose errors and instrument time (with finding 1's caveat). Add one line to README § State. |
| 4 | There's no F1 handoff entry in the ledger yet. | `.local/COLLAB.md` (after :332) | Observed | note (this review is pre-handoff) | Add the entry: who, last passing command, failure, the measured 787 result, the next experiment, and release or keep each claimed path. |
| 5 | One options dict goes to both Sim and System. The Sim reads `install_error` from it (`tls.py:240`), and the same JSON reaches System via `--options` (`run.py:42,161`). It's only a prior σ, not sampled truth, but it is a Sim parameter crossing the firewall. | `pipeline/run.py:42,161`; `sim/scanners/tls.py:240` | Observed | note | Split `RunConfig.options` into `system` and `sim` keys, or strip `install_error` before calling `_system`. |
| 6 | Target measurement noise is isotropic, including along the range axis, and has no range accuracy or bias term. Resection weights hard-code 10″ × 1.5 instead of using the station's `TlsSpec`. That's a second home for the derate and the angle spec. | `sim/scanners/tls.py:122-123`; `system/localization/resection.py:241` | Observed | note | Use `spec.accuracy_m(r)` along the beam and `derate·angle·r` transverse in the Sim. Pass the `TlsSpec` into `resect` for the weights. |
| 7 | `specs_for` is duplicated word for word in Sim and System. | `sim/scanners/tls.py:216`; `system/acquire/fixed_tls.py:147` | Observed | note | Move it next to `TlsSpec` in `artifacts/scans.py`, or make it a `TlsSpec` classmethod. |
| 8 | A spinning-mirror TLS has no azimuth limit on target visibility (correct). The elevation test is done in the local frame, so inverted mounts are handled. Tests have no case for the inverted mount. | `tls.py:111-120`; `tests/test_scan_pipeline.py` | Observed | note | Add one resection test with an inverted station. |

**Blocks: 3** (findings 1–3). All three are fixes to docs or labels unless F1 chooses to model scan time properly.
