// Stage 00 owns submission. All other navigation reads saved artifacts.
import { STATIC, hashJob } from '../static.js';
import { D, loadCase, loadLayout } from '../data.js';
import { caseOptions, caseLabel, caseCaveat, setUploadName } from '../panels/sim/suite.js';
import { getFresh, getJSON, index, loadEnvelope, loadMeasurements } from '../api.js';
import { openRecorded, updatePlayback, playbackFor, scan } from '../scan.js';
import { state, on, set } from '../state.js';
import { go } from './nav.js';
import { esc } from './plan.js';
import { replayLabel } from './replayLabel.js';
import './input.css';

// These are existing display thumbnails. The lab bundle never imports the STLs.
const previews = import.meta.glob('../../../.local/objects/*/preview.png', { eager:true, import:'default' });
// Hosted build: a committed gallery run without recorded lab data opens from its example files
// (hosted.js): Mission, Score and coverage, no camera stages.
let hostedExamples = {};
const replayOnly = id => STATIC && !playbackFor(id) && Object.hasOwn(hostedExamples, id);
function card([id, name]) {
  if (replayOnly(id)) return `<button data-example="${esc(id)}" data-hosted="example-${esc(id)}">${previewImg(id)}<b>${esc(name)}</b><small>Mission and score</small></button>`;
  const saved = playbackFor(id);
  const image = previewImg(id);
  return `<button data-example="${esc(id)}" ${saved ? '' : 'disabled'}>${image}<b>${esc(name)}</b><small>${saved ? replayLabel(saved.scan) || 'Open replay' : 'No saved replay'}</small></button>`;
}
function previewImg(id) {
  const src = previews[`../../../.local/objects/${id}/preview.png`];
  return src ? `<img src="${esc(src)}" alt="">` : '';
}
const suffix = id => caseCaveat(id) ? ' · ' + caseCaveat(id) : '';
async function scores(el) {
  const suite = await suiteRows(el);
  for (const button of el.querySelectorAll('button:enabled')) {
    const row = playbackFor(button.dataset.example);
    // Hosted build: the gallery example's summary first (the README and write-up figures), then the suite.
    const score = (STATIC ? await exampleScore(button.dataset.example) : null) ?? suite.find(s => s.run === row?.scan);
    if (score?.coverage_3mm == null) continue;
    const metrics = `${pct1(score.coverage_3mm)}% at 3 mm · ${pct1(score.coverage_100mm)}% at 100 mm${suffix(button.dataset.example)}`;
    button.querySelector('small').textContent = [row ? replayLabel(row.scan) : '', metrics].filter(Boolean).join(' · ');
  }
}
async function suiteRows(el) {
  if (D.judge?.suite) return D.judge.suite;
  const first = el.querySelector('button:enabled:not([data-hosted])');
  const id = first && playbackFor(first.dataset.example)?.scan;
  const truth = id ? await getJSON('/api/score/' + id + '/offline-truth.json').catch(() => null) : null;
  return truth?.suite ?? [];
}
const pct1 = v => v == null ? '–' : (v * 100).toFixed(1);
const exampleScore = id => fetch(`examples/${encodeURIComponent(id)}-run.json`).then(r => r.ok ? r.json() : null).catch(() => null);

