Verdict: FAIL — claude-h1-legibility (8230f34, e3b2e1d, 0e1a0c9, 06eee2f, fd4fadc, 2f253d1; main at 9df9ca7)

Reviewer: handoff-review (Claude, read-only). Rubric: `review/handoff-review/README.md`. Each listed commit was reviewed with `git show`. Merges were skipped.

## Gate

`uv run --locked --python /usr/bin/python3.12 sh tools/check.sh` at 9df9ca7:

- **Run 1: 1 failed, 252 passed.** `tests/test_service.py::test_http_upload_run_download_and_store_mirror` failed at `tests/test_service.py:135` with `assert 'running' == 'done'`. H1 touched nothing in `service/` or its test, so this looks like a timing flake under load (Inferred).
- **Isolated reruns:** `pytest tests/test_service.py` passed 9 of 9, three times in a row (Observed).
- **Run 2 (full):** exit 0. All checks passed, 14 contracts kept, 253 passed, repo_lint 0 errors / 5 warnings / 0 debts (Observed).

I count the gate as passed, with one flaky test (finding 10). The verdict is FAIL because of the blocks below.

## Scope

The ledger claim at `agents/COLLAB.md:630` lists `README.md`, `docs/engineering.md`, `docs/how-a-scan-works.md`, `tools/system_map.*` with `arch/system-map.*`, "cruft deletions that tools/check.sh keeps green", and doc-only edits to `src/hangar/pipeline/README.md`. Older standing H1 claims cover `docs/design.md` (law and convention labelling; RS rows from the 12:45 handoff) and `tools/repo_lint.py`. The D29 deletion was assigned to H1 (`agents/COLLAB.md:66`, D29 row `docs/design.md:325`).

The diff also touches these paths, and the ledger records no claim or owner consent for any of them:

- `config/assemblies/README.md` (hardware lead, `agents/COLLAB.md:63`)
- `config/stations/README.md` (Codex, system.acquire)
- `src/hangar/{sim,system}/experiments/README.md`
- `src/hangar/system/localization/README.md`
- docstrings in `system/fusion/cloud.py`, `system/localization/resection.py` and `sim/__init__.py`
- `src/hangar/ui/README.md`
- `src/hangar/sim/experiments/mobile/README.md`
- `agents/README.md`
- `tools/README.md`
- `tools/arch_graph.py`
- `pyproject.toml`

The caller's brief lists most of them as H1's, but the ledger does not (finding 7).

## Number trace

Every number in the README results table, the walkthrough table and the engineering § "Ground + drone stage" table was traced (Observed):

- **Traced correctly:**
  - OL checkpoint (`agents/COLLAB.md:627`): 67.1/100/2.31/19.9, 61.6/97.7/2.26/30.0, 60.8 %, 4.6 mm.
  - R5 table (`agents/COLLAB.md:584-585`): 28.666/86.412/2.896, 13,372 s ≈ 223 min; 45.742/96.384/1.895, 6,846 s ≈ 114 min.
  - Fleet (`agents/research/fleet/README.md:13-16,45-56`): 49.0, 60.1/97.8/0.96/7 min, 59.9, 31 vs 61 captures, 58.1, 502/653, 76.2/94.7/1.25/23 min.
  - Fusion (`agents/research/fusion/README.md:90-105`).
  - BOM: 13 of 20 sensors and $453k (`agents/COLLAB.md:625`, and the assembly line counts).
  - "About 30 batteries" for the 787: the fleet table has 30 Spirits at 94 %.
- **Superseded (block 1):** the proxy rows were correct when 0e1a0c9 was committed. GP v2 (43d911c) then replaced them, before H1's last commit 2f253d1.

## Findings

