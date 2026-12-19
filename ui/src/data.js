// Loaded artifacts for the current selection. Server files only; nothing computed that others depend on.
import { suite, DEFAULT_CASE, selectable } from './panels/sim/suite.js';
import * as api from './api.js';
import { state, set } from './state.js';

export const D = { index: null, layout: null, bundles: new Map(), env: null, score: null, meas: null, error: null };

export async function bundle(name, sweep = null) {
  const key = sweep ? `${name}/${sweep}` : name;
  if (!D.bundles.has(key)) D.bundles.set(key, await api.loadLayout(name, sweep, D.index?.layouts.find(l => l.name === name)?.mounts !== false));
  return D.bundles.get(key);
}
export const sweepsOf = name => D.index?.layouts.find(l => l.name === name)?.sweeps ?? [];

function savedCase(cases) {
  // A fresh browser has no saved case: fall through to firstRunnable (D36 default), never cases[0] (UX-012).
  const entry = cases.find(x => x.case === state.caseName && selectable(x.case)) ?? cases.find(x => x.case === DEFAULT_CASE);
  if (!entry) return null;
  const pose = entry.placements.find(x => x.placement === state.placement) ?? entry.placements[0];
  return [entry.case, pose?.placement ?? null];
}

// One-time move off the 787 for sessions saved before D36 (the 787 stays selectable).
function leave787() {
  try { if (!localStorage.getItem('hsc-d36')) { localStorage.setItem('hsc-d36', '1'); if (state.caseName === 'b787') state.caseName = null; } } catch { /* ignore */ }
}
export async function init(fallback) {
  [D.index, D.modules, D.site, D.catalog] = await Promise.all(['/api/index', '/api/modules', '/api/site', '/api/catalog'].map(api.getJSON));
  if (!D.index) { D.error = 'Server unreachable. Start it with: uv run --locked python -m hangar.lab.server'; return; }
  const index=await api.getJSON('/api/bom');
  const ids=(index?.assemblies ?? []).map(a=>a.id).filter(id=>D.index.assemblies.includes(id));
  D.boms=(await Promise.all(ids.map(id=>api.getJSON('/api/bom/'+id)))).filter(Boolean);
  const withCov = D.index.layouts.filter(l => l.installation);
  const names = withCov.map(l => l.name);
  const pick = names.includes(state.layout) ? state.layout : (names.includes('multiview8c03') ? 'multiview8c03' : names[0] ?? null);
  leave787();
  const [c, p] = suite?.case.some(x => x.id === state.caseName && x.placements.some(q => q.name === state.placement && !q.held_out))
    ? [state.caseName, state.placement] : savedCase(D.index.cases) ?? fallback();
  const compare = state.compare.filter(n => names.includes(n));
  set({ layout: pick, caseName: c, placement: p, compare: compare.length ? compare : names.slice(0, 3) });
  await loadLayout(pick, state.sweep);
}

let layoutRequest = 0, request = 0;
export async function loadLayout(name, sweep = null) {
  const token = ++layoutRequest;
  const sw = sweep && sweepsOf(name).includes(sweep) ? sweep : null;
  const layout = name ? await bundle(name, sw) : null;
  if (token !== layoutRequest) return;
  D.layout = layout;
  set({ layout: name, sweep: sw, selCam: null, selCell: null });
  await loadCase(state.caseName, state.placement);
}

function matchingPose(c, p, id) {
  const matches = r => r.case === c && r.placement === p && r.layout === state.layout && (!id || r.run_id === id);
  // Demo fixtures have no run identity. Never substitute unverified files for a live case.
  const fixture = c?.startsWith('demo-') && D.index.cases.find(x => x.case === c)?.placements.find(x => x.placement === p);
  return state.sweep ? null : D.index.case_runs?.find(matches) ?? fixture;
}

const matchesLayout = env => env?.arrays.cls && env.meta.installation === (D.layout?.inst?.name ?? state.layout);

export async function loadCase(c, p, pair) {
  const token = ++request;
  const pose = pair === null ? null : matchingPose(c, p, pair);
  const run = pose?.run_id;
  Object.assign(D, { pose, env: null, score: null, meas: null, targets: null, exposure: null, loading: !!pose });
  set({ caseName: c, placement: p, region: null, mask: null }, 'data', 'select', 'view');
  const [env, score, meas] = await Promise.all([
    pose?.envelope ? api.loadEnvelope(c, p, run) : null,
    pose?.score ? api.loadScore(c, p, run) : null,
    pose?.measurements ? api.loadMeasurements(c, p, run) : null,
  ]);
  if (token !== request) return;
  D.loading = false;
  if (matchesLayout(env))
    Object.assign(D, { env, score, meas });
  else D.pose = null;
  D.runVersion = token;
  set({}, 'data', 'view');
}

// Envelope was built for a named installation. It is stale when the active layout differs.
export const envelopeStale = () => !!D.env && !!D.layout && D.env.meta.installation !== (D.layout.inst?.name ?? D.layout.name);
export const hasScore = () => !!D.score;
export const grid = () => D.layout?.cov?.grid ?? null;
