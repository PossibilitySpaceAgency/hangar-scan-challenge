// Hosted results in the full app (VITE_STATIC only, see static.js). The app reads a scan through the
// lab's routes (/api/scans/<id>/..., /api/score/<id>/...); a hosted upload job (hsc.job/1) and a
// gallery example (examples/<id>-*) keep different files. This module answers those routes from
// them, so an uploaded scan opens in the same stages as a recorded lab run.
//   job id      20261219-000253-4255c97b  -> api/jobs/<id>/files/<name>  (Worker, R2)
//   example id  example-<model>           -> examples/<model>-<name>      (static, no cloud)
import { sampleCloud } from './replay/ply.js';

const JOB = /^\d{8}-\d{6}-[0-9a-f]{8}$/, EXAMPLE = /^example-([a-z0-9-]+)$/;
export const hostedId = id => JOB.test(id) || EXAMPLE.test(id);
const exampleOf = id => EXAMPLE.exec(id)?.[1];

const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
const array = (data, shape, dtype = 'float32') => new Response(data, { headers: { 'Content-Type': 'application/octet-stream', 'X-Dtype': dtype, 'X-Shape': shape } });
const missing = () => json({ error: 'not kept for hosted scans' }, 404);

export function hostedRoutes(real) {
  const file = (id, name) => {
    const ex = exampleOf(id);
    return real(ex ? `/examples/${ex}-${name}` : `/api/jobs/${encodeURIComponent(id)}/files/${name}`);
  };
  const read = async (id, name) => { const r = await file(id, name).catch(() => null); return r?.ok ? r.json().catch(() => null) : null; };
  const status = id => exampleOf(id) ? Promise.resolve(null) : real(`/api/jobs/${encodeURIComponent(id)}`).then(r => r.ok ? r.json() : null).catch(() => null);
  const memo = new Map(), once = (key, f) => { if (!memo.has(key)) memo.set(key, f()); return memo.get(key); };

  // The lab's telemetry report (lab/scans.py telemetry) from the job's run.json and report.json.
  function summaryOf(id, run, rep) {
    const ex = exampleOf(id), summary = { ...(rep?.pipeline_report?.run ?? run ?? {}) };
    summary.object = ex ? `${ex}/model.stl` : 'upload/model.stl';
    if (typeof summary.scan_time_s === 'number') summary.scan_time_s = { total: summary.scan_time_s };
    return { stage: rep?.pipeline?.name ?? 'ground-drone', installation: 'multiview8c03', ...summary };
  }
  async function report(id) {
    const ex = exampleOf(id);
    const [run, rep, st] = await Promise.all([read(id, 'run.json'), ex ? null : read(id, 'report.json'), status(id)]);
    if (!run && !rep) return null;
    const cloud = !!st?.outputs?.includes('scan.ply');
    return { summary: summaryOf(id, run, rep), preview_available: cloud, cloud_available: cloud, platform_poses: {},
      sensors: rep?.sensors ?? [], rounds: [], poses: [], observations: [], registration: {}, fuse: {}, coverage: {} };
  }
  // The Judge's score for the Score stage (lab offline-truth.json); examples keep only the summary.
  async function truth(id) {
    const score = exampleOf(id) ? await read(id, 'run.json') : await read(id, 'score.json');
    if (!score) return null;
    if (typeof score.points === 'number') score.points = { total: score.points };
    return { label: 'Offline truth · Judge', score, private: {}, suite: [] };
  }
  // coverage-points.bin is (x, y, z, dist_mm) float32 rows; the app wants xyz and dist apart.
  const samples = id => once('cov' + id, async () => {
    const r = await file(id, 'coverage-points.bin').catch(() => null);
    return r?.ok ? new Float32Array(await r.arrayBuffer()) : null;
  });
  async function coverage(id, part) {
    const s = await samples(id);
    if (!s) return missing();
    const n = s.length / 4, out = new Float32Array(part === 'xyz' ? n * 3 : n);
    for (let i = 0, k = 0; i < n; i++) {
      if (part === 'xyz') { out[k++] = s[4 * i]; out[k++] = s[4 * i + 1]; out[k++] = s[4 * i + 2]; } else out[i] = s[4 * i + 3];
    }
    return array(out, part === 'xyz' ? `${n},3` : `${n}`);
  }
  // A bounded sample of the job's cloud (x y z sensor scan), streamed: the PLY can be gigabytes.
  const points = id => once('pts' + id, async () => {
    const r = await file(id, 'scan.ply');
    if (!r.ok || !r.body) throw Error(`scan.ply: HTTP ${r.status}`);
    const { xyz } = await sampleCloud(r.body, () => {}, 100000, 5);
    return xyz;
  }).catch(err => { memo.delete('pts' + id); throw err; });
  async function cloud(id) {
    try { const p = await points(id); return array(p, `${p.length / 5},5`); }
    catch (err) { console.error('Hosted cloud preview failed:', err); return json({ error: String(err.message ?? err) }, 502); }
  }

  // The upload's own envelope arrays and camera masks: one raw pack indexed by arrays.json
  // (service runner _envelope_outputs); mask keys are "mask:<camera id>".
  const pack = id => once('pack' + id, async () => {
    const [index, r] = await Promise.all([read(id, 'arrays.json'), file(id, 'arrays.bin')]);
    return index && r.ok ? { index, buf: await r.arrayBuffer() } : null;
  }).catch(() => null);
  const SIZE = { int8: 1, uint8: 1, bool: 1, int16: 2, uint16: 2, int32: 4, uint32: 4, float32: 4, float64: 8 };
  async function packed(id, key) {
    const p = await pack(id), a = p?.index[key];
    if (!a) return missing();
    const n = a.shape.reduce((x, y) => x * y, 1) * SIZE[a.dtype];
    return array(p.buf.slice(a.offset, a.offset + n), a.shape.join(','), a.dtype);
  }
  const passJson = name => async id => { const v = await read(id, name); return v ? json(v) : missing(); };
  // Case routes the Envelope stage reads (/api/<kind>/upload/a[/<name>.bin]?run_id=<job>).
  const CASE = {
    envelope: (id, bin) => bin ? packed(id, bin) : passJson('envelope.json')(id),
    measurements: (id, bin) => bin ? packed(id, 'mask:' + decodeURIComponent(bin)) : passJson('measurements.json')(id),
    scan_targets: (id, bin) => bin ? missing() : passJson('scan_targets.json')(id),
  };
  const orMissing = async (v, ok) => (v = await v) ? ok(v) : missing();
  const ROUTES = {
    'scans/report.json': id => orMissing(report(id), json),
    'scans/motion.json': id => file(id, 'motion.json'),
    'scans/run-report.json': id => file(id, 'run-report.json'),
    'scans/envelope.json': passJson('envelope.json'),
    'scans/scan_targets.json': passJson('scan_targets.json'),
    'scans/envelope.cls.bin': id => packed(id, 'cls'),
    'scans/points.bin': cloud,
    'score/offline-truth.json': id => orMissing(truth(id), json),
    'score/coverage-map.json': async id => { const c = await read(id, 'coverage-map.json'); return json(c ? { ...c, ground_only: false } : null); },
    'score/coverage-map.xyz.bin': id => coverage(id, 'xyz'),
    'score/coverage-map.dist_mm.bin': id => coverage(id, 'dist'),
  };
  return async function route(url) {
    const run = url.searchParams.get('run_id');
    const c = /^\/api\/(envelope|measurements|scan_targets)\/[^/]+\/[^/]+(?:\/([^/]+)\.bin)?$/.exec(url.pathname);
    if (c && run && hostedId(run)) return CASE[c[1]](run, c[2]);
    const m = /^\/api\/(scans|score)\/([^/]+)\/([^/]+)$/.exec(url.pathname);
    if (!m || !hostedId(m[2])) return null;
    return (ROUTES[m[1] + '/' + m[3]] ?? missing)(m[2]);
  };
}