| # | Finding | Location | Grade | Class | Fix |
|---|---|---|---|---|---|
| 1 | **Stale numbers: the source changed under them.** The README and walkthrough quote the GP v1 Spot-alone rows. GP v2 (43d911c, committed before 2f253d1) now gives the following. Rocket stage: 46.1 / 79.4 %, 22.3 min (was 52.5 / 79.6, 22.2). 787: 34.1 / 85.8 %, 30.8 min (was 44.8 / 85.1, 31.5). Small part: 66.2 % (was 65.0). Mast: 79.9 %, 31.0 min (was 79.2, 30.6). Concave machine: 53.0 / 97.4 % (was 52.4 / 97.1). GP v2 itself says the 787 drops from about 45 % to 34 % with the VZ-600i noise model. The `proxy` realism label is also stale: v2 runs come from `tools/mobile_run.py`. | `README.md:18-19`; `docs/how-a-scan-works.md:39`; `docs/engineering.md:334-339,346` | Observed | block | Copy the five GP v2 rows from `agents/research/ground-platform/recommendation.md:9-13` (with their RMS). Relabel them "study (mobile_run, VZ noise)". Re-derive the "drone adds" sentence from them. |
| 2 | **The drone mount angle contradicts the stage config.** The walkthrough says "scanner fixed 60° down". `config/stations/ground-drone.json:44` and `src/hangar/sim/experiments/drone/configs/spirit-motioncam-l.toml:9` both say `mount_down_deg = 45.0` (DP v2, c7a6480 and b135d64, both before 2f253d1). | `docs/how-a-scan-works.md:26` | Observed | block | Change "60°" to "45°". |
| 3 | **The full-dome time belongs to the wrong scanner.** "Against about 6 minutes for a full dome" sits in a VZ-600i sentence, but 6 min (368 s) is the Leica X9 dome. The VZ-600i's full 360° at 3 mm / 10 m is about 120 s (`agents/research/hw-scanner-window.md:14,17`). | `docs/how-a-scan-works.md:26` | Observed | block | Write "against about 2 minutes for a full 360° (an X9 dome takes 6)", or drop the comparison. |
| 4 | **The sortie length does not match the stage.** Three places say "about 32 minutes". The stage config sets `endurance_s 2280` × (1 − `reserve` 0.2) = 30.4 min, with the ground `budget_min` at 30.0 (`config/stations/ground-drone.json:20,32-33`; its own comment says "80 % of 38 min"). 32 min is 80 % of the M400 TB100 pack (`agents/research/drone-platform/README.md:57`) and the GP study box, not the Spirit stage. | `README.md:7`; `docs/how-a-scan-works.md:24`; `docs/engineering.md:324` | Observed | block | Write "about 30 minutes (80 % of a 38 min Spirit pack, including the flight home)". |
| 5 | **The "drone adds" arithmetic and labels are wrong.** "9–10 points" covers 61.6 − 52.4 = 9.2, but 60.1 − 49.0 = 11.1. "52.4 → 61.6 % pipeline" also labels a proxy baseline as pipeline. | `docs/engineering.md:346` | Observed | block | Write "9–11 points (proxy 52.4 → pipeline 61.6 %; study 49.0 → 60.1 %)". After fix 1, use the GP v2 baseline instead. |
| 6 | **The assembly is called "selected", but its own file says "research".** `config/assemblies/ground-drone.toml:8` has `stage = "research"`. The same README's rules (line 65) tie `selected` to promotion to `submission`. | `config/assemblies/README.md:16,21` | Observed | block | Call it "the submission candidate" with stage `research`, or ask the hardware lead to promote the TOML. Don't change the TOML in this thread. |
| 7 | **Edits outside the claim with no recorded consent.** See § Scope. The hardware lead owns `config/assemblies/README.md`. Codex owns `config/stations/README.md` and the experiments, localization and fusion docs. | `agents/COLLAB.md:630` (claim) vs the diff of fd4fadc and 2f253d1 | Observed | block | In the handoff entry, list each out-of-claim path under "Edits outside the claim (owners: acknowledge)", as earlier handoffs did (`agents/COLLAB.md:363,390`). |
| 8 | **No handoff entry yet.** The ledger has the H1 claim but no entry giving the last passing command, current failure, measured result and next experiment, or releasing or keeping each claimed path. | `agents/COLLAB.md:630` | Observed | block | Add the entry after the fixes. Name the flaky test (finding 10), and release or keep README, engineering, how-a-scan-works and the system map. |
| 9 | **Drone positioning cites superseded and possibly other-airframe results.** The 42.3 / 41.2 / 45.0 %, 67 captures, 8.4 min and "3 contacts" figures are the v1 "Final results" table. That table is budgeted on a TB100 pack (M400). The current default is Spirit at 45°: 42.2 % on the machine; rocket 20.4 % with **0 contacts** (`agents/research/drone-platform/README.md:26-31`). | `docs/engineering.md:349` | Observed (stale); Inferred (M400 airframe) | note | Label the paragraph as the v1 or M400 positioning comparison, and add the v2 Spirit 45° line with 0 contacts. |
| 10 | **Flaky service test.** It failed once under the full suite and passed 4 of 4 runs otherwise. Not H1's code. | `tests/test_service.py:135` | Observed | note | Put it in the handoff entry for the service owner (Codex backend). The test likely needs to poll status until `done` with a timeout. |
| 11 | **The debt ratchet gained two entries.** These are not new debt: the deleted held-path glob `src/hangar/{recon,sim,evaluation}/*.py` was hiding them. Net ignores went down, and both lines name an owner. | `pyproject.toml` (the two `PLR0913` lines under "Unmasked when the held-path glob went") | Observed | note | Record them in the handoff as owner debt for the drone and ground platform threads. |
| 12 | **A constant keeps an obsolete name.** `HELD` now means "package roots holding only subpackages", so the name refers to a path that no longer exists. | `tools/repo_lint.py:43,323` | Observed | note | Rename it to `PACKAGE_ROOTS`. |
| 13 | **The design spec overstates the drone count.** "Current pass" says two Spirits scan in parallel, but the stage flies one Spirit so far. The walkthrough says so correctly at `docs/how-a-scan-works.md:41`. The README system paragraph (`README.md:7`) has the same gap. | `docs/design.md:7`; `README.md:7` | Observed | note | Add "(the stage flies one so far; the second is sized by the fleet study)". |
| 14 | **A doc outside this thread still names the deleted Judge.** It says "Judge = `hangar.evaluation`" (deleted by D29). The results there are historical, but the reference dangles. | `src/hangar/system/ground/README.md:40` | Observed | note | Owner (ground platform) changes it to "the deleted `hangar.evaluation` scorer (D29)", or re-scores with `hangar.judge.cloud`. |
| 15 | **The README mixes configurations without saying so.** The mast row comes from the fleet study with Spot + X9, not the VZ-600i. The "How" column doesn't say this; the engineering table does. | `README.md:17` | Observed | note | Write "Spot (X9) + 2 Spirits, fleet study". |

