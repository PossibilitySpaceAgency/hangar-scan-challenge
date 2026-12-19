// Envelope › Coverage, native sections on the design study files (runs/design/<layout>/…) and the
// truth exposure of the selected case (D25). Left sections are the canvas controls (view, camera,
// blocking part); the right summary shows the numbers of whichever view is open (project lead 12/18 08:39 PT:
// "Lists/data generally belong in the right sidebar, only the data needed to decide on left sidebar
// controls belongs there").
import { state, set } from '../../state.js';
import { D } from '../../data.js';
import { hero, kv, stack, bars, seg, truth, empty, note, tone, wire, esc, f0, f1 } from './kit.js';
import { drill } from './drill.js';


const study = patch => set({ study: { ...state.study, ...patch } }, 'view', 'stage');
const camName = i => D.layout?.inst?.cameras?.[i]?.id ?? 'cam ' + i;
const camIndex = id => (D.layout?.inst?.cameras ?? []).findIndex(c => c.id === id);
const pickCam = (id, mode) => { const i = camIndex(id); set({ selCam: state.selCam === i ? null : i, study: { ...state.study, mode } }, 'select', 'view'); };
const noStudy = () => empty('No design study for ' + (state.layout ?? 'this layout') + '.', `uv run --locked python tools/design_study.py config/layouts/${state.layout}.installation.json`);
const RAMP = ['var(--bad)', 'color-mix(in srgb,var(--good) 30%,var(--panel))', 'color-mix(in srgb,var(--good) 50%,var(--panel))', 'color-mix(in srgb,var(--good) 70%,var(--panel))', 'color-mix(in srgb,var(--good) 85%,var(--panel))', 'var(--good)'];

function cameraBars(perCam, mode) {
  const max = Math.max(...Object.values(perCam));
  return bars(Object.entries(perCam).map(([id, v]) => ({ l: id, v, max, key: id, sel: camName(state.selCam) === id && state.study.mode === mode })), { unit: 'm²', head: ['Camera', 'Area seen'] })
    .replace(/data-key="([^"]+)"/g, 'data-key="$1" data-card="cam:$1"');
}

const mode = () => state.study?.mode ?? 'painted';

// Left: view pickers and the clickable lists that filter the canvas.
export function painted() {
  const p = D.study?.painted;
  if (!p) return D.study ? noStudy() : empty('Loading design study…');
  return seg('mode', [['painted', 'Views', 'Colour the hangar by how many cameras see each surface sample'], ['camera', 'One camera', 'Paint only the selected camera']], mode() === 'camera' ? 'camera' : 'painted')
    + (mode() === 'camera' ? cameraBars(p.stats.per_camera_m2, 'camera') : '');
}
painted.wire = el => wire(el, { mode: m => study({ mode: m }), rows: id => pickCam(id, 'camera') });
painted.mode = 'painted';

const DIRS = [['probe', 'All directions', 'How many of the 14 probe directions at each cell two or more cameras see'], ['up', 'Up-facing', 'Views of an up-facing surface at each cell (tops of objects)']];
export function multi() {
  if (!D.study?.multiview) return D.study ? noStudy() : empty('Loading design study…');
  return seg('dir', DIRS, state.study.up ? 'up' : 'probe') + seg('slice', [['worst', 'Worst height', 'The horizontal slice with the fewest mean views'], ['all', 'All cells', 'Every cell: the outer shell hides the inside']], state.study.slice ?? 'worst');
}
multi.wire = el => wire(el, { dir: v => study({ mode: 'overlap', up: v === 'up' }), slice: v => study({ mode: 'overlap', slice: v }) });
multi.mode = 'overlap';

export function occlusion() {
  const o = D.study?.occlusion?.whole_volume, parts = D.study?.multiview?.parts ?? [];
  if (!o) return D.study ? noStudy() : empty('Loading design study…');
  const by = Object.entries(o.by_part).sort((a, b) => b[1].cells_below_3_views - a[1].cells_below_3_views);
  const max = by[0]?.[1].cells_below_3_views ?? 1, sel = parts[state.study.part];
  return bars(by.map(([n, v]) => ({ l: n.replace(/_/g, ' '), v: v.cells_below_3_views, max, key: n, sel: n === sel, hint: `${f0(v.cells_hidden)} cells fully hidden. Click to show only what this part blocks; again to clear.` })), { unit: 'cells', head: ['Blocking part', 'Cells < 3 views'] });
}
occlusion.wire = el => wire(el, { rows: n => { const i = (D.study?.multiview?.parts ?? []).indexOf(n); study({ mode: 'occlusion', part: state.study.part === i ? null : i }); } });
occlusion.mode = 'occlusion';

const MODEL = [['model', 'Views'], ['hidden', 'Hidden by hangar'], ['modelCamera', 'One camera']];
export function model() {
  const e = D.exposure;
  if (!e) return D.exposureError ? empty(D.exposureError) : empty(`No truth exposure for ${state.caseName ?? 'this object'}/${state.placement ?? '–'}.`, `uv run --locked python tools/run_case.py --case ${state.caseName} --placement ${state.placement}`);
  return `<div class="row">${truth()}</div>` + seg('mode', MODEL, MODEL.some(([k]) => k === mode()) ? mode() : 'model') + (mode() === 'modelCamera' ? cameraBars(e.stats.per_camera_m2, 'modelCamera') : '');
}
model.wire = el => wire(el, { mode: m => study({ mode: m }), rows: id => pickCam(id, 'modelCamera') });
model.mode = 'model';

