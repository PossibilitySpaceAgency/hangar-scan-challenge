/** R2 timestamps are authoritative. Keep a result set together through day seven. */
export const KEEP_MS = 7 * 24 * 3600_000;
export const DEDUPE_MS = 3600_000;

export function expired(uploaded: Date, now = Date.now()): boolean {
  return now - uploaded.getTime() >= KEEP_MS;
}

/** Delete only recognized job artifacts. A stale container may leave an incomplete set.
 * Use the newest write in a group so a late result never shortens its download window. */
export async function sweep(bucket: R2Bucket, names: Set<string>, now = Date.now()): Promise<void> {
  let cursor: string | undefined;
  do {
    const page = await bucket.list({ prefix: "dedupe/", cursor });
    const old = page.objects.filter(o => /^dedupe\/[a-f0-9]{64}$/.test(o.key)
      && now - o.uploaded.getTime() >= DEDUPE_MS);
    if (old.length) await bucket.delete(old.map(o => o.key));
    cursor = page.truncated ? page.cursor : undefined;
  } while (cursor);

  // R2 lists lexicographically. Carry the last group across page boundaries.
  let prefix = "";
  let files: R2Object[] = [];
  async function flush(): Promise<void> {
    if (!files.length) return;
    const remove = files.every(f => expired(f.uploaded, now))
      ? files : files.filter(f => f.key === prefix + "object.stl");
    if (remove.length) await bucket.delete(remove.map(f => f.key));
  }
  do {
    const page = await bucket.list({ prefix: "jobs/", cursor });
    for (const file of page.objects) {
      const [_, id, name, extra] = file.key.split("/");
      if (extra !== undefined || !/^[a-z0-9][a-z0-9-]{5,63}$/.test(id)
          || !(names.has(name) || name === "object.stl")) continue;
      const next = `jobs/${id}/`;
      if (next !== prefix) {
        await flush();
        prefix = next;
        files = [];
      }
      files.push(file);
    }
    cursor = page.truncated ? page.cursor : undefined;
  } while (cursor);
  await flush();
}
