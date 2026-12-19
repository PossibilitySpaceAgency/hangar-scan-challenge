Verdict: FAIL — claude-roi b8caae9~1..b8caae9

# Handoff review: ROI customer presentation (thread ROI)

Range `b8caae9~1..b8caae9`. Claimed paths are from the ledger ROI claim (`agents/COLLAB.md:714`): `agents/plan/roi.toml`, `tools/roi.{py,html}`, `tests/test_roi.py`, `arch/roi.html` (generated), one sentence in `arch/README.md`. Reviewed 12/18 ~10:00 PT.

## check.sh

`uv run -q --locked --python /usr/bin/python3.12 sh tools/check.sh` fails at step 1. `ruff format --check` flags 2 files and `ruff check` finds 7 errors, all of them in `tools/run_report.py` and `tests/test_run_report.py`. Those files belong to another thread's in-flight work and this commit doesn't touch them, so the failure isn't counted against it. I ran every remaining step by hand, and all of them pass: pyright 0 errors, lint-imports 14 kept, arch_graph and system_map `--check` up to date, repo_lint 0 errors / 0 debts, reviews 0 errors, pytest 310 passed / 1 skipped, config/validate.py rc 0. `ruff format --check` and `ruff check` on `tools/roi.py` and `tests/test_roi.py` are clean.

## What was verified

- **Source numbers (Observed against the figures the caller supplied; the source sites were blocked by the proxy, so I could not re-read the pages):**
  - wage: 18.04 = 37,520 / 2,080 and 39.25 = 81,630 / 2,080. The median $26.08 matches.
  - burden: 1.5–2.0 matches FAA § 7.
  - office_ratio: 0.5–1.0 matches Arrival 3D.
  - day_rate: $1–3k matches Cad Crowd, and $6k matches Trimble's "as much as".
  - travel: $0–3k matches The Future 3D.
  - tls_kit: $80,992 is at `config/sensors.toml:172`, and adding $8–25k gives 89–106k.
  - The README § Results rows match the page's run minutes and 3 mm / 100 mm figures.
- **Arithmetic (Observed).** I ran `perScan`/`annual` from `tools/roi.html` under node with the generated data at the default panel. Hand-checked values: crew labour $546.25 = 2 × 45.64 × 4.625 + 45.64 × 0.75 × 3.625, and our labour $38.49 = 45.64 × 0.8433 h. Results at defaults:
  - Per scan: $676 for ours, $679 for the crew, $3,975 for the service.
  - Payback: 73 months against the crew and 6.7 months against the service.
  - Break-even: 249 scans/yr against the crew and 41 scans/yr against the service. At those volumes the per-scan totals come out exactly equal, which confirms the break-even formula. Payback = 12 × upfront / (their cash − ours), as the page says.
- **Truth firewall (Observed).** `tools/roi.py` reads only `agents/plan/roi.toml`, README § Results (through `system_map.results_rows`) and the BOM (through `hangar.catalog`). It reads no sim, judge, mesh or `private.json` data. Coverage on the page is the Evaluation number from README (D25).
- **Law (Observed).** Neither page nor TOML contains "Corey". The ledger quote matches item 4 of Corey's 09:42 PT message. The D36 citation at `roi.toml:364` matches its Decisions row.

## Findings

