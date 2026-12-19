// Client for the local server. Arrays arrive as raw little-endian bytes with X-Dtype / X-Shape headers.
const cache = new Map();

async function cached(key, make) {
  if (!cache.has(key)) cache.set(key, make().catch(() => null));
  return cache.get(key);
}

export const getJSON = url => cached(url, async () => {
  const r = await fetch(url);
  if (!r.ok) throw new Error(url + ' ' + r.status);
  return r.json();
});

export const getText = async url => { const r = await fetch(url); return r.ok ? r.text() : null; };

const TYPED = { float32: Float32Array, float64: Float64Array, int8: Int8Array, uint8: Uint8Array, bool: Uint8Array,
  int16: Int16Array, uint16: Uint16Array, int32: Int32Array, uint32: Uint32Array };

export const getArray = url => cached(url, async () => {
  const r = await fetch(url);
  if (!r.ok) throw new Error(url + ' ' + r.status);
  const dtype = r.headers.get('X-Dtype');
  const shape = r.headers.get('X-Shape').split(',').filter(Boolean).map(Number);
  const T = TYPED[dtype];
  if (!T) throw new Error('unsupported dtype ' + dtype);
  return { data: new T(await r.arrayBuffer()), shape, dtype };
});

// Drop cached responses under a URL prefix (after a job rewrites those files).
export const forget = prefix => { for (const k of [...cache.keys()]) if (k.startsWith(prefix)) cache.delete(k); };

export const getFresh = async url => { const r = await fetch(url); return r.ok ? r.json() : null; };

export const exists = async url => { try { return (await fetch(url, { method: 'HEAD' })).ok; } catch { return false; } };
export const index = () => { cache.delete('/api/index'); return getJSON('/api/index'); };

// sweep: a crane-sweep subfolder (crane+12); coverage comes from it, installation and mounts from the layout.
export async function loadLayout(name, sweep = null, hasMounts = true) {
  const covUrl = sweep ? `/api/coverage/${name}/${encodeURIComponent(sweep)}` : `/api/coverage/${name}`;
  const [inst, cov] = await Promise.all([getJSON(`/api/installation/${name}`), getJSON(covUrl)]);
  let arrays = null;
  if (cov) {
    const names = ['status', 'views', 'gsd_mm', 'sep60'];
    const got = await Promise.all(names.map(n => getArray(`${covUrl}/${n}.bin`)));
    arrays = Object.fromEntries(names.map((n, i) => [n, got[i]?.data ?? null]));
  }
  const mounts = hasMounts ? await getJSON(`/api/mounts/${name}`) : null;
  const evaluation = !sweep && inst ? await getJSON('/api/evaluation/'+name) : null;
  return { name, sweep, inst, cov, arrays, mounts, evaluation };
}

export const scoped = (url, run) => run ? url + '?run_id=' + encodeURIComponent(run) : url;
export async function loadEnvelope(c, p, run) {
  const meta = await getJSON(scoped(`/api/envelope/${c}/${p}`, run));
  if (!meta) return null;
  const names = ['cls', 'support', 'contradiction', 'views'];
  const got = await Promise.all(names.map(n => getArray(scoped(`/api/envelope/${c}/${p}/${n}.bin`, run))));
  return { meta, arrays: Object.fromEntries(names.map((n, i) => [n, got[i]?.data ?? null])) };
}

export const loadMask = (c, p, cam, run) => getArray(scoped(`/api/measurements/${c}/${p}/${cam}.bin`, run));
export const loadScore = (c, p, run) => getJSON(scoped(`/api/score/${c}/${p}`, run));
export const loadMeasurements = (c, p, run) => getJSON(scoped(`/api/measurements/${c}/${p}`, run));
export const loadMounts = name => getJSON(`/api/mounts/${name}`);
