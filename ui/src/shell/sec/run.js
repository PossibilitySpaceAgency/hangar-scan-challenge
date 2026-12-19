// Envelope › Overview, native sections on the selected case: change masks in, envelope.json out,
// Judge score.json against truth (D25), and the hand-off to scan planning (scan_targets.json).
import { state, set, chooseLayer } from '../../state.js';
import { D } from '../../data.js';
import { scan } from '../../scan.js';
import { loadMask, getJSON, scoped } from '../../api.js';
import { hero, kv, stack, bars, seg, truth, empty, note, wire, esc, f0, f1, f2 } from './kit.js';
import { who, keep } from '../../viewport/layers/targets.js';
import { drill } from './drill.js';

const CLS = { ruled_out: 'var(--env-ruled)', candidate: 'var(--env-cand)', unresolved: 'var(--env-unres)', excluded: 'var(--raise)' };
const NAMES = { ruled_out: 'Ruled out', candidate: 'Candidate', unresolved: 'Unresolved', excluded: 'Excluded', outside_grid: 'Outside grid' };
const noEnv = () => scanVolumes() ?? empty(D.loading ? 'Loading Envelope…' : state.sweep ? 'Choose the parked crane to compare an Envelope.' :
  'No envelope for this selection. Choose a saved run from Input.');
// A hosted upload keeps only the envelope's volumes (run summary), not its grid or camera masks.
function scanVolumes() {
  const v = !D.loading && !state.sweep && scan.report?.summary?.envelope_m3;
  if (!v) return null;
  return hero([
    { v: f0(v.candidate), u: 'm³', l: 'candidate', hint: 'Space the cameras say may hold the object' },
    { v: f0(v.unresolved), u: 'm³', l: 'unresolved', hint: 'No camera could rule it in or out' },
    { v: f0(v.ruled_out), u: 'm³', l: 'ruled out', hint: 'Space the cameras saw empty' },
  ]) + note('This scan kept the envelope volumes only. The 3D envelope and camera masks stay on the scan server.');
}
export const view = v => set({ envView: v }, 'view');

// Inputs: one change mask per camera (what System measured). The dock already names the object,
// pose and installation, so the section is the masks alone: a one-line range, thumbnails on demand.
export function inputs() {
  const cams = D.meas?.cameras ?? [];
  if (!D.env) return noEnv();
  return kv([['Changed pixels', '<span data-range>…</span>', '%', `Per camera, across ${cams.length} change masks (downsample × ${f0(D.env.meta.method?.downsample)})`]])
    + drill('run.masks', `${cams.length} change masks`, `<div class="masks">${cams.map(c => `<button class="mk" data-key="${esc(c)}" data-hint="Change mask of ${esc(c)}: violet = changed from the empty-hangar background, grey = no data"><canvas data-cam="${esc(c)}"></canvas><span>${esc(c)}</span><b data-pct="${esc(c)}"></b></button>`).join('')}</div>`);
}
inputs.after = async el => {
  let lo = Infinity, hi = -Infinity;
  for (const cv of el.querySelectorAll('canvas[data-cam]')) {
    const mask = await loadMask(state.caseName, state.placement, encodeURIComponent(cv.dataset.cam), D.pose?.run_id);
    if (!mask || !cv.isConnected) continue;
    [cv.height, cv.width] = mask.shape;
    const g = cv.getContext('2d'), img = g.createImageData(cv.width, cv.height), css = getComputedStyle(document.documentElement);
    const rgb = k => { const c = document.createElement('i'); c.style.color = css.getPropertyValue(k); document.body.append(c); const v = getComputedStyle(c).color.match(/\d+/g).map(Number); c.remove(); return v; };
    const on = rgb('--env-cand'), off = rgb('--canvas'), none = rgb('--faint');
    let changed = 0;
    mask.data.forEach((v, i) => { if (v === 1) changed++; img.data.set([...(v === 1 ? on : v === 255 ? none : off), 255], i * 4); });
    g.putImageData(img, 0, 0);
    const pct = 100 * changed / mask.data.length;
    el.querySelector(`[data-pct="${CSS.escape(cv.dataset.cam)}"]`).textContent = f1(pct) + ' %';
    lo = Math.min(lo, pct); hi = Math.max(hi, pct);
    const r = el.querySelector('[data-range]'); if (r) r.textContent = lo === hi ? f1(lo) : `${f1(lo)}–${f1(hi)}`;
  }
};
inputs.wire = el => wire(el, { rows: id => { const i = (D.layout?.inst?.cameras ?? []).findIndex(c => c.id === id); set({ selCam: state.selCam === i ? null : i }, 'select', 'view'); } });

