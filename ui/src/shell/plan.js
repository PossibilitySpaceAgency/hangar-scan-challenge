// The workflow tree, read from the plan rows the server publishes (agents/plan/workflow.csv via
// tools/system_map.py). The shell holds no copy of the tree: a rename, reorder or delete in the sheet
// shows up here with no code change. Ranking rules: agents/research/ui-fresh/README.md §5.
import { getJSON } from '../api.js';

export let ROWS = [];
export const by = {};

export async function loadPlan() {
  const plan = await getJSON('/api/plan');
  ROWS = (plan?.rows ?? []).map(r => ({ ...r, order: +r.order || 0, traces: list(r.traces), modules: list(r.modules) }));
  for (const r of ROWS) by[r.id] = r;
  return ROWS.length > 0;
}
const list = v => Array.isArray(v) ? v : String(v ?? '').split(';').map(s => s.trim()).filter(Boolean);

export const kids = (id, ui) => ROWS.filter(r => r.parent === id && (!ui || r.ui === ui)).sort((a, b) => a.order - b.order);
export const superstages = () => ROWS.filter(r => r.level === 'superstage' && r.ui === 'topbar').sort((a, b) => a.order - b.order);

// Score weights from the brief (M6 is judged but unweighted). Gates: P0 rules, submission items, judge checks.
export const WEIGHT = { M1: .30, M2: .25, M3: .20, M5: .15, M4: .10, M6: .05 };
export const isGate = t => /^[RSJ]\d/.test(t) && by[t]?.priority === 'P0';
const key = r => [r.traces.some(isGate) ? 1 : 0, Math.max(0, ...r.traces.map(t => WEIGHT[t] || 0)), -(+String(r.priority).slice(1) || 9), -r.order];
export function byImportance(a, b) {
  const A = key(a), B = key(b);
  for (let i = 0; i < A.length; i++) if (A[i] !== B[i]) return B[i] - A[i];
  return 0;
}

// Tooltip text for any node: its name and what it is for, in the sheet's plain-language purpose
// column (project lead 12/18: talk in tooltips, no superfluity). Engineering FRs, status codes and module
// ids stay in the Blueprint page.
export function about(r) {
  return `<b>${esc(r.name)}</b>${r.status === 'planned' ? ' · planned' : ''}<br>${esc(r.purpose || r.fr)}`;
}
export const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
