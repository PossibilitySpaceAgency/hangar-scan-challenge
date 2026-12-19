import { esc } from '../format.js';
import { tip } from './tip.js';
import { studies } from './mapStudies.js';

const links = ids => ids.map(id =>
  `<button data-module="${esc(id)}">${esc(id)}</button>`).join(' ');

function flow(data, m, incoming) {
  const names = incoming ? m.inputs : m.outputs;
  const title = incoming ? 'Inputs' : 'Outputs';
  const rows = names.map(name => {
    const artifact = data.artifacts.find(a => a.id === name);
    const peers = incoming ? artifact?.producers : artifact?.consumers;
    const truth = artifact?.kind === 'truth';
    const missing = incoming ? 'External or undeclared source' : 'No declared consumer';
    return `<tr><th scope="row">${esc(name)}${truth ? '<small class="restricted">Sim / Judge only</small>' : ''}</th>
      <td>${links(peers || []) || missing}</td></tr>`;
  }).join('');
  return `<h3>${title}</h3>${rows ? `<table><thead><tr><th>Artifact</th>
    <th>${incoming ? 'Produced by' : 'Consumed by'}</th></tr></thead><tbody>${rows}</tbody></table>` : 'None declared'}`;
}

function inspector(data, m) {
  const callers = data.modules.filter(x => x.depends_on.includes(m.id)).map(x => x.id);
  const study = studies.findIndex(s => s.module === m.id);
  const path = m.status === 'unmapped' ? esc(m.path) :
    `<a target="_blank" rel="noopener" href="/${esc(m.path)}/README.md">${esc(m.path)}/README.md ↗</a>`;
  return `<small>Implementation</small><code>${path}</code>
    <h3>${esc(m.status)} · ${esc(m.track)}</h3>
    ${esc(data.statuses[m.status])} ${esc(data.tracks[m.track])}
    <h3>Imports</h3>${links(m.depends_on) || 'None declared'}
    <h3>Imported by</h3>${links(callers) || 'None declared'}
    ${study >= 0 ? `<h3>Design evidence</h3><button data-step="${study}">${studies[study].question} →</button>` : ''}`;
}

function results(data, query, selected) {
  const matches = data.modules.filter(m =>
    [m.id,m.path,m.stage,m.status,m.track,m.owner,m.purpose,...m.inputs,...m.outputs]
      .some(value => String(value).toLowerCase().includes(query)));
  return data.lanes.map(lane => {
    const group = matches.filter(m => m.part === lane.id);
    if (!group.length) return '';
    return `<small>${esc(lane.label)} · ${group.length}</small>` + group.map(m =>
      `<button data-module="${esc(m.id)}" aria-current="${selected === m.id}">${esc(m.id)}</button>`).join('');
  }).join('') || '<p>No matching modules</p>';
}

function wireLinks(root) {
  root.querySelectorAll('[data-module]').forEach(b => tip(b, 'Inspect ' + b.dataset.module));
  root.querySelectorAll('[data-step]').forEach(b => tip(b, 'Open the measured comparison.'));
}

function explore(data, id) {
  const m = data.modules.find(x => x.id === id);
  if (!m) return '<p>Module absent from the current map.</p>';
  const lane = data.lanes.find(l => l.id === m.part);
  const access = {system:' · No truth inputs allowed', sim:' · Simulation truth', judge:' · Offline truth'};
  return `<div class="map-focus"><small>${esc(lane?.label)} / ${esc(m.stage)}${access[m.part] || ''}</small>
    <h2>${esc(m.id)}</h2><p>${esc(m.purpose || 'No manifest description.')}</p>
    ${flow(data,m,true)}${flow(data,m,false)}
    <small>Declared connections across all architectures. A run may use only a subset.</small></div>
    <div class="map-inspector">${inspector(data,m)}</div>`;
}

function roadmap(r) {
  const fmt = iso => iso ? new Date(iso).toLocaleString('en-US',{
    timeZone:'America/Los_Angeles',weekday:'short',month:'short',day:'numeric',hour:'numeric',minute:'2-digit'
  }) : 'Unscheduled';
  return `<article><small>Design plan · Pacific time · dates do not imply completion</small>
    <h2>Milestones</h2><table><tbody>${r.milestones.map(m =>
      `<tr><th>${esc(m.id)}</th><td>${fmt(m.due)}</td><td>${esc(m.label)}</td></tr>`).join('')}</tbody></table>
    <details><summary>Architecture questions · ${r.threads.length}</summary>${r.threads.map(t =>
      `<h3>${esc(t.thread)} · ${esc(t.architecture)}</h3>${esc(t.question)}`).join('')}</details>
    <details><summary>Submission readiness · ${r.readiness.length} checks</summary>${r.readiness.map(x =>
      `<h3>${esc(x.item)} · ${esc(x.owner)}</h3>${esc(x.status)}<p>${esc(x.gap)}</p>`).join('')}</details></article>`;
}

export function mountExplorer(root, view, id) {
  const filter = root.querySelector('.map-index input')?.value || '';
  root.innerHTML = view === 'plan' ? 'Loading plan…' : `<div class="map-browser">
    <div class="map-index"><input type="search" aria-label="Find modules" placeholder="Find module, artifact, status…">
    <div class="map-results"></div></div><div class="map-detail">Loading modules…</div></div>`;
  const search = root.querySelector('input');
  const list = root.querySelector('.map-results');
  if (search) search.value = filter;
  let last = '';
  function refresh(data) {
    if (!search) {
      const expanded = [...root.querySelectorAll('details')].map(d => d.open);
      root.innerHTML = roadmap(data.roadmap);
      root.querySelectorAll('details').forEach((d,i) => d.open = !!expanded[i]);
      return;
    }
    search.oninput = () => {
      list.innerHTML = results(data,search.value.trim().toLowerCase(),id);
      wireLinks(list);
    };
    tip(search,'Search names, paths, stages, artifacts, owners, tracks or status.');
    search.oninput();
    const detail = root.querySelector('.map-detail');
    detail.innerHTML = explore(data,id);
    wireLinks(detail);
    if (!last) list.querySelector('[aria-current=true]')?.scrollIntoView({block:'nearest'});
  }
  let stopped = false, timer;
  async function poll() {
    try {
      const response = await fetch('/arch/system-map.json',{cache:'no-store'});
      if (!response.ok) throw new Error();
      const text = await response.text();
      if (stopped) return;
      if (last !== text) refresh(JSON.parse(text));
      last = text;
      root.removeAttribute('data-offline');
    } catch {
      if (!stopped) root.dataset.offline = 'Map unavailable · retrying…';
    }
    if (!stopped) timer = setTimeout(poll,4000);
  }
  poll();
  return () => { stopped = true; clearTimeout(timer); };
}
