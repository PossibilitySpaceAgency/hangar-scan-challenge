# Workflow review for the vanilla + three.js rebuild

Reviewed [workflow.csv](../plan/workflow.csv) at d90c9cc against the private digest, [design](../../docs/design.md), [artifacts](../../src/hangar/artifacts/README.md) and the [mock](../research/ui-fresh/README.md). Recommendations for WF and Claude UI. The sheet owns navigation. The producer of each result owns its meaning and readiness.

**Proceed with the shell.** All 38 applicable objectives have a direct section or component trace. R5, R14 and R15 are permissions. Of 97 workflow rows, 69 are experimental and 28 planned. Those counts measure specification coverage only. For example, a link from R4 to a sensor count does nothing to prevent a 21st sensor.

## Correct before wiring Run

1. **Freeze the whole design.** Rows 52–56, 84–88 and 103–115 currently freeze cameras before scanner and platform choice. Treat ENV.PLC as a saved camera layout. Before accepting an evaluation upload, bind one validated design revision including the map, installation, scanner set, platforms, modes, assumptions and method. Count physical perception products across all assemblies once each, including repeated units of the same model. Reject 21 with a breakdown. Check sensor profiles, pose estimation for fixed cameras as well as scanners, and applicable motion and battery models. A missing capability can still support a labelled partial study. Never present it as a complete autonomous run.
2. **Separate the experiment from the test.** Pose, crane changes and faults are Sim inputs in the lab. The hosted test accepts the object against the frozen design and runs through cloud export without operator choices. Add an explicit download action to SCAN.CLD.sum traced to S5 and R10. SUBMIT.host verifies that action. A background job also needs a downloadable report or a live run needs fast-forward. Keep the private digest local. A public rules panel must use cleared content only.
3. **Bind every output to its inputs.** SHELL.strip only says to dim stale stages. Have the service identify the design revision, run and available artifacts. Keep case identity outside System. A map or installation change invalidates dependent studies and runs. A different Sim placement preserves map-only coverage and invalidates run overlays. A new method requires a new envelope and downstream results, even if masks can be reused. Selection, layers and playback change no artifacts. Keep previous results available under their original run. A late completion must never replace a newer selection.
4. **Require evidence for readiness.** SUBMIT.ready traces only S1–6 and R12 while claiming every rule. Expand from objective groups, with a check, evidence reference, revision and owner per applicable requirement. Separate unverified, passed, failed, permission and optional. S7 never blocks. P0 is internal priority. The mock spec’s assumption that every P0 rule, submission item or judge check is disqualifying overstates the brief. Use sheet order for results until a priority policy is agreed.

## Bindings by plan ID

Use the existing tree recursively. Each visible leaf needs a read source or command, scope, prerequisite, empty or failure behavior and a check. These are proposed bindings grouped by shared behavior. A missing producer means unavailable with a reason. Never substitute a mock value or zero.

| Rows | Interaction and evidence |
|---|---|
| SHELL.strip, map, rules, bom, run | Generate one strip from topbar stages. strip is its container. Link Blueprint, gate local rules, show the selected assembly's sourced total and missing prices. Run submits once, then shows queued, running, failed with reason, or complete with artifacts. |
| SHELL.dock.*, view | Give pose and crane distinct Sim bindings alongside object and faults. Distinguish nominal crane geometry from a moved crane. Transport reads a recorded timeline. Layers and camera navigation are view-only. Show truth labels on both canvas and corresponding results. SHELL.found is internal. |
| SCENE.map.*, vol.*, assume.*, out | Validate metric frame and roof extent. Part visibility is visual. Pitch changes the grid. Show size target as an assumption, never an exclusion filter. Keep scoring thresholds read-only. Before measurements, show grid extent and cell count. Unresolved share belongs to a computed envelope. |
| ENV.SEN.*, SCAN.SEN.* | Filters and comparisons inspect catalog entries. Show source, grade, mode and price basis. Applying a compatible product and optics to an assembly edits the draft. A shortlist alone changes nothing. Show nominal and simulated profiles separately. |
| ENV.PLC.* | Load a named layout before inspecting its mounts. Show attachment, clearance, access, count and cost. Compare on matching suite and sampling settings. Include an unmodified baseline for site changes. |
| ENV.COV.* | Paint, slices and blockers inspect Design studies with pitch, denominator, crane and view threshold. Separate nominal visibility from faulted observations. Model exposure needs matching Judge exposure data. Neither percentage is cloud coverage. |
| ENV.RUN.* | Show change masks with no-data distinct from unchanged. Read the three volumes from Envelope. Preserve every region and unresolved space. Show recovery reason for empty or all-space object results. An empty-room control instead checks false positives. Judge supplies retained surface and the cell ratio. |
| SCAN.PLT.* | Allow inspection of architecture children even while their parent is planned. Only supported combinations can be applied. Show applicable reach, acceleration, endurance, charging and installed count. Render model, joints, flight attitude, FoVs and fiducials from matching simulation records. |
| SCAN.MOT.* | Distinguish planned route and forecast from executed timeline. Inspect contacts by time and body pair, including structure and robot pairs. Selecting a contact seeks replay. Missing collision detection is unverified. |
| SCAN.CLD.* | Inspect estimated poses, alignment, crop and point provenance. Recovery uses System estimates alone. Download the matching measured world-frame PLY when available, independently of Judge. |
| SCORE.* | Select a run or start a separate suite job. Keep held-out results distinct. Show only available metrics per case. Envelope results may precede cloud results. E1 needs replay evidence, E2 needs evidence tests and E4 needs artifact validation. A score file alone cannot certify all five. |
| SUBMIT.* | Inspect outputs from one revision. Check BOM Notes and appended write-up, sensor config, clean export, local replay, hosted parity, availability window and optional recording. Preview and verification never publish. |

## Correct the measurement labels

- **M4, SCORE.rms** (rows 25, 132). The sheet describes a 3–100 mm band. [Judge](../../src/hangar/judge/cloud/score.py#L95) includes finite errors through 100 mm, including those within 3 mm. Label the actual population and count. A 1 mm and a 5 mm error should display √13 ≈ 3.61 mm, not 5 mm. Show excluded points separately.
- **ENV.RUN.truth** (101). [Judge](../../src/hangar/judge/envelope_score.py#L75) measures candidate cells divided by cells touched by sampled truth surface. Label it in cells, never solid object volume. Retained surface includes unresolved samples. Show that split.
- **M1, M3, SCORE.cov/time** (22–24, 131–133). Report both 3 and 100 mm surface coverage with sample count. Keep simulated mission duration, processing wall time and playback position separate. Speed changes must leave scores unchanged.

## Rebuild acceptance test

Resolve the conflict between [shell prompt](../plan/codex-prompt.md) and [mock §3](../research/ui-fresh/README.md) by making planned containers browsable and disabling unsupported actions. An experimental row alone cannot enable an action. Visit every tab and expand nested sections, including SCAN.PLT.model on the canvas. Check each reachable ID once in its active context. Change a label and sibling order in a fixture to verify the shell follows the sheet.

Then start run A, switch to placement B before A completes, and deliver A's results late. Expect unchanged Design paint, no A truth, score or download under B, and A still inspectable in history. Hide structure and scrub B. Replay must yield identical System output with truth inaccessible. This exercises the requirements cascade beyond DOM presence.
