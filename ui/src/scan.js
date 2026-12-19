import { replayLabel } from './shell/replayLabel.js';
import { D } from './data.js';
import { caseLabel } from './panels/sim/suite.js';
import { getArray, getFresh, forget } from './api.js';
import { state, on, emit } from './state.js';

export const scan = { running: null, ids: [], id: null, report: null, targets: null, env: null, points: null, truth: null, time: 0 };
export const depth = () => ['Acquire','Cloud'].includes(state.stage) || (state.stage === 'Score' && state.depthScore);
export const duration = () => scan.report?.summary.scan_time_s?.total ?? 0;
export function seek(t) {
  scan.time = Math.max(0, Math.min(duration(), t));
  emit('timeline');
}

export const cloudAvailable = () => scan.report?.cloud_available !== false;
const previewAvailable = () => cloudAvailable() || scan.report?.preview_available;
export const archivedCloud = 'This saved replay keeps its report, but its full PLY was pruned to save disk. Upload an STL from the object menu to scan it again and download a fresh PLY.';
export const scanFiles = () => cloudAvailable() ? ['scan.ply', 'report.json'] : ['report.json'];

const read = url => getFresh(url).catch(() => null);
let generation = 0;
async function projection() {
  const seq = ++generation;
  scan.truth = null;
  if (!depth() || !scan.report) return;
  scan.message = 'Loading…';
  const id = scan.id;
  const truth = state.stage === 'Score' ? await read('/api/score/' + id + '/offline-truth.json') : null;
  const mine = selectedObject() === state.caseName; // never draw another object's cloud (UX-010)
  const points = state.stage === 'Cloud' && mine && previewAvailable() && scan.report?.summary.points ? await getArray('/api/scans/' + id + '/points.bin') : null;
  if (seq !== generation) return;
  scan.message = projectionError(truth,points);
  Object.assign(scan, { truth, points });
  emit('scan');
}

function projectionError(truth,points) {
  if (state.stage==='Cloud' && selectedObject() !== state.caseName) return 'No scan of ' + state.caseName + ' yet';
  if (state.stage==='Cloud' && !previewAvailable()) return archivedCloud;
  if (state.stage==='Cloud' && scan.report.summary.points && !points) return 'Preview unavailable';
  if (state.stage==='Score' && !truth) return 'Judge report unavailable. Reopen Input to choose another run.';
  return '';
}

export async function selectRun(id) {
  ++generation;
  forget('/api/scans/');
  Object.assign(scan, { id, message:id ? "Loading…" : "", report:null, targets:null, env:null, points:null, truth:null, time:0 });
  emit('scan');
  if (!id) return;
  // The run's own planner input (UX-029): what its envelope handed the planners, if it kept one.
  const [report, targets] = await Promise.all([read('/api/scans/' + id + '/report.json'), read('/api/scans/' + id + '/scan_targets.json')]);
  if (id !== scan.id) return;
  Object.assign(scan, { report, targets });
  if (report) runMeta.set(id, { obj: selectedObject(), stage: report.summary?.stage });
  loadScanEnv(id);
  scan.message = report ? '' : 'Scan report unavailable. Reload the latest run.';
  emit('scan');
  await projection();
}

let library = {};
export const playbackFor = name => library[name];
let selected;
// The upload job ID identifies the scan even after the temporary STL is deleted.
export const selectedObject = () => selected?.id === scan.id && selected?.case === 'upload'
  ? 'upload' : objectOf(scan.report?.summary?.object);
export async function openRecorded(row) {
  selected = row;
  await selectRun(row.id);
  if (scan.id !== row.id || !scan.report) throw new Error('This scan is no longer available.');
  if (caseNotice()) throw new Error(caseNotice());
}
export function savedPlayback() {
  const row = library[state.caseName];
  return row && row.layout === state.layout && row.placement === state.placement && !state.sweep ? row : null;
}
export async function updatePlayback() {
  const rows = await getFresh('/api/scans/playback');
  if (!rows) throw new Error('Saved runs unavailable. Check the local server.');
  library = rows;
  return savedPlayback();
}

