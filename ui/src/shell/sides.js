import { state, on } from '../state.js';
import { by, about, esc } from './plan.js';
import { nav, active, go, fold, onNav } from './nav.js';
import { renderLegacy } from './legacy.js';
import { renderNative, hasNative } from './native.js';
import { panels } from '../panels/registry.js';
import { ic } from './icons.js';
import { ctx } from '../ctx.js';
import './cards.js';

const info = r => `<button class="info" aria-label="About ${esc(r.name)}" data-hint="${esc(about(r) + (r.traces.length ? '<br>' + r.traces.join(' · ') : ''))}">${ic('info')}</button>`;
const foldBtn = side => `<button class="fold" data-fold="${side}" aria-expanded="${!nav.fold[side]}" aria-label="${nav.fold[side] ? 'Expand' : 'Collapse'} panel" data-hint="${nav.fold[side] ? 'Expand' : 'Collapse'} panel (${side === 'left' ? '[' : ']'})">${ic('chev')}</button>`;

// The plan includes engineering studies and backlog. Only mount tasks for this view.
// Each group is [title, ...plan ids]. A leading minus opens the group on demand.
const views = {
  SCENE: [[['Deployment playbook','SCENE']], [['Deployed','SCENE.robots'], ['Hangar','SCENE.out'], ['-Structure areas','SCENE.map.parts']]],
  'ENV.PLC': [[['Mounts','ENV.PLC.mount'], ['Installed optics','ENV.SEN.fit'], ['Layout','ENV.PLC.layout']], [['Installation summary','ENV.PLC.sum']]],
  'ENV.COV': [[['Painted hangar','ENV.COV.paint'], ['Multi-view slices','ENV.COV.multi'], ['Hangar occlusion','ENV.COV.occ'], ['Model coverage','ENV.COV.truth']], [['Visibility','ENV.COV.sum']]],
  'ENV.RUN': [[], [['Envelope summary','ENV.RUN.sum'], ['Scan targets','ENV.RUN.tgt'], ['Regions','ENV.RUN.reg'], ['Envelope vs truth','ENV.RUN.truth'], ['-Camera inputs','ENV.RUN.in']]],
  'SCAN.PLT': [[['Fleet and sensors','SCAN.PLT.fleet']], [['Recorded sensor modes','SCAN.SEN.mode']]],
  'SCAN.MOT': [[], [['Plan summary','SCAN.MOT.sum','SCAN.MOT.plan'], ['Trajectories','SCAN.MOT.path'], ['Collision checks','SCAN.MOT.coll'], ['Collision log','SCAN.MOT.log']]],
  'SCAN.CLD': [[], [['Cloud summary','SCAN.CLD.sum'], ['Download','SCAN.CLD.download'], ['-How the cloud was built','SCAN.CLD.pose','SCAN.CLD.reg','SCAN.CLD.crop','SCAN.CLD.prov']]],
  SCORE: [[], [['Coverage','SCORE.cov'], ['Output quality','SCORE.rms'], ['Time to full scan','SCORE.time'], ['Collisions','SCORE.coll'], ['Cost','SCORE.cost'], ['-Evaluation details','SCENE.assume.thresh','SCORE.env']]],
  SUBMIT: [[['Bill of materials','SUBMIT.bom','SUBMIT.write'], ['Sensor configuration','SUBMIT.cfg'], ['-Reproduce locally','SUBMIT.local']], []],
};
let disposers = [];
function section([name, ...ids], left) {
  const id = ids[0], truth = id.endsWith('.truth') ? '<span class="chip truth">truth</span>' : '';
  const body = ids.map(k => `<div data-mount="${k}"></div>`).join('');
  return `<details class="${left ? 'sec' : 'out'}" data-plan-id="${id}" ${name.startsWith('-') ? '' : 'open'}>
    <summary>${ic('chev','chv')}<span class="t">${esc(name.replace(/^-/, ''))}</span>${truth}${info(by[id])}</summary>
    <div class="${left ? 'body' : 'obody'}">${body}</div></details>`;
}

