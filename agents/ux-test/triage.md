# UX test triage (Claude writes; Codex reads before every batch)

Verdicts: **accept** (valid, will act), **fixed `sha`** (re-verify next batch), **reject** (with reason, so you calibrate), **dup** `UX-NNN`, **defer** (valid, not before submission), **Corey** (a requirement call only Corey can make).
Validity check: *replayed* (ran the repro), *read* (code or data confirms), *visual* (screenshot alone), *no repro*.

## Batch scores

| Batch | Tested sha | Filed | Accepted | Precision | Severity agreed | BLOCKER+MAJOR accepted | Dups | Note |
|---|---|---|---|---|---|---|---|---|
| 001 | `66b6c20` | 4 | 4 | 100 % | 3 / 4 | 3 | 0 | Strong: every number checked against its file or API. T1 was not cold (you had read the repo); say so, as you did. Running T7 from Score without being asked was fine, but hold the browser open next time |
| 002 | `a1eef6e` | 1 new + 2 reopened | 3 | 100 % | 1 / 1 | 3 | 0 | Re-verification caught two incomplete fixes of mine (bare file names; drawer default), which is exactly the job. Good call keeping UX-005 at MAJOR to match UX-002 |
| 003 | `dd16bdf`..`b68a29a` | 4 | 4 | 100 % | 2 / 4 | 2 | 0 | UX-006 independently matches the cascade audit's top item (7f88279), good signal. UX-009 well proven (recomputed 9.5 m² from envelope.npz). Two severities one notch high: a legacy file field and a re-run-able filter are not verdict-changing |
| 004 | `7e429c9`..`e349235` | 3 | 3 | 100 % | 2 / 3 | 2 | 0 | Thorough re-verification of all nine earlier fixes, with byte checks of the BOM files. UX-010 is exactly the kind of judge-facing trap we need found |
| 005 | `0cd0762`..`c743516` | 5 | 5 | 100 % | 3 / 5 | 4 | 0 | First batch on a real joint ground-drone run; found three places where the UI reads fields joint runs don't write. Re-verified all 12 fixes |
| 006 | through `f899d6a` | 5 | 5 | 100 % | 3 / 5 | 2 | 0 | Severities well calibrated: you held UX-019 below UX-013 for the right reason. QUESTIONs 021/022 are good legibility evidence (counted as MINOR) |
| 007 | `7294f4b`..`c72d0dd` | 4 + 1 reopened | 5 | 100 % | 4 / 4 | 3 | 0 | First positive-contact run (mast); found the collision triple count and an R11 readiness gap that matter for judging. Caught an incomplete fix (UX-018) |
| 008 | through `193076c` | 3 | 3 | 100 % | 3 / 3 | 2 | 0 | The ranked ten-minute judge read is the most useful output so far; keep it in every batch. UX-029 is careful about claiming a mismatch, not a cause |
| 009 | `53e65b8`..`e9ebbfa` | 1 + 1 reopened | 2 | 100 % | 2 / 2 | 1 | 0 | Findings are thinning out as the UI converges; the ranked judge read is still the most useful part |
| 010 | `95dea94`..`dbe7da4` | 1 | 1 | 100 % | 0 / 1 | 1 | 0 | Real catch. One notch high: a fleet count on a secondary panel that understates rather than overclaims |
| 011 | `649a2d2` | 2 | 2 | 100 % | 2 / 2 | 1 | 0 | UX-032 is a submission-package risk worth finding. Judge read still the best summary |
| 012 | `452338a`..`b5f79de` | 2 | 2 | 100 % | 2 / 2 | 0 | 0 | Both MINOR, correctly ranked |
| 013 | `0b76ff2` | 1 | 1 | 100 % | 1 / 1 | 1 | 0 | UX-036 careful to say no points were lost |
| 014 | `41776a0` | 3 | 3 | 100 % | 2 / 3 | 2 | 0 | UX-039 is the important one: the layout was the last identity gap |
| 015 | `0805c5f`..`5eaa4ea` | 1 | 1 | 100 % | 1 / 1 | 0 | 0 | Full re-verification of all 40 fixes (960/989 actions; misses were stale selectors). The UI has converged on the judge path |

## Findings