async function listScans() {
  const [ids] = await Promise.all([read('/api/scans'), updatePlayback().catch(() => null)]);
  if (!ids) {
    scan.message='Scan list unavailable. Reopen Input to choose another run.';
    emit('scan');
    return;
  }
  scan.ids = ids;
  return true;
}

export const objectOf = path => (path ?? '').includes('/') ? path.split('/').slice(-2, -1)[0] : null;
// Readable run names (Codex review): object · system · short id, instead of a 20-character hash.
const runMeta = new Map();
const STAGE = { 'ground-drone': 'ground + drone', 'fixed-tls': 'fixed TLS', ground: 'ground' };
export function runLabel(id) {
  if (!id) return '';
  const m = runMeta.get(id), base = /^[0-9a-f]{20}$/.test(id) ? id.slice(0, 6) : id.split('/').pop();
  if (!m?.obj) return base;
  const stage = replayLabel(id) ? 'ground only' : STAGE[m.stage] ?? m.stage ?? '?';
  return `${caseLabel(m.obj)} · ${stage} · ${base}`;
}
// Only pair a scan with its own saved camera run. A matching object name is insufficient.
async function followCase() {
  if (selected && selected.case === state.caseName && selected.placement === state.placement && selected.layout === state.layout) return;
  selected = null;
  const row = savedPlayback();
  const id = row && row.env === D.pose?.run_id ? row.scan : null;
  if (id !== scan.id) await selectRun(id);
}

export async function initScans() {
  on('stage', projection);
  on('data', followCase);
  if (await listScans()) await followCase();
}

export const sourceColor = (sensor, index) => 'hsl('+((sensor*137+index*47)%360)+',80%,56%)';

// Why the selected run is not shown for the dock's case, or null when it is (UX-010/013/018/023).
export function caseNotice() {
  const want = state.caseName;
  if (want && scan.running?.c === want) return `Scan of ${want} running (job ${scan.running.id}). Results open here when it finishes.`;
  if (!scan.report || !want) return null;
  const obj = selectedObject();
  if (obj === want) return layoutNotice();
  return `The selected scan does not match ${want}. Choose a saved run from Input.`;
}

// Did the selected scan plan from the case's Envelope run (UX-029)? Compares envelope volumes from
// the scan's own scan_targets.json (or its report) with the case's. null: nothing to compare.
const VOL = ['candidate', 'unresolved'];
export function envelopePair(caseTargets) {
  if (!scan.report || caseNotice()) return null;
  const own = scan.targets?.envelope?.volumes_m3 ?? scan.report.summary?.envelope_m3, cas = caseTargets?.envelope?.volumes_m3;
  if (!cas) return null;
  if (!own) return { unknown: true, cas };
  return { same: VOL.every(k => Math.abs((own[k] ?? 0) - (cas[k] ?? 0)) < 0.01), own, cas };
}

// The scan's own envelope grid (public/envelope.npz, UX-029 reopen): drawn instead of the case's
// Envelope run in the depth stages, so the viewport shows what the scan planned from.
async function loadScanEnv(id) {
  const meta = await read('/api/scans/' + id + '/envelope.json');
  const cls = meta ? await getArray('/api/scans/' + id + '/envelope.cls.bin').catch(() => null) : null;
  if (id !== scan.id) return;
  scan.env = cls ? { meta, arrays: { cls: cls.data } } : null;
  if (selected?.id === id && !selected.env && !selected.hostedEnv && selected.case === state.caseName && !caseNotice()) {
    Object.assign(D, { env: scan.env, targets: scan.targets, score: null, pose: null, meas: null });
    emit('data', 'view');
  }
  emit('scan');
}
const DEPTH = ['Acquire', 'Cloud', 'Score'];
export const scanEnv = S => (DEPTH.includes(S.stage) && scan.env && !caseNotice() ? scan.env : null);

// A run also belongs to the fixed-camera installation it ran with (UX-039): after Placement changes,
// its envelope, scan and score no longer describe what the UI shows. Runs that don't record one pass.
export function layoutNotice() {
  const inst = scan.report?.summary?.installation;
  if (!inst || !state.layout || inst === state.layout) return null;
  return `Selected run ${scan.id} used installation ${inst}; Placement is now ${state.layout}. Its results don't describe this layout: choose a matching run from Input.`;
}