## Checked and clean

- **Law (Observed).** No added text says Corey ruled anything without a Decisions row. The old "Corey chose to park" and "(Corey: focus on the Envelope stage)" lines were removed rather than restated. The D-numbers cited (D29–D39) match their rows (`docs/design.md:325-335`). The quote in the ledger claim is labelled as timeline text, not a ruling.
- **Truth (Observed).** H1 changed no System code. The docstring edits are comments only. The arch_graph and system_map changes only skip folders that hold nothing but `__init__.py`. The deleted contracts named only deleted modules, and 14 remain intact. The walkthrough states the firewall correctly: `python -I -m hangar.pipeline.system_side` is real (`src/hangar/pipeline/run.py:42`). Docs name test objects ("drill press", "Mars rover"), which is fine outside System.
- **Run commands (Observed).** The `scan --stage ground-drone --x --y --yaw --out`, `suite`, `case --all`, `python -m hangar.judge.cloud` and `npm run live` commands in the README all exist.
- **D29 deletion (Observed).** Every deleted module is gone from the code, tests, Dockerfile and contracts. The only remaining references are history in the ledger, research notes and finding 14. The deleted UI prompts are duplicated in `agents/research/ui-fresh/history/`, which `agents/README.md` now points to.
- **One home per fact (Observed).** The README results table restates five engineering rows and the walkthrough repeats four. That is acceptable for a summary, but it is why finding 1 had to be fixed in three places. Consider letting the walkthrough link to the table instead of copying it.
