import assert from "node:assert/strict";
import test from "node:test";
import { DEDUPE_MS, KEEP_MS, expired, sweep } from "./src/retention.ts";

test("results expire as a set, across page boundaries, without touching unrelated keys", async () => {
  const now = Date.now();
  const file = (key, age) => ({ key, uploaded: new Date(now - age) });
  const dead = "dedupe/" + "a".repeat(64);
  const pages = {
    "dedupe/": [file(dead, DEDUPE_MS), file("dedupe/" + "b".repeat(64), 50)],
    "jobs/": [file("jobs/abc123/object.stl", 5), file("jobs/abc123/scan.ply", KEEP_MS)],
    more: [file("jobs/abc123/status.json", KEEP_MS - 1),
      file("jobs/def456/scan.ply", KEEP_MS), file("jobs/def456/status.json", KEEP_MS),
      file("jobs/def456/custom", KEEP_MS), file("jobs/def456/foo/status.json", KEEP_MS)],
  };
  const removed = [];
  const bucket = {
    async list({ prefix, cursor }) {
      return { objects: pages[cursor ?? prefix], truncated: prefix === "jobs/" && !cursor, cursor: "more" };
    },
    async delete(keys) { removed.push(...keys); },
  };
  await sweep(bucket, new Set(["scan.ply", "status.json"]), now);
  assert.deepEqual(removed, [dead, "jobs/abc123/object.stl", "jobs/def456/scan.ply", "jobs/def456/status.json"]);
  assert.equal(expired(new Date(now - KEEP_MS), now), true);
  assert.equal(expired(new Date(now - KEEP_MS + 1), now), false);
});
