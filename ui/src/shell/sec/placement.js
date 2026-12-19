// Read-only installation and design study comparison.
import { state, set, emit } from '../../state.js';
import { D, bundle } from '../../data.js';
import { getFresh, index } from '../../api.js';
import { empty, esc, f1 } from './kit.js';

let files = null, timer = null;
async function refresh() {
  files = await getFresh('/api/layout-files');
  const running = files?.some(f => f.study === 'running');
  if (!running && timer) { clearInterval(timer); timer = null; D.index = await index(); }
  emit('data');
  if (running && !timer) timer = setInterval(refresh, 3000);
}
const figs = n => D.index?.design_summary?.[n];
const cell = (v, tone) => `<td class="num"${tone ? ` data-tone="${tone}"` : ''}>${v == null ? '–' : f1(v)}</td>`;

export function layout() {
  return esc(state.layout);
}

export function layoutStudy() {
  if (files === null) { refresh(); return empty('Loading layout files…'); }
  if (!files) return empty('Layout list needs the lab route /api/layout-files (restart the server after pulling).');
  const rows = files.map(f => {
    const s = figs(f.name), on = f.name === state.layout, cmp = state.compare.includes(f.name);
    const act = on ? 'Installed' : f.designed ? 'Study' : 'Unavailable';
    return `<tr class="${on ? 'on' : ''}" data-hint="${esc(f.file)} (${esc(f.source)})"><td><b>${esc(f.name)}</b></td>`
      + cell(s?.views_ge3_pct) + cell(s?.multiview?.probe_ge3_pct)
      + `<td>${act}</td><td>${f.designed ? `<input type="checkbox" data-cmp="${esc(f.name)}" ${cmp ? 'checked' : ''} aria-label="Compare ${esc(f.name)}">` : ''}</td></tr>`;
  }).join('');
  return `<table class="lay"><colgroup><col><col style="width:38px"><col style="width:42px"><col style="width:50px"><col style="width:22px"></colgroup><tr><th data-hint="Every layout file in config/layouts and agents/research/*/layouts; Vol and Probe from each layout's design study">Layout</th><th data-hint="Search volume seen by 3+ cameras, %">Vol</th><th data-hint="Cell-direction probes seen by 3+ cameras, %">Probe</th><th></th><th data-hint="Compare in the summary (at most three)">⇆</th></tr>${rows}</table>`
    ;
}
layoutStudy.wire = el => el.addEventListener('click', async e => {
  const b = e.target.closest('button,input'); if (!b) return;
  if (b.dataset.cmp) {
    const on = b.checked ? [...state.compare.filter(n => n !== b.dataset.cmp), b.dataset.cmp].slice(-3) : state.compare.filter(n => n !== b.dataset.cmp);
    await Promise.all(on.map(n => bundle(n)));
    set({ compare: on }, 'view');
  }
});
