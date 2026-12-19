# deploy/cloudflare — hosted execution service

Up: [README](../../README.md) · Spec: [service § Hosting](../../src/hangar/service/README.md#hosting) · Owner: Codex backend (released by submission engineering, 2a7a42b)

**Purpose.** The Worker (`src/index.ts`), container binding and R2 store that host `hangar.service` for judges (D20). `wrangler.jsonc` configures the container pool and bucket. Deploying publishes a public URL and needs the project lead's approval.

**Test.** `npm ci --prefix deploy/cloudflare && npm run check --prefix deploy/cloudflare`; the API itself is tested in `tests/test_service.py`.
