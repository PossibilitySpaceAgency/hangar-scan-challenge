import { on, state } from '../state.js';
import { caseLabel } from '../panels/sim/suite.js';
import { superstages, about, esc } from './plan.js';
import { active, go, onNav } from './nav.js';
import { stageButton } from './stages.js';
import { ic } from './icons.js';

const WHY = { done: 'Available', todo: 'No saved result' };

function headline(head) {
  if (head?.v == null) return '';
  const unit = head.u === '%' ? '%' : head.u ? ' ' + head.u : '';
  return head.v + unit;
}

// Never truncate a number or silently drop its unit. Keep the exact value in the hint.
function compact(head) {
  const full = headline(head);
  if (full.length <= 8) return full;
  const tight = full.replaceAll(' ', '');
  if (tight.length <= 8) return tight;
  const n = Number(head.v);
  if (!Number.isFinite(n)) return '';
  const short = new Intl.NumberFormat('en', { notation: 'compact', maximumSignificantDigits: 3 }).format(n) + head.u;
  return short.length <= 8 ? short : '';
}

function result({ id, state, head }) {
  if (state === 'todo' || id === 'SCENE' || head?.v == null) return '';
  const text = compact(head);
  return text ? `<span class="stage-result" data-tone="${esc(head.tone)}"><b>${esc(text)}</b></span>` : '';
}

function stageCell(row, { sup, sub, tabs }) {
  const { id, name } = row, model = stageButton(id);
  const { state, head } = model, current = id === sup.id;
  const detail = state !== 'todo' && headline(head) ? headline(head) + ' ' + head.l : '';
  const hint = [detail, row.fr || row.purpose, head?.hint].filter(Boolean).map(esc).join('<br>');
  const children = current && tabs.length ? `<div class="substeps" role="tablist" aria-label="${esc(name)} subsections">${subCells(tabs, sub)}</div>` : '';
  return `<div class="stage-group" data-stage="${id}" data-current="${current}"><div class="stage-cell">
    <button class="cv" data-sup="${id}" data-plan-id="${id}" data-state="${state}" aria-current="${current}"
      data-hint="<b>${esc(name)}</b> · ${WHY[state]}<br>${hint}">
      <span class="stage-name">${esc(name)}</span>${result(model)}
    </button></div>${children}</div>`;
}

function handleStageClick(e) {
  const button = e.target.closest('button');
  if (!button || button.disabled) return;
  if (button.dataset.sup) go(button.dataset.sup);
}

// The current stage owns the adjacent tab group.
const subCells = (tabs, sub) => tabs.map(t => `<button class="cv sub${t.status === 'planned' ? ' planned' : ''}" role="tab" data-sub="${t.id}" data-plan-id="${t.id}" aria-selected="${t.id === sub.id}" data-hint="${esc(about(t))}">${esc(t.name)}</button>`).join('');

export function mountTopbar() {
  const object = document.getElementById('object-name');
  const strip = document.getElementById('stages');
  let previous;
  const draw = () => {
    const selection = active();
    object.textContent = state.caseName ? caseLabel(state.caseName) : 'UPLOAD';
    const html = superstages().filter(r => r.id !== 'SUBMIT').map(r => stageCell(r, selection)).join('');
    if (html === previous) return;
    previous = html;
    const focus = strip.contains(document.activeElement) ? document.activeElement.dataset : null;
    strip.innerHTML = html;
    if (focus) {
      const key = ['sup', 'sub'].find(k => focus[k]);
      if (key) [...strip.querySelectorAll('button')].find(b => b.dataset[key] === focus[key])?.focus({ preventScroll:true });
    }
  };
  strip.addEventListener('click', handleStageClick);
  onNav(draw);
  for (const topic of ['data', 'scan', 'stage', 'view', 'run', 'cmap', 'select']) on(topic, draw);
  draw();

  const bp = document.getElementById('blueprint');
  const dialog = document.getElementById('blueprint-window');
  const frame = dialog.querySelector('iframe');
  dialog.querySelector('.secondary-close').innerHTML = ic('x');
  bp.addEventListener('click', event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    frame.src = bp.href;
    dialog.showModal();
  });
  frame.addEventListener('load', () => {
    frame.contentDocument?.addEventListener('keydown', event => {
      if (event.key === 'Escape' && !event.defaultPrevented) {
        event.preventDefault();
        dialog.close();
      }
    });
  });
  dialog.addEventListener('close', () => frame.removeAttribute('src'));
  dialog.addEventListener('click', event => {
    if (event.target === dialog) dialog.close();
  });
}
