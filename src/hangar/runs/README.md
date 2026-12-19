---
id: runs
part: shared
stage: orchestration
status: experimental
owner: codex
inputs: [installation, hangar map]
outputs: [revision, run record]
depends_on: []
spec: ../../../agents/plan/README.md#system-definitions
serves: [SHELL.freeze, SHELL.run, SHELL.dock, SCORE.case, SUBMIT.local, SUBMIT.host, SUBMIT.ready]
tests: [tests/test_runs.py]
---
# Run records

**Purpose.** Bind opaque runs to immutable operational configurations and track artifact availability for both HTTP adapters. No part imports or object interpretation. See the [workflow lifecycle](../../../agents/plan/README.md#identity-and-lifecycle).

**Contract.** [Schemas and examples](../../../tests/fixtures/runs/README.md). Both adapters share freeze_config and RunQueue. The scheduler owns cancellation and checks frozen inputs before starting work. Catalog profiles are all top-level config TOMLs except cases. The default code digest covers Python under hangar except the HTTP adapters and compatibility launcher.

**Storage.** Store(root) serializes acceptance using a local POSIX directory lock. root/r/.sequence allocates monotonic IDs for ordering only. Each random run ID names a directory with revision.json and record.json. Updates atomically replace record.json, never mutate revision.json. The index enumerates records by acceptance order. Missing outputs are unavailable, legacy metadata is unknown, invalid schema or unsafe paths raise. Lab and service publish a locked ticket for each accepted callback. On restart each adapter marks its interrupted jobs failed with a reason. Live workers keep their lock. Retry requires a new submission on the same local filesystem.

**Checks.** Run pytest tests/test_runs.py. Check acceptance order separately from completion and compare only the dependencies of each result.

**Release evidence.** After running one fixture through the same exported build locally and via HTTP, save each report.json and scan.ply in its own directory. Run `python -m hangar.runs.release CLI_DIR HTTP_DIR --out runs/release.json`. The hsc.release/1 check compares the PLY hashes only within one revision. An unequal hash writes a failed check and exits nonzero. Missing files or incompatible revisions cannot produce a pass. Hosted availability remains unverified.
