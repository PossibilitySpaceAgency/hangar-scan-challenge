// Bridge: sheet sections that already have a working panel module render it until the section is
// rewritten in the new style (build plan step 2). Sheet id → legacy panel id.
import { panels } from '../panels/registry.js';
import { Pane } from '../controls/index.js';
import { ctx } from '../ctx.js';
import { on } from '../state.js';
import { hydrate } from '../inspector/index.js';

export const LEGACY = {
  'SCENE.map': 'scene.map', 'SCENE.vol': 'scene.search', 'SCENE.out': 'scene.bounds',
  'ENV.SEN.short': 'sensors.shortlist', 'ENV.SEN.lens': 'sensors.lens', 'ENV.SEN.card': 'shared.product', 'ENV.SEN.trade': 'sensors.trade',
  'ENV.PLC.layout': 'placement.layout', 'ENV.PLC.mount': 'placement.assignment', 'ENV.PLC.site': 'placement.site-mods',
  'ENV.PLC.sum': 'placement.coverage-stats', 'ENV.PLC.cmp': 'placement.compare',
  'ENV.COV.paint': 'coverage.study-controls', 'ENV.COV.sum': 'coverage.study-results', 'ENV.COV.truth': 'coverage.exposure',
  'ENV.RUN.in': 'envelope.inputs', 'ENV.RUN.method': 'envelope.evidence', 'ENV.RUN.sum': 'envelope.mask', 'ENV.RUN.reg': 'envelope.regions',
  'SCAN.SEN.card': 'shared.product', 'SCAN.PLT.card': 'shared.product', 'SCORE.case': 'score.overlays',
};
const panel = id => panels.find(p => p.id === LEGACY[id]);
export const hasLegacy = id => !!panel(id);

// Sensors and Coverage controls take a plain element; the others take a Pane folder.
const PLAIN = new Set(['Sensors', 'Coverage']);
const TOPICS = { controls: ['data', 'stage', 'scan'], results: ['data', 'select', 'view', 'scan', 'stage'], comparison: ['data', 'trade', 'stage'] };

// Render the legacy panel for a sheet id into el; returns a dispose function.
export function renderLegacy(id, el) {
  const m = panel(id);
  if (!m) return () => {};
  let pane = null, queued = false;
  const draw = () => {
    queued = false; pane?.dispose?.(); pane = null; el.innerHTML = '';
    try {
      if (m.slot === 'controls' && !PLAIN.has(m.stage)) { pane = new Pane({ container: el }); m.impl.controls(pane, ctx); }
      else if (m.slot === 'controls') m.impl.controls(el, ctx);
      else if (m.slot === 'comparison') m.impl.render(el, ctx);
      else m.impl.results(el, ctx);
      hydrate(el);
    } catch (e) { el.innerHTML = `<p class="note fail">${m.id}: ${e.message}</p>`; console.error(e); }
  };
  const later = () => { if (!queued) { queued = true; requestAnimationFrame(draw); } };
  const offs = (TOPICS[m.slot] ?? TOPICS.results).map(t => on(t, later));
  draw();
  return () => { offs.forEach(f => f()); pane?.dispose?.(); };
}
