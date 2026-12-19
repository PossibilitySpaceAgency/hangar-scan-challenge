// Hosted run report at <link>/replay/report.html#<job>: the same renderer as the lab modal, fed
// from the job's downloadable files (run-report.json from tools/run_report.py, the service
// report.json with the Judge score kept apart, coverage-map.json). Built with the replay bundle.
import '../theme.css';
import { followTheme } from '../themeMode.js';
import './report.css';
import { renderReport, VIEWS } from './render.js';
import { printReport } from './print.js';

followTheme();
const job = decodeURIComponent(location.hash.slice(1));
const file = name => fetch(`../api/jobs/${encodeURIComponent(job)}/files/${name}`).then(r => (r.ok ? r.json() : null)).catch(() => null);
const dlg = document.querySelector('dialog.rr'), body = dlg.querySelector('.rr-body');
const norm = c => ({ t: c.t ?? c.t_s ?? null, p: c.p ?? c.at ?? null, vehicle: c.vehicle ?? '', with: c.with ?? c.hit ?? 'unknown' });

function show(v) {
  for (const b of dlg.querySelectorAll('.rr-tabs [data-view]')) b.setAttribute('aria-selected', String(b.dataset.view === v));
  for (const el of dlg.querySelectorAll('.rr-view')) el.classList.toggle('on', el.dataset.view === v);
}

async function main() {
  dlg.querySelector('.rr-tabs').innerHTML = VIEWS.map(([k, l]) => `<button role="tab" data-view="${k}">${l}</button>`).join('');
  dlg.addEventListener('click', e => {
    const b = e.target.closest('button'); if (!b) return;
    if (b.dataset.view) show(b.dataset.view);
    else if (b.dataset.act === 'print') printReport();
  });
  if (!job) { body.innerHTML = '<p>No job in the link (expected report.html#&lt;job id&gt;).</p>'; return; }
  const [op, rep, missed] = await Promise.all([file('run-report.json'), file('report.json'), file('coverage-map.json')]);
  const run = (rep && rep.pipeline_report && rep.pipeline_report.run) || {};
  body.innerHTML = renderReport({
    op, missed, judge: rep && rep.judge ? rep.judge.score : null,
    run: { id: job, label: `Run ${job.slice(0, 12)}`, summary: run, fuse: null, hosted: true },
    contacts: ((op && op.contacts) || run.collisions || []).map(norm),
  });
  show('op');
}
main();
addEventListener('hashchange', () => location.reload());
