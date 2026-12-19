---
id: service
part: shared
stage: shared
status: experimental
track: core
owner: codex
inputs: [object STL upload, hangar map]
outputs: [scan.ply, report.json, run-report.json, score.json, run.log, status.json]
depends_on: [runs]
spec: ../../../docs/design.md#submission-readiness
serves: [SHELL.freeze, SHELL.run, SCAN.CLD.download, SUBMIT, SUBMIT.local, SUBMIT.host, SUBMIT.repo, SUBMIT.write, SUBMIT.ready]
tests: [tests/test_service.py]
---
# Execution service

Up: [hangar](../) · Spec: [design § Submission readiness](../../../docs/design.md#submission-readiness) · Hosting: [below](#hosting), code in `deploy/cloudflare/`

**Purpose.** The execution contract for the submission: a judge uploads an STL, the run goes in the background, and they download the stitched PLY and a report (rules S4, S5, R6, R10). The same code is the local run (`python -m hangar.service run`) and the hosted container.

**Saved examples.** The access-controlled gallery reads /examples/index.json and loads the selected model’s run.json, motion.json, coverage-map.json and coverage-points.bin with the prefix /examples/{model}-. These static simulations require no job or full PLY. They survive job expiry and replay bundle rebuilds. The public repository export excludes the example files and the gallery stays hidden without the index.

**Contract.** See `contract.py`. A job folder holds `input/object.stl`, `work/`, `out/{scan.ply, run.json, score.json, report.json, run.log}` and `status.json` (schema `hsc.job/1`). A *pipeline* is a command `argv(hangar, object, work)` that writes its PLY at `work/<Pipeline.cloud>` and may write a report at `work/<Pipeline.run_json>`; it gets no per-object settings. The runner copies them to `out/scan.ply` and `out/run.json`, dropping the report's `truth_keys`. When the pipeline leaves a scan run folder at `work/scan`, the package step writes the operator report `out/run-report.json` (`python -m hangar.artifacts.run_report`, no truth; optional, a failure is logged in run.log) and the results page links `replay/report.html#<job>`, built with the replay bundle (`npm run build:replay`). `$HANGAR_PIPELINE` picks one by name: `fixed-tls` (default; F1: envelope, fixed commercial TLS, resection, fusion, at 12 mm planned spacing so the 787 fits the hosted box: 149 M points, 2.8 GB, about 6 min, 58 % at 3 mm and 95.7 % at 100 mm). The chosen architecture becomes one more entry in `PIPELINES`.

**Behavior.** Stages: validate (a Sim subprocess checks the STL parses and sits inside the hangar interior), pipeline (subprocess), judge (subprocess, `python -m hangar.judge.cloud`), package (`report.json` keeps the pipeline's own report under `pipeline_report` and the Judge's score under `judge`, never mixed). One job runs at a time; others queue. HTTP API and the upload page: `server.py`, `static/index.html`. With `$HANGAR_STORE_URL` set, every status change and output is also PUT to that URL, which the hosted Worker writes to R2; an output that can't be stored is named in the job's `error`.

**Records.** Fixed TLS binds the published map, recommended installation, station file, catalog and code via hangar.runs. Alternate maps are rejected. The internal run ID is separate from the HTTP job ID. HTTP records live under the service root in r/<run_id>, CLI records under the requested job folder in r/<run_id>. Artifact files link to the same bytes as the downloads. The queue serializes jobs per server process. A failed Judge leaves the PLY and sensor lookup in report.json available with score_error.

**Firewall.** Imports no part (import-linter contract). The uploaded STL goes only to the pipeline command, whose Sim stage reads it, and to the Judge after the cloud exists. Whether the pipeline keeps System away from the STL is the pipeline's job (C1, X5); this module can't enforce it.

**Limits.** With the same local job directory, restart marks queued and running jobs failed with a reason and mirrors the status. Resubmit to retry. This requires persistent local storage. No authentication: anyone with the link can upload, which the challenge requires; the Worker caps the upload size and job rate.

## Hosting

**What it must do (brief, S5).** Judges upload an STL and download the PLY. The link stays live for 120 hours after submission. Background mode is allowed: the result is a download when the run completes.

### Architecture: Cloudflare Worker + Container + R2

The project lead prefers Cloudflare and lets agents pick another host if it is unsuitable ([D20](../../../docs/design.md#decisions)). It fits:

| Need | How |
|---|---|
| Python, Open3D, multi-minute runs | A **Cloudflare Container** runs the root `Dockerfile` (the same image as the local Docker run). `standard-4`: 4 vCPU, 12 GiB, 20 GB disk, the largest default size |
| Always-on link for 120 h | The **Worker** never sleeps. A container sleeps when idle and cold-starts in about 15 s on the next upload |
| Results outlive the container | Every status change and output goes to **R2**. The container has no internet; its only way out is `http://store.internal`, which the Worker intercepts and writes to R2 |
| No container death mid-run | `onActivityExpired` asks the container's `/health` and keeps it alive while a job is running or queued |
| Run time | Measured 12/18: a 2 m box takes 18 min on `standard-4` (all compute; drone round 1 is 12.7 min, mostly drone registration of ~500 captures). The same run takes 5.9 min on the 4-core cloud dev box, so the host is about 3.7× slower; expect 15–45 min per object, the 787 at the top. Simulated scan time (≤ 30 min) is a model output, not wall time |
| Concurrency | A pool of 3 containers (`RUNNERS`), each with its own queue; the Worker sends a job to the runner with the fewest jobs in hand (`/health` busy + queued). Re-sending the same STL bytes within an hour returns the job already queued or running instead of a duplicate run. A runner whose `/health` `deploy` stamp isn't the current `DEPLOYED_AT` is a container left from an earlier deploy with its own queue: the Worker destroys it on the next upload, and open jobs written before that read as lost. |

The upload page is `src/hangar/service/static/index.html`, served as a Worker static asset; locally the Python service serves the same file. The API is identical in both places (see the Worker header comment in `deploy/cloudflare/src/index.ts`).

**Pipeline.** `$HANGAR_PIPELINE` picks the pipeline registered in `src/hangar/service/contract.py`; the default is `ground-drone` (Spot + two Spirits, the submission system); `fixed-tls` stays registered as the fallback. Switching is an environment variable and a redeploy.

### Cost

Workers Paid is $5/month and includes 25 GiB-h memory, 375 vCPU-min and 200 GB-h disk. Beyond that a `standard-4` costs about $0.11/h for memory plus up to $0.29/h for CPU while awake, nothing while asleep ([pricing](https://developers.cloudflare.com/containers/pricing/), read 12/17). Ten judge runs of 30 min each is under $5 of usage. R2 stays in its free tier at these sizes.

**The project lead must approve before anything is created:** a Workers Paid subscription on the project Cloudflare account, the R2 bucket `hangar-scan-results`, and the deploy itself (it publishes a public URL).

### Deploy (the project lead's machine, Docker running)

```sh
npm ci --prefix deploy/cloudflare
npx --prefix deploy/cloudflare wrangler login
npx --prefix deploy/cloudflare wrangler r2 bucket create hangar-scan-results
npm --prefix deploy/cloudflare run deploy        # builds the image, pushes it, deploys the Worker
```

The build needs `.local/site/assets/Hangar_model.stl` in the checkout (tracked, D16). It runs a build-time smoke: a 2 m box goes through validate, pipeline, Judge and package, so a broken image never deploys. Then upload `b787_10.stl` on the printed `*.workers.dev` URL and check the PLY downloads.

### Hosted retention

Locally, one scan runs per checkout across the lab, service and CLI. Managed
outputs under `runs/` retain the latest PLY and compact reports. A Judge-only
failure retains a successful scan. The runner removes its input copy and work
directory when processing ends. The local 30 GB decimal budget includes the checkout and active scan scratch.
The monitor reserves 4 GB of headroom and also checks free disk space.
Hosted runs retain their 20 GB budget and 10 GB scratch cap. These are
application checks and cannot constrain unrelated processes.

Hosted results expire after seven days. The Worker forwards the STL to a runner without putting the upload in R2. The
deduplication key is a digest with a one-hour lookup window. Results include
the PLY, report, score, motion and replay data. The API checks the status
timestamp on reads. The hourly scheduled handler deletes expired job sets,
legacy stored inputs and old deduplication keys. It leaves unknown keys alone.
Deployment enables deletion of legacy inputs in the configured bucket.
Before deploying, the hosting owner should confirm bucket scope and use a
disposable job to check upload, replay, download, expiry and removal.
Run `node --test deploy/cloudflare/retention.test.mjs` and
`npm run check --prefix deploy/cloudflare` for the offline checks.

### Local checks

```sh
docker build -t hangar-scan . && docker run --rm -p 8080:8080 hangar-scan   # the container alone
npx --prefix deploy/cloudflare wrangler dev -c deploy/cloudflare/wrangler.jsonc  # Worker + container + local R2
npm --prefix deploy/cloudflare run check                                      # TypeScript
```

**Verified 12/17 in a cloud session:** the image's build smoke passes; the container alone ran the 787 upload → PLY in about 15 s; `wrangler dev` ran the full path (upload through the Worker, run in the container, status and PLY mirrored to local R2, download through the Worker; the STL is not downloadable). That session's network blocks Debian mirrors, so the image was built from a variant with the same Python layers. Not yet verified: a real Cloudflare deploy, cold start on real hardware, and the 120 h uptime.

### Limits and risks

- **Cloudflare may restart a container** (host maintenance). A job running then is reported failed after 4 h with "please upload again"; queued jobs on that container are lost. Acceptable for judging; a durable queue in R2 is the fix if it matters.
- **No authentication**, as the brief requires a shareable link. The upload cap is 100 MB (`MAX_UPLOAD_MB`) and concurrency is capped by the pool.
- **The 120 h clock**: keep the Worker deployed and the subscription active until at least 6 days after submission. Review downloads expire seven days after the last status write.
- **Fallback host** if Cloudflare Containers misbehaves: the same image on Google Cloud Run (gcloud is available here) or a small VM with `docker run`. The Worker is optional; the Python service alone serves the page and the API.
