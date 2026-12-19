/**
 * Hosted Hangar Scan: the Worker is the public front door, the container runs the Python
 * service (src/hangar/service), and R2 keeps every job's status and outputs so results
 * outlive the container. Same API as the local service:
 *
 *   POST /api/jobs                  body = raw STL bytes -> 202 + status
 *   GET  /api/jobs                  recent jobs
 *   GET  /api/jobs/:id              status (hsc.job/1)
 *   GET  /api/jobs/:id/files/:name  scan.ply, report.json, run-report.json, score.json, run.json, run.log,
 *                                   coverage-map.json, coverage-points.bin, motion.json
 *
 * The container has no internet. Its only way out is http://store.internal, which this
 * Worker intercepts and writes to R2 (Runner.outboundByHost). Uploaded STL bytes go directly
 * to the runner. Hosted job results expire seven days after completion.
 */
import { DEDUPE_MS, expired, sweep } from "./retention";
import { Container, getContainer } from "@cloudflare/containers";

// Required for outbound interception (the store.internal route to R2).
export { ContainerProxy } from "@cloudflare/containers";

interface Env {
  RUNNER: DurableObjectNamespace<Runner>;
  RESULTS: R2Bucket;
  RUNNERS: string;
  MAX_UPLOAD_MB: string;
  DEPLOYED_AT?: string; // unix seconds, set by `npm run deploy`
}

const OUTPUTS = new Set([
  "scan.ply", "report.json", "run-report.json", "score.json", "run.json", "run.log", "coverage-map.json", "coverage-points.bin",
  "motion.json", "envelope.json", "scan_targets.json", "measurements.json", "arrays.json", "arrays.bin",
]);
const STORE_NAMES = new Set([...OUTPUTS, "status.json"]);
const JOB_ID = /^[a-z0-9][a-z0-9-]{5,63}$/;
const STALE_S = 4 * 3600; // a "running" job with no update for this long lost its container
const DEDUPE_S = DEDUPE_MS / 1000; // the same STL bytes within this window return the job already queued or running

const CONTENT_TYPE: Record<string, string> = {
  ply: "application/octet-stream",
  bin: "application/octet-stream",
  json: "application/json",
  log: "text/plain; charset=utf-8",
};

export class Runner extends Container<Env> {
  defaultPort = 8080;
  sleepAfter = "20m";
  enableInternet = false;
  envVars: Record<string, string> = { HANGAR_STORE_URL: "http://store.internal" };

  constructor(ctx: ConstructorParameters<typeof Container>[0], env: Env) {
    super(ctx, env);
    // The deploy stamp lets the Worker tell this deploy's containers from older ones.
    this.envVars = { ...this.envVars, HANGAR_DEPLOY: env.DEPLOYED_AT ?? "" };
  }

  // Outbound PUTs don't count as activity, so never stop the container mid-job.
  override async onActivityExpired(): Promise<void> {
    try {
      const health = (await (await this.containerFetch("http://runner/health")).json()) as {
        busy: boolean;
        queued: number;
      };
      if (health.busy || health.queued > 0) return; // not stopping renews the timer
    } catch {
      // unreachable container: let it stop
    }
    await this.stop();
  }
}

// Assigned (not a static class field) so the base class setter registers the handler.
Runner.outboundByHost = {
  "store.internal": async (req: Request, env: Env) => {
    const [, jobs, id, name] = new URL(req.url).pathname.split("/");
    if (req.method !== "PUT" || jobs !== "jobs" || !JOB_ID.test(id) || !STORE_NAMES.has(name)) {
      return new Response("refused", { status: 403 });
    }
    await env.RESULTS.put(`jobs/${id}/${name}`, req.body, {
      httpMetadata: { contentType: req.headers.get("Content-Type") ?? "application/octet-stream" },
    });
    return new Response(null, { status: 204 });
  },
};

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body) + "\n", {
    status,
    headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
  });
}

function newJobId(): string {
  const t = new Date().toISOString().replace(/[-:T]/g, "").slice(0, 14); // yyyymmddhhmmss
  const r = crypto.getRandomValues(new Uint8Array(4));
  return `${t.slice(0, 8)}-${t.slice(8)}-${[...r].map((b) => b.toString(16).padStart(2, "0")).join("")}`;
}

// Open jobs last written before this deploy, or before an old container was killed, are lost.
async function cutoff(env: Env): Promise<number> {
  const reset = await env.RESULTS.get("meta/reset_at");
  return Math.max(Number(env.DEPLOYED_AT ?? 0), reset ? Number(await reset.text()) : 0);
}

async function readStatus(env: Env, id: string): Promise<Record<string, unknown> | null> {
  const obj = await env.RESULTS.get(`jobs/${id}/status.json`);
  if (!obj || expired(obj.uploaded)) return null;
  const status = (await obj.json()) as Record<string, unknown>;
  const updated = obj.uploaded.getTime() / 1000;
  const open = status.state === "running" || status.state === "queued";
  // A deploy restarts every runner and drops its queue: open jobs last written before it are lost.
  const lost = open && updated < (await cutoff(env));
  if (lost || (open && Date.now() / 1000 - updated > STALE_S)) {
    status.state = "failed";
    status.lost = lost;
    status.error = "the runner stopped without finishing this job; please upload again";
  }
  return status;
}

