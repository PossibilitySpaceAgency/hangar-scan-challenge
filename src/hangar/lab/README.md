---
id: lab
part: ui
stage: shared
status: experimental
owner: codex
inputs: [installation, coverage, envelope, measurements, score]
outputs: []
depends_on: [runs]
spec: ../../../docs/design.md#gmr-hsc-ui
serves: [SHELL, SHELL.run, SHELL.rules, SCAN.CLD.download]
tests: [tests/test_lab_server.py, tests/test_lab_layouts.py]
---
# Lab server

Up: [hangar](../) · Spec: [design § GMR-HSC-UI](../../../docs/design.md#gmr-hsc-ui) · Client: [ui/](../../../ui/README.md)

**Purpose.** A local HTTP projection of `runs/`, `config/` and the gated `.local/` assets for GMR-HSC-UI. It computes nothing and imports no part. Its one write path queues Sim runs.

**Contract.** Binds 127.0.0.1 only. Path parameters are whitelisted tokens (`[A-Za-z0-9.+_-]`, `+` for crane sweeps), never paths. JSON endpoints return artifacts or documented projections. Array endpoints (`.bin`) return raw little-endian bytes from the artifact `.npz` with `X-Dtype` and `X-Shape` headers (`bool` is sent as `uint8`).

| Endpoint | Source |
|---|---|
| `/api/index` | layouts under `runs/design/` (each with `sweeps`: crane-sweep subfolders that hold coverage), legacy cases under `runs/cases/`, local object IDs, summaries and `case_runs` (newest completed matches first, with run ID, layout, case, placement and artifact flags) |
| `/api/bom`, `/api/bom/<assembly>`, `/api/catalog/<product>` | Generated index with summary, BOM with compliance and individual product from runs/bom/catalog.json. |
| `/api/bom/<assembly>/<file>` | Only bom.pdf, bom.csv, bom.json, sensor-config.json and compliance.json from runs/bom. The index lists assemblies with BOMs. |
| `/api/installation/<layout>` | `runs/design/<layout>/installation.json` |
| `/api/coverage/<layout>[/<array>.bin]` | `coverage.json`, `coverage.npz` |
| `/api/coverage/<layout>/<sweep>[/<array>.bin]` | `runs/design/<layout>/<sweep>/coverage.*`, e.g. `crane+12` (encode `+` as `%2B` in query-free paths if a client rewrites it) |
| `/arch/system-map.html`, `/arch/system-map.json` | Uncached generated assets only. |
| `/api/modules` | Generated system map modules as an array of id, part, stage, status and the first Purpose line. No module imports. |
| `/api/site` | Scene facts from files: `map_bounds_m` and `triangles` measured from the map STL; per layout `search_volume.<layout>` = `grid` (origin, pitch, shape), `crane_x_m`, `denominator_cells`, `cells_roof_cavity` from `coverage.json`. No part labels yet (they need Site to publish a file) |
| `/api/catalog[/sensors\|platforms\|optics]` | `config/<name>.toml` parsed to JSON, unchanged (`null` when absent). Grades and field meanings: [config/README.md](../../../config/README.md) |
| `/api/cases` | `config/cases.toml` as JSON (`case`, `fault`), each case with `mesh_present` |
| `GET /api/jobs` | `{enabled, jobs: [...]}`, newest first |
| `GET /api/jobs/<id>` | one job: `status` (`queued`, `running`, `done`, `failed`, `cancelled`), `returncode`, `argv`, last 40 `log` lines |
| `POST /api/jobs` | body `{"case", "placement", "layout", "downsample"?: 1..32 (default 8)}` → 202 and the job. 400 for an unknown case or placement, a held-out placement, a missing mesh or an unknown layout |
| `POST /api/jobs/<id>/cancel` | cancel a queued or running job |
| `/api/mounts/<layout>` | `runs/design/<layout>/mounts.json` (P1 mount check) |
| `/api/envelope/<case>/<placement>[/<array>.bin]` | `envelope.json`, `envelope.npz` |
| `/api/measurements/<case>/<placement>[/<array>.bin]` | `measurements.json`, `measurements.npz` |
| `/api/scan_targets/<case>/<placement>` | System boundary patches, gaps and free hints in `scan_targets.json` |
| `/api/score/<case>/<placement>` | `score.json` |
| `/api/map.stl`, `/api/object/<case>.stl`, `/api/rules` | Local evaluation files. Active objects come from `.local/objects/<case>/model.stl`, including the floor-aligned 787. Without a suite file the supplied 787 is a fallback. Missing or symlinked object files return 404. |

**Viewport selection.** The browser matches case and placement to a `case_runs` row for the active layout. The server checks the scenario digest (pose, mesh and case configuration) and installation hash. The browser supplies the same `?run_id=<id>` for Envelope, measurement, score, exposure and scan target requests, including arrays. Historical unscoped URLs remain available for fixtures. The placed STL overlay stays in the local browser and never enters System.

**Jobs.** After a local restart the queue marks interrupted runs failed with a reason. Submit again for a new run. Envelope jobs run one at a time per lab server, independently of the checkout-wide scan lock. Scans and uploads share the scan queue. Each worker starts python -m hangar.pipeline with a private output directory under runs/r/<id>. Job status carries revision_id and spacing_mm. Acceptance freezes configuration and hashes the scenario. A job fails on input change before launch. The live queue is in memory. Completed records and outputs survive restart. Held-out placements are rejected. POST requires local Host and Origin.

- U1 GET /api/plan returns the generated plan object including rows.
- U2 GET /api/index?run_id=...&revision_id=... returns stages keyed by superstage ID with state and last_run. Without run_id it selects the newest accepted job matching the revision. Old data without identity is unknown. Pass ?run_id=... to case envelope, score, exposure and measurement routes to read a specific job. Unqualified case routes read legacy studies only.
- U3 GET /api/bom?revision_id=... returns summary for a unique matching assembly from the hardware index. A missing or ambiguous revision gives unknown totals. Confidence comes from the hardware producer. It remains null until graded.

Run: `uv run --locked python -m hangar.lab.server --port 8770`. `--demo` serves synthetic fixtures from `runs/ui-demo` and turns jobs off; `--no-jobs` turns them off on real data. The built client is served from `runs/ui-dist`.

**Owns.** None of the acceptance checks. S3 (hiding structure changes nothing) holds because display toggles never reach a job; jobs write only what the runner writes.

**Limits.** Jobs cover one case and placement per run, without fault entries (the runner can only run all faults at once). Synthetic fixtures (`demo.py`) use a cone test without occlusion and are a UI fixture, not a coverage method. No auth: local use only.

## Depth scans

POST /api/jobs accepts JSON with kind scan and the usual case, placement and layout, or raw model/stl or application/octet-stream bytes (256 MiB maximum, selected installation via ?layout=... at origin, default recommended). Only run trusted inputs locally. Uploads stay under runs/jobs/incoming. Status includes state and status. Download scan.ply or report.json under /api/jobs/{id}/files/ with the same paths as the submission service.

GET /api/scans/playback lists saved placement A camera and joint scan pairs by model. Run `python tools/local_playback.py` independently of npm to fill missing pairs in runs/local-playback. The lab checks the installation, scenario and revision. A write-up edit alone preserves display eligibility. In report.json, preview_available means points.bin survives rotation of the full PLY.

GET /api/scans lists completed runs newest first, including nested suite runs. Under /api/scans/{run}/, report.json combines selected summary and sim-log fields, estimated poses, hsc.scan/1 metadata, fusion and available System coverage. The cloud_available flag marks runs that still have a downloadable PLY. Earlier scans retain their scores and telemetry after local rotation. points.bin is a strided preview up to 100k vertices (float32 x,y,z in metres, sensor index, scan number). scan.ply streams every vertex. Only /api/score/{run}/offline-truth.json returns private station poses and Judge results, including scores embedded in summary.json. This local viewer provides display separation, not authentication.

The catalogue response also includes the generated products array from runs/bom/catalog.json. The merged BOM includes an exports list of available CSV and PDF files. Run python tools/bom.py --all to regenerate them. Demo mode adds two synthetic BOMs with a priced camera, an unpriced mount and CSV only.

GET /api/evaluation/{layout} returns available painted, multiview and occlusion JSON reports for that design layout. Missing reports are omitted.

## Evaluation reports

GET /api/{multiview,painted,occlusion}/<layout> returns the corresponding
allowlisted design report. GET /api/{multiview,painted}/<layout>/<array>.bin
returns an array from its NPZ. Occlusion currently has no array archive.
GET /api/exposure/<case>/<placement>[/<array>.bin] serves the offline-truth
report for labelled evaluation in Envelope Coverage and Run (D25). Report responses include `arrays` with concrete dtype and
shape from the NPZ headers; original descriptions are retained as `array_notes`.
Bit k of a uint32 mask corresponds to camera k in installation order.
Index layout rows list available report names in `evaluations` and case
placement rows expose the `exposure` availability flag.