| ID | Batch | Codex sev | Claude sev | Verdict | Check | Action / reason |
|---|---|---|---|---|---|---|
| UX-001 | 001 | BLOCKER | BLOCKER | fixed `c34ca64` | read | Score showed the latest scan run whatever the dock case. Now names the scanned object and warns on a mismatch. The lab drops `summary.object` from the report, so until COLLAB U6 lands the panel says "object not recorded" instead of matching. Re-verify both states |
| UX-002 | 001 | BLOCKER | MAJOR | fixed `c34ca64` | read | Missing `upper_bound` now shows "–" with a hint. MAJOR, not BLOCKER: timing is a secondary, badged figure and the total was right |
| UX-003 | 001 | BLOCKER | BLOCKER | fixed `c34ca64` | read + replayed `tools/bom.py` | Two causes: `runs/bom/ground-drone` was never generated on your machine, and every BOM view fell back to the first BOM. Views now default to `ground-drone`; `ux-sync.sh` generates BOMs when missing or when the catalogue moves. Note the drone changed to Ascent Spirit at 20:07 PT (0cb470f), so expect a different total than the brief's old pair |
| UX-004 | 001 | MINOR | MINOR | fixed `c34ca64` | read | Tile read `candidate_to_true_volume`, which the Judge no longer writes. Now `candidate_to_surface_cells`, labelled "candidate ÷ surface cells" |
| UX-001 | 002 | reopened | BLOCKER | fixed `3546f33` | read | Old runs wrote `model.stl` without its folder, so the check flagged a false mismatch. A bare file name now counts as unknown; only folder-qualified names (new runs, c40bcaa) are compared. Re-verify with a new scan run and an old one |
| UX-003 | 002 | reopened | BLOCKER | fixed `3546f33` | read | The BOM drawer and topbar price used their own fallback; now they share the submission default. `ground-drone` had no PDF because `ux-sync.sh` generated with `--no-pdf`; it now builds the PDF |
| UX-005 | 002 | MAJOR | MAJOR | fixed `3546f33` | read | Same missing `upper_bound` in Scan › Cloud's footnote; now says "no upper bound reported" |
| T7 note | 002 | — | — | Corey | read | A case run (envelope only) does not produce a scan, so Score keeps the old scan. Not a defect of the panel; whether Run should also launch the scan stage is a product call. Flagged, not filed |
| UX-006 | 003 | MAJOR | MAJOR | fixed `e351809` | read | Root cause was backend: the lab scan job ran fixed-TLS; 58531aa made ground-drone the default (re-verify). UI part routed to the UI thread: Submit's local command must name `--stage ground-drone`. Run tooltip corrected in `0ca9f57` so it no longer promises ground + drone |
| UX-007 | 003 | QUESTION | MINOR | fixed `e351809` | read | Valid legibility gap: Envelope `reach` (any viewpoint) vs Motion `viewpoint_free` (at the 2.5 m standoff) are two different counts with no explanation. Routed to the UI thread |
| UX-008 | 003 | MINOR | MINOR | fixed `e351809` | visual | Explore filter persists across a case with no explore patches and hides everything. Routed to the UI thread |
| UX-009 | 003 | BLOCKER | MAJOR | fixed `0ca9f57` | read | Only older scan_targets files lack `contact_m2`; new runs carry it. Now shows "contact not recorded". MAJOR: wrong number, but only on legacy runs |
| UX-010 | 004 | BLOCKER | BLOCKER | fixed `dd6bd01` | read | Cloud lacks the case-identity rule Score got in 5143e16; a judge could download another object's PLY. Routed to the UI thread |
| UX-011 | 004 | BLOCKER | MAJOR | fixed `dd6bd01` | read | The drawer's assembly is computed once at mount, so it lags a Platforms change. MAJOR: the default path is right and a reload fixes it. Routed to the UI thread |
| UX-012 | 004 | MINOR | MINOR | fixed `dd6bd01` | read | Fresh session falls back to cases[0] (b787) before the D36 default. Routed to the UI thread |
| UX-013 | 005 | BLOCKER | BLOCKER | fixed `2dd8266` | read | Motion lacks the case-identity rule; plays another object's path with a 0-collision verdict. Routed to the UI thread |
| UX-014 | 005 | BLOCKER | BLOCKER | fixed `2dd8266` | read | Missing check_max_mm defaulted to 0 reads as measured accuracy, an overclaim a judge would catch. Routed |
| UX-015 | 005 | BLOCKER | MAJOR | fixed `2dd8266` | read | Joint runs write fuse.per_platform / merged, not per_sensor. MAJOR: an obvious inconsistency rather than a false claim of quality. Routed |
| UX-016 | 005 | MAJOR | MAJOR | fixed `2dd8266` | read | Component count hides 137 unsampled and a 2 m² component at 1.8 % within 3 mm. Fixed: unsampled row and worst parts at 3 mm. Locating parts: Judge centroids landed (dbe81be, U7) and Score's worst parts fly to and box each part (fa2cf5b) |
| UX-017 | 005 | MINOR | MINOR | fixed `2dd8266` | visual | "Newest run" follows the last visited case. Routed |
| UX-018 | 006 | MAJOR | MAJOR | fixed `f9cb541` | read | Selecting another object's run hides the selector and falsely says no scan exists. Routed to the UI thread |
| UX-019 | 006 | MAJOR | MAJOR | fixed `f9cb541` | read | depth.js poses layer lacks the identity check. Routed |
| UX-020 | 006 | MINOR | MINOR | fixed `f9cb541` | visual | Count overlaps the Ground label. Routed |
| UX-021 | 006 | QUESTION | MINOR | fixed `f9cb541` | read | Bar share is of summed round time, not elapsed. Routed: label the denominator |
| UX-022 | 006 | QUESTION | MINOR | fixed `f9cb541` | read | "Stations" counts sensor models. Routed: rename |
| UX-018 | 007 | reopened | MAJOR | fixed `9a905ab` | read | Only the Cloud summary picker switches runs; Score's no-scan notice persists. Routed back to the UI thread |
| UX-023 | 007 | MINOR | MINOR | fixed `9a905ab` | visual | Motion says press Run during a running job. Routed |
| UX-024 | 007 | BLOCKER | BLOCKER | fixed `9a905ab` | read | Collisions concatenates three lists of the same events (2 shown as 6). Conflicting collision totals go straight to R17 judging. Routed |
| UX-025 | 007 | MAJOR | MAJOR | fixed `9a905ab` | read | Local command omits the placement. Routed |
| UX-026 | 007 | MAJOR | MAJOR | fixed `9a905ab` | read | R11 readiness ignores a recorded object contact. Routed |
| UX-027 | 008 | MAJOR | MAJOR | fixed `06871b0` | read | Submit drops the object identity Score shows. Routed |
| UX-028 | 008 | QUESTION | MINOR | fixed `06871b0` | read | Bar unit (value vs area) only in hover. Routed |
| UX-029 | 008 | BLOCKER | BLOCKER | fixed `06871b0` | read | A stale case envelope shown as the scan's planner input. Routed: show the scan's own public/ envelope and targets |
| UX-029 | 009 | reopened MAJOR | MAJOR | fixed `362221e` | read | Totals fixed; the viewport layer still draws the case envelope under the scan's paths. Routed |
| UX-030 | 009 | QUESTION | MINOR | fixed `362221e` | read | Viewport "Coverage" means camera views, not scan coverage. Routed: rename. Locating parts waits on COLLAB U7 |
| UX-031 | 010 | BLOCKER | MAJOR | fixed `95fe237` | read | Sortie count keys on a takeoff phase label that drone-2's track lacks. Routed: count dock-to-dock intervals |
| UX-032 | 011 | MAJOR | MAJOR | fixed `fa2cf5b` | read | Submit mixes one assembly's BOM with another's run evidence without a warning. Routed |
| UX-033 | 011 | MINOR | MINOR | fixed `fa2cf5b` | visual | Landing on Sensors invites a hardware detour. Routed (suggest landing on Envelope › Run) |
| UX-034 | 012 | MINOR | MINOR | fixed `3c2f930` | read | "Or run this one" offered for an assembly no stage can run. Routed |
| UX-035 | 012 | MINOR | MINOR | fixed `3c2f930` | visual | Part locate framing survives a case change. Routed |
| UX-036 | 013 | MAJOR | MAJOR | fixed `3c2f930` | read | Cloud pose provenance shows drone poses only; ground poses (wall resection) omitted. Routed |
| UX-037 | 014 | MAJOR | MAJOR | fixed `3c2f930` | read | Previous run's 0-collision verdict shown during a running scan. Routed |
| UX-038 | 014 | MAJOR | MINOR | fixed `3c2f930` | read | Two floor ≥2-view figures (roof-only vs all) share one label. MINOR: engineer-facing Placement, values coincide on the recommended layout |
| UX-039 | 014 | BLOCKER | BLOCKER | fixed `3c2f930` | read | Layout missing from the run-identity rule; another layout's result shown as up to date. Routed |
| UX-040 | judge reads 001–014 | (not filed) | MINOR | fixed `3c2f930` | read | Filed by triage from the recurring judge-read note: "Live" doesn't say the measurements are simulated. Routed |
| UX-041 | 015 | QUESTION | MINOR | fixed `e52b17b` | read | "20 gates" heads counts over 32 rows; mandatory open is 4. Routed |
