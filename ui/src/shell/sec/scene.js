// Scene stage, native sections: map facts, structure parts (area from the painted study), the search
// grid and the assumptions every later stage uses. Hangar map only, never the object.
import { state } from '../../state.js';
import { D } from '../../data.js';
import { hero, kv, bars, empty, esc, f0, f1 } from './kit.js';
import { drill } from './drill.js';
import { wire } from './kit.js';
import { SETUP_STEPS } from '../direction.js';
import { goStep } from '../nav.js';
import { motion } from '../../motion.js';
import { info as targets } from '../../viewport/layers/treatments.js';
import { caseLabel } from '../../panels/sim/suite.js';

const vol = () => D.site?.search_volume?.[state.layout];

export function parts() {
  const p = D.layout?.evaluation?.painted?.stats?.parts;
  if (!p) return empty('Part areas come from the painted study of the active layout.', `uv run --locked python tools/design_study.py config/layouts/${state.layout}.installation.json`);
  const rows = Object.entries(p).sort((a, b) => b[1].area_m2 - a[1].area_m2), max = rows[0][1].area_m2;
  const row = ([n, v]) => ({ l: n.replace(/_/g, ' '), v: v.area_m2, max, hint: `${f1(v.ge1_pct)} % seen by ≥ 1 camera of ${state.layout}` });
  const total = rows.reduce((a, [, v]) => a + v.area_m2, 0);
  return bars(rows.slice(0, 4).map(row), { unit: 'm²', head: [`${rows.length} parts · ${f0(total)} m²`, 'Surface'] })
    + drill('scene.parts', `All ${rows.length} parts`, bars(rows.slice(4).map(row), { unit: 'm²' }));
}

// Search volume (right panel): the grid every later stage counts against. Its Grid pitch row in the
// sheet is a component of this section, so the section renders it.
export const volume = () => pitch();

export function pitch() {
  const v = vol();
  if (!v) return empty('No search grid for this layout.');
  const [nx, ny, nz] = v.grid.shape;
  return kv([['Pitch', f1(v.grid.pitch_m), 'm', 'Edge length of one search cell'], ['Cells', `${nx} × ${ny} × ${nz}`, '', 'Grid size along x, y and z'], ['In search volume', f0(v.denominator_cells), 'cells', 'Cells inside the hangar and clear of structure: the denominator for coverage'], ['Roof cavity', f0(v.cells_roof_cavity), 'cells', 'Cells above the crane runway, included']]);
}

export function assume() {
  const v = vol(), b = D.site?.map_bounds_m;
  return kv([
    b && ['Hangar', `${f0(b.max[0] - b.min[0])} × ${f0(b.max[1] - b.min[1])} × ${f0(b.max[2] - b.min[2])}`, 'm', 'Measured from the map STL'],
    v && ['Crane parked at', f1(v.crane_x_m), 'm x', 'Crane bridge position along the hangar x axis during the search'],

  ].filter(Boolean));
}

export function thresholds() {
  const rule = D.judge?.score?.rule;
  const src = ' Source: ' + (rule ? 'the Judge (' + (rule.source ?? 'cloud/1') + ')' : 'Judge thresholds cloud/1') + '.';
  return kv([['Fine coverage', rule ? f0(1000 * rule.cover_m) : '3', 'mm', 'True surface counts as covered when a scan point lies within this distance.' + src], ['Usable point', rule ? f0(1000 * rule.use_m) : '100', 'mm', 'Points farther than this from truth count against the cloud.' + src]]);
}

export function summary() {
  const s = D.site;
  if (!s) return empty('No site facts.');
  const v = vol();
  // Map triangles told a reader nothing; the sources sentence is the hero's hover (review V5).
  return hero([v && { v: f0(v.denominator_cells * v.grid.pitch_m ** 3), u: 'm³', l: 'search volume', hint: esc(`Interior of the hangar a hidden object could occupy, structure excluded. ${s.note ?? ''}`) }].filter(Boolean)) + assume() + drill('scene.grid', 'Search grid', pitch());
}

// What is in the hangar when the scan starts: the object, fixed cameras, control targets, the fleet at home.
const plural = (n, w) => (n ? `${n} ${w}${n > 1 ? 's' : ''}` : '');
function fleet() {
  const vs = motion.data?.vehicles ?? [];
  const n = kind => vs.filter(v => v.kind === kind).length;
  return vs.length ? [plural(n('ground'), 'ground robot'), plural(n('drone'), 'drone')].filter(Boolean).join(' + ') : null;
}
const objectRow = () => state.caseName && ['Object', esc(caseLabel(state.caseName)), '', 'The STL to scan, placed at this pose. The scanning system never reads it (evaluation truth, D25).'];
function cameraRow() {
  const n = D.layout?.inst?.cameras?.length;
  return n != null && ['Fixed cameras', f0(n), '', `Discovery cameras of ${D.layout?.inst?.name ?? state.layout ?? 'the installation'}: they find the object before any robot moves`];
}
const targetRows = () => [
  targets.walls > 0 && ['Wall targets (surveyed)', f0(targets.walls), '', 'Control network the ground robot localises against'],
  targets.floor > 0 && ['Floor targets (notional)', f0(targets.floor), '', 'Not used by the current localisation'],
];
const fleetRow = () => { const crew = fleet(); return crew && ['Fleet', crew, '', 'Parked at home in the SE corner (D37) until the envelope hands over scan targets']; };
export const deployed = () => kv([objectRow(), cameraRow(), ...targetRows(), fleetRow()].filter(Boolean));

// Left (SCENE): the deployment playbook as steps. Picking one directs the viewport; the dot says
// how much of that step the simulator models today (green modelled, amber assumed, red not modelled).
export function steps() {
  return `<div class="steps">${SETUP_STEPS.map((x, i) => `<button class="step" data-key="${x.id}" aria-pressed="${state.setupStep === x.id}" ${x.shot ? '' : 'data-noshot'}
    data-hint="${esc(x.q)}<br>Sim today: ${esc(x.sim)}"><span class="n">${i + 1}</span><span class="t">${esc(x.label)}</span><i class="dot" data-tone="${x.tone}"></i></button>`).join('')}</div>`;
}
steps.wire = el => wire(el, { rows: id => goStep(state.setupStep === id ? null : id) });