const PARAMS = { pitch_m: ['Voxel pitch', 'm'], min_support: ['Min support', 'views', 'Cameras that must see a change before a cell can be candidate'], min_contradictions: ['Rule out at', 'views', 'Cameras that see through a cell before it is ruled out'], structure_margin_m: ['Structure margin', 'm'], crane_margin_px: ['Crane margin', 'px'] };
const VIEWS = [['classes', 'Classes', 'Envelope classes on the canvas'], ['truth', 'vs truth', 'True surface coloured by the class it fell in (simulator truth, evaluation only)'], ['targets', 'Scan targets', 'Where the moving sensors must look']];
const TF = n => [['all', 'All'], ['ground', 'Ground'], ['drone', 'Drone'], ...(n ? [['explore', 'Explore']] : []), ['high', 'Uncertain', 'High uncertainty: faces unknown space or under 2 fixed views']];
// Left: what the canvas shows (project lead 12/18 08:39 PT: controls left, data right).
export function method() {
  if (!D.env) return noEnv();
  const v = state.envView ?? 'classes';
  return seg('view', VIEWS, v)
    + (v === 'classes' ? seg('cls', [['candidate', 'Candidate'], ['unresolved', 'Unresolved'], ['ruled_out', 'Ruled out']].map(([k, l]) => [k, l, 'Show or hide this class']), '').replace(/data-v="(\w+)" aria-pressed="false"/g, (m, k) => `data-v="${k}" aria-pressed="${!!state.env[k] && state.layers.envelope}"`) : '')
    + (v === 'targets' && D.targets ? seg('tf', TF(D.targets.patches.some(p => role(p) === 'explore')), state.targets ?? 'all') : '');
}
method.wire = el => wire(el, { view, cls: k => { chooseLayer(k, !state.env[k]); if (state.envView !== 'classes') view('classes'); }, tf: v => set({ targets: v, envView: 'targets' }, 'view') });

// Right: what the envelope says (System output, truth-free).
export function summary() {
  if (!D.env) return noEnv();
  const v = D.env.meta.volumes_m3, search = v.ruled_out + v.candidate + v.unresolved, m = D.env.meta.method ?? {}, params = m.params ?? {};
  return hero([
    { v: f0(v.candidate), u: 'm³', l: 'candidate', hint: 'Volume the object may occupy: what the scan stage must look at' },
    { v: f0(v.unresolved), u: 'm³', l: 'unresolved', hint: 'No camera could rule it in or out: only a moving sensor can settle it', tone: v.unresolved > v.candidate ? 'warn' : '' },
    { v: f1(100 * (v.candidate + v.unresolved) / search), u: '%', l: 'still open', hint: 'Candidate + unresolved as a share of the search volume' },
  ])
    + stack(['ruled_out', 'candidate', 'unresolved'].map(k => ({ v: v[k], l: NAMES[k], c: CLS[k] })), { unit: 'm³' })
    + drill('run.method', 'Method', kv([
      ['Search volume', f0(search), 'm³', `${f0(v.excluded)} m³ structure or above roof excluded`],
      ...Object.entries(PARAMS).filter(([k]) => params[k] != null).map(([k, [l, u, h]]) => [l, String(params[k]), u, h]),
      ['Carve', esc(m.name ?? 'not recorded'), '', `${f0(m.search_cells)} cells searched`],
    ]));
}

