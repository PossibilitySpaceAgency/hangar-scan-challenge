// Run report modal (project lead 12/18 09:42 PT: "A run should get a modal maybe, and the option to print
// to pdf"). Opens on the selected scan run from the top bar or any [data-report] element. The
// renderer (ui/src/report/render.js) is pure so the hosted page can show the same report; this file
// only gathers the run's data from the lab and owns the dialog and printing.
import '../../report/report.css';
import { renderReport, VIEWS } from '../../report/render.js';
import { printReport } from '../../report/print.js';
import { scan, runLabel } from '../../scan.js';
import { D } from '../../data.js';
import { getFresh } from '../../api.js';
import { contacts } from '../../contacts.js';
import { go } from '../nav.js';
import { activeBom } from '../bom.js';

let dlg, view = 'op';
const X = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.6"/></svg>';
const read = url => getFresh(url).catch(() => null);
// Managed lab runs keep their output in runs/r/<id>/scan; local ones under runs/scan/<name>.
const dirOf = id => /^[0-9a-f]{20}$/.test(id ?? '') ? `runs/r/${id}/scan` : `runs/scan/${id}`;

function shell() {
  if (dlg) return dlg;
  dlg = document.createElement('dialog');
  dlg.className = 'rr';
  dlg.setAttribute('aria-label', 'Scan run report');
  dlg.innerHTML = `<div class="rr-bar"><nav class="rr-tabs" role="tablist">${VIEWS.map(([k, l]) => `<button role="tab" data-view="${k}">${l}</button>`).join('')}</nav><span class="grow"></span>`
    + `<button class="rr-btn primary" data-act="print" data-hint="Print all three views or choose Save as PDF. Each view starts on a new page.">Print / PDF</button><button class="ib rr-x" data-act="close" aria-label="Close" data-hint="Close (Esc)">${X}</button></div><div class="rr-body"></div>`;
  document.body.append(dlg);
  dlg.addEventListener('click', e => {
    if (e.target === dlg) return dlg.close();
    const b = e.target.closest('button'); if (!b) return;
    if (b.dataset.act === 'cloud') { dlg.close(); go('SCAN', 'SCAN.CLD'); }
    else if (b.dataset.view) show(b.dataset.view);
    else if (b.dataset.act === 'close') dlg.close();
    else if (b.dataset.act === 'print') printReport();
  });
  return dlg;
}

function show(v) {
  view = v;
  for (const b of dlg.querySelectorAll('.rr-tabs [data-view]')) b.setAttribute('aria-selected', String(b.dataset.view === v));
  for (const el of dlg.querySelectorAll('.rr-view')) el.classList.toggle('on', el.dataset.view === v);
}

const norm = c => ({ t: c.t ?? c.t_s ?? null, p: c.p ?? c.at ?? null, vehicle: c.vehicle ?? '', with: c.with ?? c.hit ?? 'unknown' });
// The selected run reuses what the shell already loaded; another run is fetched.
async function gather(id) {
  const mine = id === scan.id;
  const [op, rep, truth, missed] = await Promise.all([
    read(`/api/scans/${id}/run-report.json`),
    mine && scan.report ? scan.report : read(`/api/scans/${id}/report.json`),
    mine && D.judge ? D.judge : read(`/api/score/${id}/offline-truth.json`),
    read(`/api/score/${id}/coverage-map.json`),
  ]);
  const r = rep || {};
  return {
    op, missed, bom: activeBom(), judge: truth ? truth.score : null,
    run: { id, label: runLabel(id), dir: dirOf(id), summary: r.summary, rounds: r.rounds, registration: r.registration, fuse: r.fuse },
    contacts: mine ? contacts() : ((op && op.contacts) || []).map(norm),
  };
}

export async function openReport(id = scan.id) {
  shell();
  const body = dlg.querySelector('.rr-body');
  dlg.classList.toggle('rr-empty', !id);
  if (!id) {
    body.innerHTML = '<h2>Scan run report</h2><p>No scan selected. Choose an object and run Scan to see its results.</p><button class="rr-btn primary" data-act="cloud">Open Scan › Cloud</button>';
    if (!dlg.open) dlg.showModal();
    return;
  }
  if (!dlg.open) dlg.showModal();
  body.innerHTML = '<p>Loading…</p>';
  body.innerHTML = renderReport(await gather(id));
  show(view);
  body.scrollTop = 0;
}

export function mountReport() {
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-report]');
    if (b) { e.preventDefault(); openReport(b.dataset.report || scan.id); }
  });
}