| # | Finding | Location | Grade | Block/note | Fix |
|---|---|---|---|---|---|
| B1 | `service_lead_days` is tagged `basis = "source"`, but the source gives no 2 / 5 / 10 day range. It says scanning took 6 h and the lab work took "a few days". The 2–10 range, and "about a week end to end", are the author's reading, yet the page shows them with the green source badge. | `agents/plan/roi.toml:166-177` | Observed (vs the supplied source summary) | **block** | Set `basis = "derived"` and say in the note that 2 and 10 are assumed bounds around the bizjet's "few days". |
| B2 | The customer page calls every default "sourced": "Back to the sourced point values", "differ from the sourced point", "the low or high end of its sourced range". Only 6 of the 23 params are `source`. 14 are `assumption`, as are all 5 object field times. This dresses engineering estimates up as sourced. | `tools/roi.html:114`, `:150`, `:173` | Observed | **block** | Replace "sourced" with "default" (or "stated") in those three strings and regenerate. |
| B3 | The pitch states as fact that today's process means "a day or more of registration in the office". The page's own sourced model doesn't support this: office time is 0.5–1.0 × field time, and on the four ground-friendly objects that is 0.5–10 h, 2.7 h on the default mix. Only the 787 stress case approaches a day. | `agents/plan/roi.toml:15` | Observed | **block** | Change it to "hours of registration in the office" (or compute the figure), then regenerate. |
| N1 | `arch/system-map.{html,json}` changed outside the claim. Only the regenerated `roi` field changed, which `tools/system_map.py:472` forces once `arch/roi.html` exists; without it, `system_map --check` fails. Codex holds the arch generated-output claim (`COLLAB.md:709`). | `arch/system-map.json:7221`, `arch/system-map.html:229` | Observed | note | Name it in the handoff as "regenerated output only", as the Setup handoff does (`COLLAB.md:726`). |
| N2 | There is no ROI handoff entry yet (`COLLAB.md:714` is the claim only). The Codex request to whitelist `/arch/roi.html` in `src/hangar/lab/server.py` is still open (no `roi` in that file), so the Blueprint link 404s on the lab preview. | `agents/COLLAB.md:714` | Observed | note | Write the entry: who, last passing command, the check.sh failure above, the measured defaults above, next experiment, and the explicit release of each path. List the open server whitelist under current failure. |
| N3 | The coverage figures are restated as hard-coded text in two places, so they won't follow README § Results, and those numbers move (`COLLAB.md:692`). "Our five simulated runs reach 54-85 %" is also wrong as worded: five runs include the 787 at 36 %, so the 54–85 % range covers four. | `agents/plan/roi.toml:16`; `tools/roi.html` LEAVES[0] (~line 476) | Observed | note | Say "four ground-friendly runs", or build both strings from `DATA.objects`. |
| N4 | `burden` is labelled "benefits + overhead", but FAA § 7 gives overhead as 50–100 % of *total compensation*, and `wage` is the BLS base wage. Benefits are therefore not in the multiplier. Loaded cost is understated, more on the crew side, which happens to work against the robots. "(stated for aircraft manufacturing)" isn't in the supplied summary and I could not check it. | `agents/plan/roi.toml:51-60` | Inferred | note | Relabel to "overhead multiplier on base wage" and note that benefits are excluded, or add a benefits factor with a source. |
| N5 | The `compute_min` note says both times are "after the PERF fixes". The 185 s concave time is the pre-fix baseline (`COLLAB.md:641`); only the 537 s 787 time is post-fix (`COLLAB.md:650`). | `agents/plan/roi.toml:267` | Observed | note | Reword to "185 s concave (baseline), 537 s 787 (after PERF)". |
| N6 | Several claims rest on sources outside the supplied list and could not be checked because the proxy blocked them: NavVis "about half of field time", The Future 3D "rush 25-50 %", bizjet "more than 50 scans" and "about a week", and "registration included" in the day-rate label and `[outsourced].how`. | `agents/plan/roi.toml:73`, `:138`, `:142`, `:177`, `:323` | Inferred | note | Spot-check them on the pages, or tag them as the author's reading. |
| N7 | The pitch and honest box state assumptions as plain fact: "with one operator watching" (`operator_count` is an assumption), "ready before they are back at the charger" (the compute time is measured in sim with simulation included), and "a skilled crew … can usually see more". They are hedged elsewhere on the page, but this is the lede. | `agents/plan/roi.toml:15-16` | Observed | note | Add "we expect" / "in simulation". |
| N8 | `readHash` accepts any `focus` value. With `#focus=x`, `blended` passes `undefined` to `perScan`, which throws, so a stale or mistyped shared link breaks the page. | `tools/roi.html:207`, `:265` | Observed (by reading) | note | Accept `focus` only when it is `"mix"` or an object id. |
| N9 | The curve calls `blended()` twice per point behind a pointless `.ours &&` guard. | `tools/roi.html:405` | Observed | note | Use `blended(v, pace, nn)[p.key].total`. |
| N10 | The `groups` label map is defined twice. | `tools/roi.html:494`, `:527` | Observed | note | Hoist one constant. |
| N11 | The tornado text hard-codes "they hold the object about an hour, the crew most of a day". At defaults the crew holds it 4.6 h on the mix and 2.5 h on the small part. | `tools/roi.html:150` | Observed | note | Say "a few hours", or compute it. |
| N12 | `tools/roi.py` imports a sibling tool through a `sys.path` insert. This is acceptable because `results_rows` is the single README parser, but it couples two CLIs. | `tools/roi.py:22-24` | Observed | note | None now. Move `results_rows` into a module if a third reader appears. |

Blocks: 3 (B1–B3), all wording or provenance fixes in `roi.toml` and `tools/roi.html` followed by `python tools/roi.py`. The arithmetic, truth firewall and Corey attribution are sound.