// Right: Judge score.json, truth (D25).
const pass = ok => ok == null ? ['unknown', ''] : [ok ? 'pass' : 'fail', ok ? 'good' : 'bad'];
const ratio = s => s.candidate_to_surface_cells ?? s.candidate_to_true_volume ?? null;
// The two headline numbers of the envelope against truth (also Score › Envelope quality).
export function truthHero(s) {
  const [, e3t] = pass(s.checks?.E3_surface_retained);
  return hero([
    { v: f1(100 * s.surface_retained), u: '%', l: 'surface retained', tone: e3t, hint: 'Must pass: true surface inside candidate or unresolved space. Anything ruled out is lost to the scan stage' },
    { v: f2(ratio(s)), u: '×', l: 'candidate ÷ surface cells', tone: ratio(s) == null ? '' : ratio(s) <= 3 ? 'good' : 'warn', hint: 'How loose the envelope is: candidate cells per true-surface cell' },
  ]);
}
export function vsTruth() {
  const s = D.score;
  if (!s) return '';
  const share = s.surface_share ?? {}, c = s.checks ?? {}, [e3, e3t] = pass(c.E3_surface_retained), [e5, e5t] = pass(c.E5_useful), t = s.timing_s ?? {};
  return `<div class="row">${truth()}</div>`
    + truthHero(s)
    + stack(Object.entries(share).map(([k, v]) => ({ v: 100 * v, l: NAMES[k] ?? k, c: CLS[k] ?? 'var(--faint)' })), { unit: '%', fmt: f1 })
    + kv([
      ['Candidate precision', f1(100 * s.candidate_precision), '%', 'Candidate cells that hold object surface'],
      ['Regions touching object', `${f0(s.regions_touching_object)} / ${f0(s.regions)}`, '', 'The rest are ghosts: candidate space with no object in it'],
      ['Surface retained', e3, '', 'Gate: no true surface ruled out', e3t],
      ['Useful', e5, '', 'The envelope rules out enough to help the scan stage', e5t],
    ])
    + drill('run.truth.time', 'Timing', kv([['Sim', f1(t.sim), 's'], ['System', f1(t.system), 's']]));
}

export function regions() {
  const r = D.env?.meta.regions;
  if (!r || (r.length < 2 && !state.region)) return '';
  const max = r[0]?.volume_m3 ?? 1, small = r.filter(x => x.volume_m3 < 1).length;
  const row = x => ({ l: '#' + x.id, v: x.volume_m3, max, key: x.id, sel: state.region?.id === x.id, txt: f1(x.volume_m3), hint: `${f0(x.cells)} cells · support ${f1(x.mean_support)} views · centre ${x.centroid_m.map(f1).join(', ')} m. Click to outline.` });
  return kv([['Candidate regions', f0(r.length), ''], ...(small ? [['Under 1 m³', f0(small), '', 'Small isolated regions are usually floor ghosts', 'warn']] : [])])
    + (r.length > 1 ? bars(r.slice(0, 5).map(row), { unit: 'm³', head: ['Largest', 'Volume'] }) + (r.length > 5 ? drill('run.regions', `All ${r.length} regions`, bars(r.slice(5, 40).map(row), { unit: 'm³' })) : '') : '');
}
regions.wire = el => wire(el, { rows: id => { const x = D.env.meta.regions.find(g => g.id === +id); set({ region: state.region?.id === x.id ? null : x, envView: 'classes', layers: { ...state.layers, envelope: true }, env: { ...state.env, candidate: true } }, 'view', 'select'); } });