// Right: the headline figures, then the numbers of the open view.
function paintedStats(s) {
  const area = s.area_m2, over = s.overlap_area_m2;
  const parts = Object.entries(s.parts).sort((a, b) => a[1].ge2_pct - b[1].ge2_pct);
  const row = ([n, v]) => ({ l: n.replace(/_/g, ' '), v: v.ge2_pct, max: 100, txt: f1(v.ge2_pct), hint: `${f0(v.area_m2)} m² · ≥1 view ${f1(v.ge1_pct)} % · ≥3 views ${f1(v.ge3_pct)} %` });
  return kv([['Map seen', f1(100 * (area - (over['0'] ?? 0)) / area), '%', `Interior map surface seen by at least one camera, of ${f0(area)} m² (both sides)`]])
    + stack(Object.entries(over).map(([k, v]) => ({ v, l: k === '5' ? '5+ views' : k === '1' ? '1 view' : k + ' views', c: RAMP[Math.min(5, +k)] })), { unit: 'm²' })
    + drill('cov.paint.parts', 'Visibility by surface', bars(parts.map(row), { unit: '%', head: ['Surface', '≥ 2 views'] }));
}
function overlapStats(m) {
  const s = m.stats;
  return kv([
    ['Volume ≥ 3 views', f1(s.volume_ge3_pct), '%', 'Cells seen by 3+ cameras in any direction'],
    ['Up-facing ≥ 2', f1(s.up_ge2_z_le_12m_pct), '%', 'Below 12 m'],
    ['Side-facing ≥ 2', f1(s.side_ge2_z_le_12m_pct), '%', 'Below 12 m'],
    ['Down-facing ≥ 2', f1(s.down_ge2_z_le_12m_pct), '%', 'Undersides below 12 m: the hardest for fixed cameras', tone(s.down_ge2_z_le_12m_pct, 60, 30)],
  ]) + drill('cov.multi.method', 'Method', kv([['Layout objective', f1(s.objective), '', 'The score the layout search maximised']]) + note(`Denominator: ${s.denominator}. Max incidence ${f0(m.max_incidence_deg)}°.`));
}
function occlusionStats(o) {
  return stack([
    { v: o.seen_pct, l: 'Seen', c: 'var(--good)' },
    { v: o.hidden_by_hangar_pct, l: 'Hidden by hangar', c: 'var(--warn)' },
    { v: o.out_of_frame_pct, l: 'Out of frame', c: 'var(--violet)' },
  ], { unit: '%', fmt: f1 })
    + kv([['Below 3 views because of hangar', f1(o.below_3_views_because_of_hangar_pct), '%', 'Cells that would have 3+ views in an empty box but lose them to decks, beams and the crane']])
    + drill('cov.occ.more', 'More', kv([
      ['Views lost to hangar', f0(o.views_lost_to_hangar), '', 'Camera-cell sight lines blocked by structure'],
      ['Probe directions with no view', f1(o.probes_with_no_view_pct), '%', 'Cell-direction pairs no camera sees within 75°'],
      ['Cells', f0(o.cells), '', 'Empty-hangar cells in the search volume'],
    ]));
}
function modelStats(s) {
  return `<div class="row">${truth()}<span class="fn">${esc(state.caseName)} / ${esc(state.placement)} · ${f0(s.area_m2)} m²</span></div>`
    + kv([
      ['Seen ≥ 2', f1(s.views_ge2_pct), '%'], ['Seen ≥ 3', f1(s.views_ge3_pct), '%'],
      ['Unseen because of hangar', f1(s.unseen_because_of_hangar_pct), '%', 'Would be seen in an empty box'],
      ['Up-facing ≥ 2 views', f1(s.up_facing_views_ge2_pct), '%'],
    ]);
}
const GROUPS = [
  [['painted', 'camera'], 'Painted hangar', () => D.study?.painted?.stats, paintedStats],
  [['overlap'], 'Multi-view slices', () => D.study?.multiview, overlapStats],
  [['occlusion'], 'Hangar occlusion', () => D.study?.occlusion?.whole_volume, occlusionStats],
  [['model', 'hidden', 'modelCamera'], 'Model coverage (truth)', () => D.exposure?.stats, modelStats],
];
const sumHero = (p, m, e) => [
  e && { v: f1(e.views_ge1_pct), u: '%', l: 'object seen (truth)', tone: tone(e.views_ge1_pct, 95, 80), hint: 'Selected object, simulator truth: shown to evaluate only' },
  m && { v: f1(m.probe_ge2_pct), u: '%', l: 'probes ≥ 2 views', tone: tone(m.probe_ge2_pct, 80, 60), hint: 'Cell-direction pairs seen by 2+ cameras within 75° of the surface normal' },
  p && { v: f1(p.floor_roof_views_ge2_pct), u: '%', l: 'floor ≥ 2 roof cameras', tone: tone(p.floor_roof_views_ge2_pct, 90, 70), hint: 'Floor area seen by two or more roof cameras: the floor is where an object sits' },
].filter(Boolean);

export function summary() {
  const p = D.study?.painted?.stats, m = D.study?.multiview?.stats, e = D.exposure?.stats;
  if (!p && !e) return D.study ? noStudy() : empty('Loading…');
  const g = GROUPS.find(([modes]) => modes.includes(mode())), data = g?.[2]();
  return hero(sumHero(p, m, e)) + (g && data ? `<h4 class="sub">${g[1]}</h4>` + g[3](data) : '');
}