function panel(sub, side) {
  const left = side === 'left', groups = views[sub.id]?.[left ? 0 : 1] ?? [];
  const title = left ? sub.name : sub.id === 'SCORE' ? 'Score' : 'Results';
  return `<div class="phead"><b>${esc(title)}</b>${foldBtn(side)}</div>`
    + (left ? '' : '<div class="insp" data-mount-legacy="shared.selection"></div>')
    + groups.map(g => section(g, left)).join('');
}

function dedupe() {
  const seen = new Set();
  for (const panel of document.querySelectorAll('#left, #right')) {
    for (const sec of panel.querySelectorAll(':scope > details')) {
      let visible = false;
      for (const body of sec.querySelectorAll('[data-mount]')) {
        for (const el of body.querySelectorAll('.empty, .seg[data-seg="run"]')) {
          const key = el.matches('.seg') ? 'run-picker' : el.textContent.trim();
          el.hidden = seen.has(key) || el.dataset.nd === '0 contacts';
          if (!panel.classList.contains('collapsed')) seen.add(key);
        }
        body.hidden = ![...body.children].some(el => !el.hidden);
        visible ||= !body.hidden;
      }
      sec.hidden = !visible;
    }
    panel.hidden = !panel.querySelector(':scope > details:not([hidden]), .insp:not([hidden])');
  }
}
function watch(...panels) {
  let q = false;
  const mo = new MutationObserver(() => { if (!q) { q = true; requestAnimationFrame(() => { q = false; mo.disconnect(); dedupe(); obs(); }); } });
  // Content changes anywhere in a panel, and a panel folding (its class), both rerun the pass.
  const obs = () => panels.forEach(p => mo.observe(p, { childList: true, subtree: true, attributes: true, attributeFilter: ['class'] }));
  obs();
}

export function mountSides() {
  const L = document.getElementById('left'), R = document.getElementById('right');
  watch(L, R);
  const draw = () => {
    disposers.forEach(f => f()); disposers = [];
    const { sub } = active();
    L.classList.toggle('collapsed', nav.fold.left); R.classList.toggle('collapsed', nav.fold.right);
    L.innerHTML = panel(sub, 'left');
    L.hidden = !L.innerHTML;
    R.innerHTML = panel(sub, 'right');
    for (const el of document.querySelectorAll('#left [data-mount], #right [data-mount]')) {
      const id = el.dataset.mount;
      disposers.push((hasNative(id) ? renderNative : renderLegacy)(id, el));
    }
    const sel = R.querySelector('[data-mount-legacy]'), m = panels.find(p => p.id === 'shared.selection');
    if (m) {
      // A camera stepped by the timeline shows its mask, not its product card.
      const picked = () => (state.selCam != null && state.selFrom !== 'timeline') || state.selCell != null || !!state.selProduct;
      const paint = () => { sel.innerHTML = ''; if (picked()) try { m.impl.results(sel, ctx); } catch { sel.innerHTML = ''; } sel.hidden = !picked() || !sel.textContent.trim(); };
      disposers.push(on('select', paint), on('data', paint)); paint();
    }
    dedupe();
  };
  document.addEventListener('click', e => {
    const t = e.target.closest('button'); if (!t) return;
    if (t.dataset.fold) fold(t.dataset.fold);
    else if (t.dataset.sub) go(null, t.dataset.sub);
  });
  document.addEventListener('keydown', e => {
    if (e.target.closest?.('input,select,textarea') || e.metaKey || e.ctrlKey || e.altKey) return;
    const side = { '[': 'left', ']': 'right' }[e.key]; if (side) fold(side);
  });
  on('select', () => { if (state.selCam != null || state.selCell != null || state.selProduct) { if (nav.fold.right) fold('right', false); } });
  onNav(draw); draw();
}