// Right: the hand-off to scan planning. Truth-free (hsc.scan_targets/1). E-6 assigns each patch to
// the ground robot, the drone, or explore (neither reaches it) and scores its value; older files
// fall back to the height-based access label.
const ROLE = { ground: 'ground', air: 'drone', explore: 'explore' };
export const role = p => ROLE[who(p)];
const NAME = { ground: 'Ground robot', drone: 'Drone', explore: 'Explore' };
const COL = { ground: 'var(--ground)', drone: 'var(--drone)', explore: 'var(--warn)' };
const HINT = { ground: 'A ground viewpoint on the floor or a catwalk deck sees it head-on within range', drone: 'Only an air viewpoint reaches it: above 0.8 m, clear of the map, with a clear sight line', explore: 'Neither platform reaches it yet: explore the gap first' };
export const targetsUrl = () => scoped(`/api/scan_targets/${state.caseName}/${state.placement}`, D.pose?.run_id);
export async function loadTargets() {
  const pl = D.pose;
  const targets = pl?.scan_targets ? await getJSON(targetsUrl()) : null;
  if (D.pose === pl) D.targets = targets;
  // A filter with no patches in this case (e.g. Explore on an older run) would hide every tile: reset.
  if (targets && state.targets && state.targets !== 'all' && !targets.patches.some(p => keep(p, state.targets))) state.targets = 'all';
  return D.targets;
}
function tally(patches) {
  const area = {}, value = {}, n = {};
  let free = 0, hi = 0;
  for (const p of patches) {
    const r = role(p);
    area[r] = (area[r] ?? 0) + p.area_m2; value[r] = (value[r] ?? 0) + (p.value ?? 0); n[r] = (n[r] ?? 0) + 1;
    if (p.uncertainty === 'high') hi += p.area_m2;
    if (p.reach ? p.reach[who(p)] : p.viewpoint_free) free++;
  }
  return { area, value, n, free, hi };
}
const gapRows = gaps => [...gaps].sort((a, b) => (a.rank ?? 0) - (b.rank ?? 0) || b.volume_m3 - a.volume_m3).slice(0, 5)
  .map((g, i) => [`Gap ${i + 1}`, `${g.contact_m2 == null ? '' : f0(g.contact_m2) + ' m² contact · '}${f1(g.volume_m3)}`, 'm³', `Centre ${g.centroid_m.map(f1).join(', ')} m · access ${g.access}. Ranked by contact area with the candidate, then volume.`]);
export function targets() {
  const t = D.targets;
  if (!t) return '';
  const { area, value, n, free, hi } = tally(t.patches), roles = ['ground', 'drone', 'explore'].filter(r => n[r]);
  const assigned = t.patches.some(p => p.assign), sum = Object.values(area).reduce((a, b) => a + b, 0);
  return hero([
    { v: f0(sum), u: 'm²', l: 'to scan', hint: `${f0(t.patches.length)} patches: candidate boundary faces in 2 m bins, directions to look from` },
    { v: f0(100 * hi / (sum || 1)), u: '%', l: 'high uncertainty', hint: `${f0(hi)} m² faces unknown space or has fewer than 2 fixed-camera views`, tone: hi > sum / 2 ? 'warn' : '' },
    { v: f0(100 * free / (t.patches.length || 1)), u: '%', l: assigned ? 'reachable' : 'viewpoint free', tone: free < t.patches.length ? 'warn' : '', hint: assigned ? 'Patches whose assigned platform has a valid viewpoint (range, incidence, clearance, clear sight line)' : 'The suggested standoff point is ruled-out space at least 0.5 m from structure' },
  ])
    + stack(roles.map(r => ({ v: assigned ? value[r] : area[r], l: NAME[r], c: COL[r], hint: `${HINT[r]} · ${f0(n[r])} patches · ${f0(area[r])} m²` })), assigned ? { unit: 'value', fmt: f1, cap: 'Assigned by target value' } : { unit: 'm²', cap: 'Split by area' })
    + kv([['Gaps', f0(t.gaps.length), '', 'Unresolved space touching a candidate, cut into 8 m tiles: only a moving sensor settles it']])
    + drill('run.tgt.more', 'Largest gaps and keep-out', kv([
      ...gapRows(t.gaps),
      ['Keep-out', esc(t.keep_out.classes.join(' + ')) + ` +${f1(t.keep_out.margin_m)} m`, '', 'Classes a platform must not enter, inflated by this margin'],
    ]))
    + (assigned ? '' : note('Older run: platforms assigned by height only. Rerun the case for checked assignments.'));
}