// A small pool: each runner queues its own jobs, so send a job to the runner with the
// fewest jobs in hand (busy + queued). An unreachable or cold runner counts as idle.
async function leastBusy(env: Env): Promise<DurableObjectStub<Runner>> {
  const slots = [...Array(Number(env.RUNNERS)).keys()].map((k) => getContainer(env.RUNNER, `runner-${k}`));
  const load = await Promise.all(
    slots.map(async (runner) => {
      try {
        const res = await Promise.race([
          runner.fetch(new Request("http://runner/health")),
          new Promise<never>((_, reject) => setTimeout(() => reject(new Error("timeout")), 3000)),
        ]);
        const h = (await res.json()) as { busy: boolean; queued: number; deploy?: string };
        if ((h.deploy ?? "") !== (env.DEPLOYED_AT ?? "")) {
          // A container from an earlier deploy keeps its own queue (old duplicates) and would
          // hold this slot for hours: kill it; the next fetch starts this deploy's image.
          await runner.destroy();
          await env.RESULTS.put("meta/reset_at", String(Date.now() / 1000));
          return 0;
        }
        return Number(h.busy) + h.queued;
      } catch {
        return 0;
      }
    }),
  );
  return slots[load.indexOf(Math.min(...load))];
}

async function submit(req: Request, env: Env): Promise<Response> {
  const max = Number(env.MAX_UPLOAD_MB) * 1024 * 1024;
  const length = Number(req.headers.get("Content-Length") ?? 0);
  if (length < 84 || length > max) {
    return json({ error: `expected an STL body of 84 B to ${env.MAX_UPLOAD_MB} MB` }, length > max ? 413 : 400);
  }
  const body = await req.arrayBuffer();
  // A client retry (or a double click) re-sends the same bytes: answer with the job it
  // already started instead of queueing a duplicate run.
  const digest = [...new Uint8Array(await crypto.subtle.digest("SHA-256", body))]
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
  const seen = await env.RESULTS.get(`dedupe/${digest}`);
  if (seen) {
    const prior = (await seen.json()) as { id: string };
    const age = Date.now() / 1000 - seen.uploaded.getTime() / 1000;
    const status = age < DEDUPE_S ? await readStatus(env, prior.id) : null;
    if (status && (status.state === "queued" || status.state === "running")) return json(status, 202);
  }
  const id = newJobId();
  await env.RESULTS.put(`dedupe/${digest}`, JSON.stringify({ id }));
  const runner = await leastBusy(env);
  const res = await runner.fetch(
    new Request("http://runner/api/jobs", { method: "POST", body, headers: { "X-Job-Id": id } }),
  );
  if (!res.ok) return json({ error: `runner refused the job: ${await res.text()}` }, 502);
  // The runner has already mirrored the queued status to R2; writing it here could
  // overwrite a newer "running" status.
  return json(await res.json(), 202);
}

async function recent(env: Env): Promise<Response> {
  const ids: string[] = [];
  let cursor: string | undefined;
  do {
    const page = await env.RESULTS.list({ prefix: "jobs/", delimiter: "/", cursor });
    ids.push(...page.delimitedPrefixes.map((p) => p.split("/")[1]));
    cursor = page.truncated ? page.cursor : undefined;
  } while (cursor);
  const latest = ids.sort().reverse().slice(0, 20);
  // Jobs lost to a redeploy never ran; leave them out of the list (their status URL still answers).
  const jobs = (await Promise.all(latest.map((id) => readStatus(env, id)))).filter((j) => j && !j.lost);
  return json({ jobs });
}

export default {
  async scheduled(_event, env): Promise<void> {
    await sweep(env.RESULTS, STORE_NAMES);
  },

  async fetch(req: Request, env: Env): Promise<Response> {
    const parts = new URL(req.url).pathname.split("/").filter(Boolean);
    if (parts[0] === "health") return json({ ok: true, hosted: true });
    if (parts[0] !== "api" || parts[1] !== "jobs") return json({ error: "not found" }, 404);
    if (parts.length === 2 && req.method === "POST") return submit(req, env);
    if (req.method !== "GET") return json({ error: "method not allowed" }, 405);
    if (parts.length === 2) return recent(env);
    const id = parts[2];
    if (!JOB_ID.test(id)) return json({ error: "no such job" }, 404);
    if (parts.length === 3) {
      const status = await readStatus(env, id);
      return status ? json(status) : json({ error: "no such job" }, 404);
    }
    if (parts.length === 5 && parts[3] === "files" && OUTPUTS.has(parts[4])) {
      const status = await readStatus(env, id);
      if (!status || !Array.isArray(status.outputs) || !status.outputs.includes(parts[4])) {
        return json({ error: "no such file" }, 404);
      }
      const obj = await env.RESULTS.get(`jobs/${id}/${parts[4]}`);
      if (!obj) return json({ error: "no such file" }, 404);
      return new Response(obj.body, {
        headers: {
          "Content-Type": CONTENT_TYPE[parts[4].split(".")[1]],
          "Content-Disposition": `attachment; filename="${id}-${parts[4]}"`,
        },
      });
    }
    return json({ error: "not found" }, 404);
  },
} satisfies ExportedHandler<Env>;
