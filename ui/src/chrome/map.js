import { tip } from './tip.js';
import { esc } from '../format.js';
import { studies } from './mapStudies.js';
import { mountExplorer } from './mapExplorer.js';
import './map.css';

let stopPolling;
let selected = 'system.envelope.carve';

const host = () => document.getElementById('map-host');
let index = 0;

function comparison(s) {
  const rows = s.rows.map(([label,value,extra]) => `
    <tr><th scope="row">${label}</th>
    <td><div><meter min="0" max="100" value="${value}" aria-label="${s.metric}"></meter>${value}%</div></td>
    <td>${extra}</td></tr>`).join('');
  return `<figure><small>Simulation · 17 Dec 2026</small><figcaption>${s.sample}</figcaption>
    <table><thead><tr><th>Test</th><th>${s.metric}</th><th>${s.extra}</th></tr></thead>
    <tbody>${rows}</tbody></table>
    ${s.note ? `<small>${s.note}</small>` : ''}
    <a target="_blank" rel="noopener" href="/docs/engineering.md#:~:text=${encodeURIComponent(s.source)}">${s.source} ↗</a></figure>`;
}

function route() {
  return studies.map((s,i) => `<button data-step="${i}" aria-current="${index === i ? 'step' : 'false'}">
    <small>0${i+1} · ${s.step}</small><strong>${s.output}</strong></button>`).join('');
}

async function contract(el, id) {
  try {
    const response = await fetch('/arch/system-map.json', {cache:'no-store'});
    const m = (await response.json()).modules.find(row => row.id === id);
    if (!m) throw new Error('Unknown module');
    el.innerHTML = `<div><small>Module · ${esc(m.status)}</small>
      <button data-module="${esc(id)}">${esc(id)} →</button>
      <a target="_blank" rel="noopener" href="/${esc(m.path)}/README.md">README ↗</a></div>
      <div><small>Declared inputs</small>${esc(m.inputs.join(' · '))}</div>
      <div><small>Declared outputs</small>${esc(m.outputs.join(' · '))}</div>`;
    tip(el.querySelector('button'), 'Inspect this module and its connections in the graph.');
  } catch {
    el.textContent = 'Manifest unavailable for ' + id + '. Reopen this step to retry.';
  }
}

function walkthrough(el) {
  const s = studies[index];
  el.innerHTML = `<article>
    <small>Pass 1 → fixed scanner fallback · selected experiments</small><nav aria-label="Study steps">${route()}</nav>
    <section><div><small>Engineering choice · ${index+1} / ${studies.length}</small>
    <h2>${s.question}</h2><p>${s.choice}</p><p>${s.why}</p></div>
    ${comparison(s)}</section>
    <div class="map-limit"><small>What to test next</small>${s.limit}</div>
    <div class="map-contract">Loading manifest…</div>
    </article>`;
  el.querySelectorAll('[data-step]').forEach((b,i) => tip(b, studies[i].question, 'bottom'));
  contract(el.querySelector('.map-contract'), s.module);
}

function show(view, id) {
  const el = host().querySelector('.map-view');
  for (const b of host().querySelectorAll('[data-view]')) b.setAttribute('aria-pressed', b.dataset.view === view);
  stopPolling?.();
  el.removeAttribute('data-offline');
  if (id) selected = id;
  if (view === 'guide') selected = studies[index].module;
  el.scrollTop = 0;
  if (view === 'explore' || view === 'plan') {
    stopPolling = mountExplorer(el, view, selected);
    return;
  }
  if (view === 'guide') return walkthrough(el);
  const frame = document.createElement('iframe');
  frame.title = 'System map';
  frame.src = '/arch/system-map.html#tab=map&module=' + encodeURIComponent(selected);
  el.replaceChildren(frame);
}

function navigate(event) {
  const button = event.target.closest('button');
  if (!button) return;
  const {step, module, view} = button.dataset;
  if (step != null) {
    index = Number(step);
    show('guide');
    host().querySelector('[aria-current=step]').focus({preventScroll:true});
  } else if (module) {
    show('explore', module);
    host().querySelector('[data-view=explore]').focus();
  } else if (view) show(view);
}

export function openMap(id) {
  host().innerHTML = `<div class="map-mode">
    <button data-view="guide">Walkthrough</button><button data-view="explore">Module explorer</button>
    <button data-view="plan">Roadmap</button><button data-view="graph">Full graph</button></div><div class="map-view"></div>`;
  tip(host().querySelector('[data-view=guide]'), 'Follow the engineering choices and measured tradeoffs.');
  tip(host().querySelector('[data-view=explore]'), 'Trace declared inputs, outputs and imports for one module.');
  tip(host().querySelector('[data-view=plan]'), 'Review milestones, architecture questions and readiness.');
  tip(host().querySelector('[data-view=graph]'), 'Show the complete generated graph and artifact index.');
  host().onclick = navigate;
  document.body.classList.add('mapping');
  document.getElementById('map-tab').setAttribute('aria-pressed','true');
  show(id ? 'explore' : 'guide', id);
}

export function closeMap() {
  stopPolling?.();
  document.body.classList.remove('mapping');
  host().replaceChildren();
  document.getElementById('map-tab').setAttribute('aria-pressed','false');
}

export function mountMap() {
  const tab = document.getElementById('map-tab');
  tip(tab, 'Review engineering choices or explore modules, artifacts and the roadmap.', 'bottom');
  tab.onclick = () => document.body.classList.contains('mapping') ? closeMap() : openMap();
}
