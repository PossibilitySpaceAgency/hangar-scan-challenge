import { VIEW_COLORS, hex, ramp } from '../colors.js';
import { cellMesh } from './cells.js';

export const info = { shown: 0, total: 0, legend: null };
const vc = VIEW_COLORS.map(hex);

// Height band (toolbar): the full grid floor to roof (default), or the floor slab (to 3 m) where an
// object sits. The grid always counts every installed camera, roof cameras included.
export const BANDS = { full: null, floor: 2.5 };
export function clipRange(S, g, a) {
  const c = S.cov['xyz'[a]];
  const lo = g.origin_m[a], hi = g.origin_m[a] + g.pitch_m * (g.shape[a] - 1);
  if (c) return [Math.max(lo, c.min), Math.min(hi, c.max)];
  const band = BANDS[S.cov.band ?? 'full'];
  return a === 2 && band != null ? [lo, lo + band] : [lo, hi];
}

export function update(group, S, D) {
  group.children.forEach(m => { m.geometry.dispose(); m.material.dispose(); m.dispose(); });
  group.clear();
  const cov = D.layout?.cov, A = D.layout?.arrays;
  group.visible = S.layers.coverage && !(S.stage === 'Coverage' && D.study?.multiview) && !!cov && !!A;
  info.shown = 0; info.legend = null;
  if (!group.visible) return;
  const { idx, col, mode, gmax, need } = visibleCells(S, cov, A);
  info.shown = idx.length;
  info.legend = { mode, gmax, need };
  if (!idx.length) return;
  const mesh = cellMesh(cov.grid, Uint32Array.from(idx), col, S.cov.opacity, S.cov.scale);
  mesh.userData.kind = 'coverage';
  group.add(mesh);
}

function included(A, f, filter, need) {
  const views = A.views[f];
  return A.status[f] === 0 && views >= filter.min && (!filter.deficient || views < need);
}

function color(A, f, mode, gmax) {
  const v = A.views[f];
  if (mode === 'gsd') return v ? ramp(A.gsd_mm[f] / gmax) : vc[0];
  if (mode === 'sep60') return A.sep60[f] ? vc[3] : (v ? vc[1] : vc[0]);
  return vc[Math.min(v, 3)];
}

function visibleCells(S, cov, A) {
  const g = cov.grid, [nx, ny, nz] = g.shape, p = g.pitch_m, o = g.origin_m;
  const [x0, x1] = clipRange(S, g, 0), [y0, y1] = clipRange(S, g, 1), [z0, z1] = clipRange(S, g, 2);
  const need = cov.min_views_required, mode = S.cov.mode, gmax = cov.stats?.gsd_p95_mm ?? 20;
  const idx = [], col = [];
  const e = p * 1e-6;
  const iLo = Math.max(0, Math.ceil((x0 - o[0]) / p - e)), iHi = Math.min(nx - 1, Math.floor((x1 - o[0]) / p + e));
  const jLo = Math.max(0, Math.ceil((y0 - o[1]) / p - e)), jHi = Math.min(ny - 1, Math.floor((y1 - o[1]) / p + e));
  const kLo = Math.max(0, Math.ceil((z0 - o[2]) / p - e)), kHi = Math.min(nz - 1, Math.floor((z1 - o[2]) / p + e));
  info.total = A.status.reduce((n, s) => n + (s === 0), 0);
  for (let i = iLo; i <= iHi; i++) for (let j = jLo; j <= jHi; j++) for (let k = kLo; k <= kHi; k++) {
    const f = (i * ny + j) * nz + k;
    if (!included(A, f, S.cov, need)) continue;
    idx.push(f);
    const c = color(A, f, mode, gmax);
    col.push(c[0], c[1], c[2]);
  }
  return { idx, col, mode, gmax, need };
}
