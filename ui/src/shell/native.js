// Sections rewritten in the new style (build plan step 2). Sheet id → renderer. A renderer returns
// HTML from current data; optional .wire(el) binds its controls once, .after(el) fills async parts,
// .mode is the canvas study mode the section shows when you open or use it.
import { on, state, set } from '../state.js';
import * as cov from './sec/coverage.js';
import * as run from './sec/run.js';
import * as sc from './sec/scan.js';
import * as score from './sec/score.js';
import * as sub from './sec/submit.js';
import * as scene from './sec/scene.js';
import * as sen from './sec/sensors.js';
import * as plc from './sec/placement.js';
import * as mot from './sec/motion.js';

export const NATIVE = {
  'ENV.COV.paint': cov.painted, 'ENV.COV.multi': cov.multi, 'ENV.COV.occ': cov.occlusion, 'ENV.COV.truth': cov.model, 'ENV.COV.sum': cov.summary,
  'ENV.RUN.in': run.inputs, 'ENV.RUN.method': run.method, 'ENV.RUN.sum': run.summary, 'ENV.RUN.truth': run.vsTruth,
  'ENV.RUN.reg': run.regions, 'ENV.RUN.tgt': run.targets,
  'SCAN.SEN.mode': sc.modes, 'SCAN.MOT.plan': sc.plan, 'SCAN.MOT.view': mot.view, 'SCAN.MOT.path': mot.paths, 'SCAN.MOT.sum': mot.summary, 'SCAN.MOT.coll': mot.checks, 'SCAN.MOT.log': mot.log, 'SCAN.CLD.sum': sc.summary, 'SCAN.CLD.pose': sc.pose, 'SCAN.CLD.reg': sc.reg,
  'SCAN.CLD.crop': sc.crop, 'SCAN.CLD.download': sc.download, 'SCAN.CLD.prov': sc.prov,
  'SCORE.cov': score.coverage, 'SCORE.rms': score.quality, 'SCORE.time': score.time, 'SCORE.coll': score.collisions, 'SCORE.cost': score.cost, 'SCORE.env': score.envelope,
  'SUBMIT.bom': sub.bomPdf, 'SUBMIT.cfg': sub.cfg, 'SUBMIT.local': sub.local, 'SUBMIT.write': sub.writeup, 'SUBMIT.ready': sub.ready,
  'SCAN.PLT.fleet': sc.fleet, 'SCORE.curve': score.curve,
  'ENV.PLC.layout': plc.layout, 'ENV.SEN.mod': sen.modality, 'ENV.SEN.fit': sen.fit,
  'SCENE.map.parts': scene.parts, 'SCENE.vol': scene.volume, 'SCENE.vol.pitch': scene.pitch, 'SCENE.assume': scene.assume, 'SCENE.assume.thresh': scene.thresholds, 'SCENE.out': scene.summary, 'SCENE.robots': scene.deployed, SCENE: scene.steps,
};
export const hasNative = id => !!NATIVE[id];

const TOPICS = ['data', 'view', 'select', 'stage', 'scan', 'cmap'];
const GROUP = { painted: 'painted', camera: 'painted', overlap: 'overlap', occlusion: 'occlusion', model: 'model', modelCamera: 'model', hidden: 'model' };
export function renderNative(id, el) {
  const fn = NATIVE[id];
  let queued = false;
  const draw = () => {
    queued = false;
    try { el.innerHTML = fn(el); fn.after?.(el); } catch (e) { el.innerHTML = `<p class="fn fail">${id}: ${e.message}</p>`; console.error(e); }
  };
  fn.wire?.(el);
  const sec = el.closest('details');
  // Sections that drive the canvas act as an accordion: the open one is what the canvas shows.
  const focus = e => {
    if (e.target.closest('.info')) return;
    if (!sec.open) for (const d of sec.parentElement.querySelectorAll(':scope > details[data-mode]')) if (d !== sec) d.open = false;
    if (state.study?.mode !== fn.mode) set({ study: { ...state.study, mode: fn.mode } }, 'view', 'stage');
  };
  if (fn.mode && sec) {
    sec.dataset.mode = fn.mode;
    sec.open = GROUP[fn.mode] === GROUP[state.study?.mode ?? 'painted'];
    sec.querySelector('summary').addEventListener('click', focus);
  }
  const offs = TOPICS.map(t => on(t, () => { if (!queued) { queued = true; requestAnimationFrame(draw); } }));
  draw();
  return () => offs.forEach(f => f());
}