export function mountInput() {
  const dialog = document.querySelector('#input');
  const $ = id => dialog.querySelector('#' + id);
  let timer, epoch = 0, pending = '', busy = false;
  const message = text => { $('input-message').textContent = text; };
  const read = path => getFresh(path).catch(() => null);
  async function open(row) {
    if (busy) return;
    busy = true;
    message('Opening saved run…');
    try {
      if (row.layout && (row.layout !== state.layout || state.sweep)) await loadLayout(row.layout);
      if (row.env) D.index = await index() ?? D.index;
      await loadCase(row.case, row.placement, row.env ?? null);
      if (row.env && D.pose?.run_id !== row.env) throw new Error('The paired camera record is unavailable.');
      await openRecorded(row);
      await hostedEnvelope(row);
      pending = '';
      dialog.close();
      go('SCENE');
    } catch (err) { message(err.message); }
    finally { busy = false; }
  }
  async function refresh() {
    clearTimeout(timer);
    const token = ++epoch;
    const data = await read('/api/jobs');
    if (token !== epoch || !dialog.open) return;
    const jobs = renderHistory(data);
    await follow(jobs);
    if (dialog.open && token === epoch) timer = setTimeout(refresh, pending ? 2500 : 10000);
  }
  // The hosted service lists uploads only (hsc.job/1, no kind) and is always open for them.
  const hostedJobs = data => (STATIC && data ? { enabled: true, jobs: (data.jobs ?? []).map(j => ({ ...j, kind: 'scan', case: 'upload', hosted: true })) } : data);
  function renderHistory(data) {
    data = hostedJobs(data);
    const jobs = (data?.jobs ?? []).filter(j => j.kind === 'scan');
    $('upload-stl').disabled = !data?.enabled || busy;
    $('start-scan').disabled = $('upload-stl').disabled || !$('upload-stl').files.length;
    $('upload-note').textContent = data?.enabled ? 'STL · metres · Z up · one autonomous scan' : 'Uploads unavailable on this server';
    const html = jobs.map(j => {
      const name = j.case === 'upload' ? uploadName(j.id) ?? 'Uploaded STL' : caseLabel(j.case);
      const label = [name, j.id].map(esc).join(' · ');
      return `<button data-job="${esc(j.id)}" ${j.state === 'done' ? '' : 'disabled'}><span>${label}</span><b>${esc(j.state)}</b></button>`;
    }).join('') || (data ? 'No scans yet.' : 'History unavailable.');
    if ($('history').innerHTML !== html) $('history').innerHTML = html;
    $('history').onclick = e => {
      const id = e.target.closest('[data-job]')?.dataset.job;
      const job = jobs.find(j => j.id === id);
      if (job?.hosted) hostedResult(job); else if (job?.state === 'done') open(job);
    };
    return jobs;
  }
  // Hosted upload: progress while it runs; when done it opens in the app stages (hosted.js).
  function hostedResult(job) {
    if (job.state !== 'done') return message(`Scan ${job.id} · ${job.error || job.progress || job.state}`);
    history.replaceState(null, '', '#' + encodeURIComponent(job.id));
    open(hostedRow(job.id, 'upload'));
  }
  async function follow(jobs) {
    const job = jobs.find(j => j.id === pending);
    if (job?.hosted) { hostedResult(job); if (['done', 'failed'].includes(job.state)) pending = ''; return; }
    if (job?.state === 'done') { pending = ''; await open(job); }
    else if (job) {
      message(`Scan ${job.id} · ${job.reason || job.state}`);
      if (['failed', 'cancelled'].includes(job.state)) pending = '';
    }
  }
  $('upload-stl').onchange = () => { $('start-scan').disabled = !$('upload-stl').files.length || busy; };
  $('start-scan').onclick = async () => {
    const file = $('upload-stl').files[0];
    if (busy || !file) return;
    if (!/\.stl$/i.test(file.name) || !file.size || file.size > 100 * 1024 ** 2) return message('Choose a non-empty STL up to 100 MiB.');
    busy = true;
    $('upload-stl').disabled = $('start-scan').disabled = true;
    message('Uploading…');
    try {
      const response = await fetch('/api/jobs?layout=multiview8c03', { method: 'POST', headers: { 'Content-Type': STATIC ? 'application/octet-stream' : 'model/stl' }, body: file });
      const job = await response.json();
      if (!response.ok || !job.id) throw new Error(job.error || 'Upload failed.');
      pending = job.id;
      rememberUpload(job.id, file.name);
      $('upload-stl').value = '';
      message('Scan queued. You can return through Recent scans.');
    } catch (err) { message(err.message); }
    finally { busy = false; refresh(); }
  };
  const show = async () => {
    dialog.showModal();
    message('');
    refresh();
    await updatePlayback().catch(() => null);
    if (STATIC) hostedExamples = await fetch('examples/index.json').then(r => r.json()).catch(() => ({}));
    $('examples').innerHTML = [...caseOptions(D.index.cases)].filter(([id]) => id !== 'empty').map(card).join('');
    await scores($('examples'));
  };
  on('scan', () => { if (dialog.open && D.judge) scores($('examples')); });
  $('examples').onclick = e => {
    const hosted = e.target.closest('[data-hosted]');
    if (hosted) { open(hostedRow(hosted.dataset.hosted, hosted.dataset.example)); return; }
    const id = e.target.closest('[data-example]')?.dataset.example;
    const row = playbackFor(id);
    if (row) open({ ...row, case: id, id: row.scan });
  };
  dialog.onclose = () => { ++epoch; clearTimeout(timer); pending = ''; };
  document.querySelector('#input-tab').onclick = show;
  // Open once per browser tab: a hot reload or autosync refresh keeps the chosen object on screen.
  let seen = null;
  try { seen = sessionStorage.getItem('hsc-input-seen'); sessionStorage.setItem('hsc-input-seen', '1'); } catch { /* private mode */ }
  const job = hashJob();
  if (job) show().then(() => open(hostedRow(job, 'upload')));
  else if (!seen) show();
}
const hostedRow = (id, c) => {
  if (c === 'upload') setUploadName(uploadName(id));
  // A gallery example pairs with its object's recorded camera run (envelope, masks) when the snapshot has one.
  const env = c === 'upload' ? null : D.index?.case_runs?.find(r => r.case === c && r.placement === 'a' && r.layout === 'multiview8c03' && r.envelope)?.run_id ?? null;
  return { id, case: c, placement: 'a', layout: 'multiview8c03', env, hosted: true, hostedEnv: c === 'upload' };
};
// An upload's own envelope, masks and scan targets (hosted.js serves them from the job's files),
// loaded as the case's Envelope run so every Envelope view works. Older jobs kept none.
async function hostedEnvelope({ id, hostedEnv }) {
  if (!hostedEnv) return;
  const [env, meas, targets] = await Promise.all([loadEnvelope('upload', 'a', id), loadMeasurements('upload', 'a', id), getJSON(`/api/scan_targets/upload/a?run_id=${encodeURIComponent(id)}`)].map(p => p.catch(() => null)));
  if (!env?.arrays.cls) return;
  Object.assign(D, { env, meas, targets: targets ?? scan.targets, pose: { run_id: id }, score: null });
  set({}, 'data', 'view');
}
// The job record has no file name: this browser remembers the names of the STLs it uploaded.
const uploadName = id => { try { return localStorage.getItem('hsc.upload.' + id); } catch { return null; } };
function rememberUpload(id, file) {
  try { localStorage.setItem('hsc.upload.' + id, file.replace(/\.stl$/i, '')); } catch { /* private mode */ }
}
