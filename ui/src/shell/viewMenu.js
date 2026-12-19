// View menu: every viewport filter in one place, grouped by what it shows, in workflow order.
// Groups that do not apply to the open stage or have no data are left out. The group for the open
// stage is marked; "Restore stage defaults" re-applies the stage's directed shot (shell/direction.js).
import { state, set, chooseLayer } from '../state.js';
import { D } from '../data.js';
import { motion } from '../motion.js';
import { cmap } from '../coverageMap.js';
import { seg, wire, esc } from './sec/kit.js';
import { role } from './sec/run.js';
import { vehicleName } from './dockMotion.js';

const toggle = (key, label, hint, why) => {
  const space = Object.hasOwn(state.env, key);
  // The heatmap is on unless switched off (state.heatmap), like heatmap.js draws it.
  const on = key === 'heatmap' ? state.heatmap !== false : space ? state.layers.envelope && state.env[key] : state.layers[key];
  return `<button data-layer="${key}" aria-pressed="${!!on && !why}" ${why ? 'disabled' : ''} aria-label="Show ${esc(label.toLowerCase())}" data-hint="${esc(why || hint)}"><i></i>${esc(label)}</button>`;
};
const ENVVIEW = [['classes', 'Classes', 'Candidate, unresolved and ruled-out space'], ['truth', 'vs truth', 'True surface coloured by the class it fell in (evaluation only)'], ['targets', 'Targets', 'Scan targets: where the robots must look']];
const TARGETS = [['all', 'All'], ['ground', 'Ground'], ['drone', 'Drone'], ['high', 'Uncertain', 'Faces unknown space or under 2 fixed views']];

function envelope(u) {
  const inEnv = state.stage === 'Envelope', v = inEnv ? state.envView ?? 'classes' : 'classes';
  const classes = toggle('candidate', 'Candidate', 'Space supported by measurements', u.space) + toggle('unresolved', 'Unresolved', 'Space without decisive evidence', u.space)
    + toggle('ruled_out', 'Ruled out', 'Space ruled out by measurements', u.space);
  const targets = D.targets ? TARGETS.concat(D.targets.patches.some(p => role(p) === 'explore') ? [['explore', 'Explore']] : []) : null;
  return (inEnv ? seg('envView', ENVVIEW.filter(([k]) => k !== 'targets' || D.targets), v) : '')
    + (v === 'classes' ? classes : '')
    + (v === 'targets' && targets ? seg('targets', targets, state.targets ?? 'all') : '');
}

function fleet() {
  const ids = motion.data.vehicles.map(v => [v.id, vehicleName(v)]);
  return toggle('poses', 'Estimated poses', 'Where the scanning system believes each capture was taken (its own localisation, not Sim truth)')
    + seg('bots', [['all', 'All paths'], ['ground', 'Ground'], ['drone', 'Drones'], ['none', 'None']], state.bots ?? 'all')
    + seg('follow', [['', 'Free camera'], ...ids.map(([id, n]) => [id, 'Follow ' + n])], state.follow ?? '');
}

function score() {
  return toggle('heatmap', 'Heatmap', 'Judge samples: within 3 mm, 3 to 100 mm, missed (evaluation only)')
    + (cmap.distGround ? seg('heatsrc', [['joint', 'Spot + drone'], ['ground', 'Spot alone']], state.heatmapSource === 'ground' ? 'ground' : 'joint') : '');
}

// [id, title, stages it belongs to, plan row, body or '' when it does not apply]
function groups(u) {
  const stage = state.stage, scanStage = ['Scene', 'Acquire', 'Cloud'].includes(stage);
  return [
    ['site', 'Site', ['Scene'], 'SCENE.map', toggle('structure', 'Hangar', 'Hangar structure') + toggle('volume', 'Search volume', 'Search volume outline') + toggle('treatments', 'Control targets', 'Surveyed wall and notional floor targets')],
    ['object', 'Object', [], '', toggle('ghost', 'Object mesh', 'Placed STL · evaluation truth, never read by the scanning system', u.ghost)],
    ['cams', 'Fixed cameras', ['Placement', 'Coverage'], '', toggle('fov', 'Cameras and FOV', 'Installed cameras and their fields of view', u.fov)
      + toggle('coverage', 'Coverage', 'Fixed camera visibility per search cell', u.coverage)
      + `<select id="height-band" aria-label="Coverage height" data-hint="Height range for coverage" ${!state.layers.coverage || u.coverage ? 'disabled' : ''}><option value="full">Full height</option><option value="floor" ${state.cov.band === 'floor' ? 'selected' : ''}>Floor 0–3 m</option></select>`],
    ['env', 'Envelope', ['Envelope'], 'ENV.RUN.method', stage === 'Score' ? '' : envelope(u)],
    ['fleet', 'Fleet', ['Acquire', 'Cloud'], 'SCAN.MOT.view', motion.data && scanStage && stage !== 'Scene' ? fleet() : ''],
    ['score', 'Score', ['Score'], '', stage === 'Score' && cmap.xyz ? score() : ''],
  ].filter(g => g[4]);
}

export function renderMenu(el, unavailable, source) {
  const html = groups(unavailable).map(([id, title, stages, plan, body]) =>
    `<section data-group="${id}" class="${stages.includes(state.stage) ? 'here' : ''}"${plan ? ` data-plan-id="${plan}"` : ''}><strong>${title}</strong>${body}</section>`).join('')
    + `<div class="vfoot"><button data-reset data-hint="Back to the default layers and camera of this stage">Restore stage defaults</button><small id="view-source">${esc(source)}</small></div>`;
  if (el.innerHTML !== html) el.innerHTML = html;
  let n = 0;
  for (const b of el.querySelectorAll('[data-layer][aria-pressed=true]')) n += !!b;
  return n;
}

export function wireMenu(el, reset) {
  el.addEventListener('click', e => {
    const b = e.target.closest('button'); if (!b) return;
    if (b.dataset.layer === 'heatmap') set({ heatmap: state.heatmap === false }, 'view');
    else if (b.dataset.layer) chooseLayer(b.dataset.layer, b.getAttribute('aria-pressed') !== 'true');
    else if (b.dataset.reset != null) reset();
  });
  wire(el, {
    envView: v => set({ envView: v, ...(v === 'classes' ? { layers: { ...state.layers, envelope: true } } : {}) }, 'view'),
    targets: v => set({ targets: v, envView: 'targets' }, 'view'),
    bots: v => set({ bots: v }, 'view'),
    follow: v => set({ follow: v || null }, 'view'),
    heatsrc: v => set({ heatmapSource: v === 'ground' ? 'ground' : null }, 'view'),
  });
  el.addEventListener('change', e => { if (e.target.id === 'height-band') set({ cov: { ...state.cov, band: e.target.value } }, 'view'); });
}
