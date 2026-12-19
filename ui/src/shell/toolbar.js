import './views.css';
import { motion, seek } from '../motion.js';
import { state, on, set, chooseLayer } from '../state.js';
import { D } from '../data.js';
import { view, PRESETS } from '../viewport/scene.js';
import { placement } from '../viewport/layers/ghost.js';
import { scan, scanEnv, envelopePair } from '../scan.js';
import { onNav, currentShot, frame } from './nav.js';
import { ic } from './icons.js';
import { renderMenu, wireMenu } from './viewMenu.js';

const options = values => values.map(v => `<option value="${v}">${v[0].toUpperCase() + v.slice(1)}</option>`).join('');
const button = (attr, icon, label) => `<button ${attr} aria-label="${label}" data-hint="${label}">${ic(icon)}</button>`;

function sourceLabel(env, run) {
  return env ? 'Scan ' + scan.id : D.env ? (run ? 'Run ' + run : 'Demo') : 'No envelope';
}

function provenance(el, env) {
  const run = D.pose?.run_id;
  const pair = ['Acquire', 'Cloud', 'Score'].includes(state.stage) && envelopePair(D.targets);
  const mismatch = !env && D.env && run && pair && !pair.unknown && !pair.same;
  const warning = mismatch ? 'Envelope differs from scan ' + scan.id : '';
  const mark = el.querySelector('.view-warning');
  mark.hidden = !warning;
  mark.dataset.hint = warning;
  mark.setAttribute('aria-label', warning);
  return [state.layout ?? 'No installation', sourceLabel(env, run), warning].filter(Boolean).join(' · ');
}

function paintLayers(el) {
  const env = scanEnv(state);
  const source = provenance(el, env);
  const unavailable = availability(env ?? D.env);
  const fit = el.querySelector('[data-fit=object]');
  fit.disabled = !!unavailable.ghost;
  fit.dataset.hint = unavailable.ghost || 'Show and fit the object';
  el.querySelector('[popoverTarget] span').textContent = renderMenu(el.querySelector('#view-layers .vm'), unavailable, source);
}

function position(el) {
  // Keep the CSS midpoint when a page hides a panel or Activity replaces it.
  const css = getComputedStyle(el);
  const px = token => parseFloat(css.getPropertyValue(token));
  const side = Math.max(px('--left'), px('--right')) + 2 * px('--gap');
  const bottom = el.parentElement.clientWidth < el.offsetWidth + 2 * side;
  el.classList.toggle('below', bottom);
  const menu = el.querySelector('[popover]');
  const r = el.querySelector('[popovertarget]').getBoundingClientRect();
  menu.style.left = Math.max(8, Math.min(innerWidth - 224, r.right - 160)) + 'px';
  menu.style.top = bottom ? 'auto' : r.bottom + 10 + 'px';
  menu.style.bottom = bottom ? innerHeight - r.top + 10 + 'px' : 'auto';
  menu.style.maxHeight = Math.max(100, (bottom ? r.top : innerHeight - r.bottom) - 24) + 'px';
}

export function mountToolbar(el) {
  el.innerHTML = `<select id="angle" aria-label="View angle" data-hint="Choose a view and frame the object">
    ${options(Object.keys(PRESETS))}<option disabled value="free">Free</option></select>
    ${button('data-orbit', 'orbit', 'Orbit object')}
    <span class="sep"></span>
    ${button('data-fit="object"', 'box', 'Fit object')}
    ${button('data-fit="hangar"', 'hangar', 'Fit hangar')}
    <span class="sep"></span>
    <button popovertarget="view-layers" aria-label="View" data-hint="View: layers and filters">${ic('layers')}<span></span>${ic('chev')}</button>
    <select id="m-size" aria-label="Model size" data-hint="Vehicle and sensor display scale · 1× is true size">
      ${[[1, "True size"], [5, "Robots 5×"], [20, "Robots 20×"]].map(([x, l]) => `<option value="${x}">${l}</option>`).join("")}</select>
    <span hidden class="view-warning" tabindex="0">${ic('warning')}</span>
    <div id="view-layers" popover><div class="vm"></div></div>`;
  // Keep the shell tooltip above the browser's popover layer.
  const popup = el.querySelector('[popover]');
  const hint = document.querySelector('.hint');
  popup.addEventListener('toggle', () => {
    const parent = popup.matches(':popover-open') ? popup : document.body;
    if (hint) parent.append(hint);
  });
  const camera = () => {
    el.querySelector('#angle').value = view.preset;
    const orbit = el.querySelector('[data-orbit]');
    orbit.setAttribute('aria-pressed', !!view.orbiting);
    orbit.dataset.hint = view.orbiting ? 'Stop orbit' : 'Orbit object';
    orbit.innerHTML = ic(view.orbiting ? 'pause' : 'orbit');
  };
  document.addEventListener('camera', camera);
  camera();
  el.querySelector('#angle').onchange = e => view.setPreset(e.target.value);
  el.querySelector('[data-orbit]').onclick = () => view.toggleOrbit();
  el.querySelector('[data-fit=object]').onclick = () => { chooseLayer('ghost', true); view.fitObject(); };
  el.querySelector('[data-fit=hangar]').onclick = () => view.fitHangar();
  const scale = el.querySelector('#m-size');
  scale.value = motion.scale;
  scale.onchange = () => { motion.scale = +scale.value; window.__hsc.refresh(); seek(motion.t); };
  wireMenu(el.querySelector('#view-layers .vm'), () => { const s = currentShot(); set({ layers: s.layers, env: s.env, pins: {}, ...(s.envView ? { envView: s.envView } : {}), cov: { ...state.cov, band: 'full' } }, 'view'); frame(s); });
  const draw = () => paintLayers(el);
  for (const topic of ['view', 'stage', 'data', 'scan', 'cmap']) on(topic, draw);
  onNav(draw);
  draw();
  const ro = new ResizeObserver(() => position(el));
  for (const node of [el, el.parentElement, ...document.querySelectorAll('.float')]) ro.observe(node);
}

function availability(env) {
  const missing = !placement(state, D) && 'No mesh for this object and pose';
  const reason = state.sweep ? 'Choose parked crane' : D.loading ? 'Loading…' : 'Run Envelope to generate';
  const unavailable = { ghost: missing, fov: !D.layout?.inst && 'No installation',
    coverage: !D.layout?.arrays && !D.study && 'Coverage unavailable' };
  unavailable.space = !env?.arrays?.cls && reason;
  unavailable.envelope = unavailable.space;
  return unavailable;
}
