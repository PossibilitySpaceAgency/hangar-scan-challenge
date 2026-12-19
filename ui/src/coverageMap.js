// Where the selected scan missed the object (Score): Judge surface samples with their distance to
// the nearest scan point, and the largest missed regions (tools/coverage_map.py; evaluation side,
// D25). Loaded only for a run of the dock's object and installation (caseNotice).
import { getFresh, getArray } from './api.js';
import { on, emit, state } from './state.js';
import { scan, caseNotice } from './scan.js';

export const cmap = { id: null, meta: null, xyz: null, dist: null, distGround: null };
let key = null;
async function load() {
  const want = state.stage === 'Score' && scan.report && !caseNotice() ? scan.id : null;
  if (want === key) return;
  key = want;
  Object.assign(cmap, { id: want, meta: null, xyz: null, dist: null, distGround: null });
  if (want) {
    const base = '/api/score/' + want + '/coverage-map';
    const got = await fetchMap(base);
    if (key !== want) return;
    Object.assign(cmap, got);
  }
  emit('cmap');
}
// dist_ground_mm: the ground robot's points alone (joint runs), for the before/after view.
async function fetchMap(base) {
  const meta = await getFresh(base + '.json').catch(() => null);
  const [xyz, dist, ground] = meta ? await Promise.all([getArray(base + '.xyz.bin'), getArray(base + '.dist_mm.bin'),
    meta.ground_only ? getArray(base + '.dist_ground_mm.bin').catch(() => null) : null]).catch(() => []) : [];
  return { meta, xyz: xyz?.data ?? null, dist: dist?.data ?? null, distGround: ground?.data ?? null };
}
export function initCoverageMap() { on('scan', load); on('stage', load); on('data', load); load(); }
// The command that writes the map for a run (managed runs keep output in runs/r/<id>/scan).
export const mapCmd = id => `uv run --locked python tools/coverage_map.py ${/^[0-9a-f]{20}$/.test(id ?? '') ? `runs/r/${id}/scan` : `runs/scan/${id}`}`;
