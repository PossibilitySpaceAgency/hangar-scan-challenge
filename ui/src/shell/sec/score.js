// Score stage, native sections: the Judge on the selected scan run (offline truth, D25) and the
// envelope Judge on the selected case. Each figure names its score weight in the panel chips.
import { D } from '../../data.js';
import { scan, selectedObject, caseNotice, runLabel, cloudAvailable, archivedCloud } from '../../scan.js';
import { motion } from '../../motion.js';
import { contacts, clock, where } from '../../contacts.js';
import { getJSON } from '../../api.js';
import { state, set, chooseLayer } from '../../state.js';
import { hero, kv, stack, empty, note, truth, tone, esc, f0, f1, f2 } from './kit.js';
import { drill } from './drill.js';
import { scanTiming } from './kit.js';
import { truthHero } from './run.js';
import { go } from '../nav.js';
import { replayLabel } from '../replayLabel.js';
import { activeBom } from '../bom.js';
import { hardwareNotice } from './submit.js';
import { pairNote } from './scan.js';
import { caseCaveat } from '../../panels/sim/suite.js';
import { cmap } from '../../coverageMap.js';
import { wire, bars } from './kit.js';
import { view } from '../../viewport/scene.js';

export async function loadJudge() {
  const id = scan.id;
  D.judge = null;
  const judge = id ? await getJSON('/api/score/' + id + '/offline-truth.json') : null;
  if (scan.id === id) D.judge = judge;
  return D.judge;
}
const noJudge = () => empty(scan.id ? 'No Judge report for ' + scan.id + '.' : 'No scan run to score. Pick an example or upload an object from the object menu at top left.');
// Which object this scan run scanned. Scan runs are not tied to the case picked in the dock, so say
// so plainly and flag a mismatch (UX-001). summary.object needs the lab to project it (COLLAB U6).
// Only a folder-qualified path (small-part/model.stl) names the object; older runs wrote a bare
// file name, which proves nothing either way (UX-001 re-verify), so those count as unknown.
// Score names the run it scores and refuses a run of another object (or of an unknown one): it shows
// case, run and stage that agree, or nothing (cascade audit 12/18 gap 3).
function mismatch() {
  const msg = caseNotice();
  if (msg) return empty(msg);
  if (scan.report && !selectedObject()) return empty(`Scan run ${scan.id} does not name its object (older run), so it is not scored. Choose another run from Input.`);
  return null;
}
const caveat = () => caseCaveat(selectedObject()) ? ` · <b>${esc(caseCaveat(selectedObject()))}</b>` : '';
const identity = () => (replayLabel(scan.id) ? note(replayLabel(scan.id) + ' shown below.') : '')
  + note(`Run <span data-hint="${esc(scan.id)}">${esc(runLabel(scan.id))}</span>${caveat()}`) + pairNote();
// The run's one-page report (operator, engineering, evaluator views; print to PDF): shell/report.
// The challenge deliverable, first in the Score sidebar (project lead 12/18 15:25 PT: "needs prominence").
const PRIMARY = 'display:block;text-align:center;padding:9px 12px;margin:0 0 10px;border-radius:8px;font-weight:600;text-decoration:none;'
  + 'background:var(--gold);color:var(--on-gold);border:1px solid var(--gold)';
function plyButton() {
  if (!scan.id) return '';
  if (!cloudAvailable()) return `<span style="${PRIMARY};opacity:.45;cursor:not-allowed" aria-disabled="true">Download point cloud (PLY)</span>` + note(esc(archivedCloud));
  const base = scan.id.includes('/') || scan.ids.includes(scan.id) ? '/api/scans/' + scan.id + '/' : '/api/jobs/' + scan.id + '/files/';
  return `<a href="${base}scan.ply" download="scan.ply" style="${PRIMARY}" data-hint="Stitched point cloud, world frame, metres">Download point cloud (PLY)</a>`;
}
const reportLink = () => '<button class="lnk" data-report="" data-hint="Verdict, coverage by region, unverified zones and contacts. Print to PDF">Run report</button>';
const pct = v => f1(100 * v);
const ci = c => c ? ` · 95 % CI ${pct(c[0])}–${pct(c[1])} %` : '';

export function coverage() {
  const bad = mismatch(); if (bad) return bad;
  const s = D.judge?.score;
  if (!s) return noJudge();
  const p = s.points ?? {};
  return plyButton() + identity() + '<div class="row">' + truth() + reportLink() + '</div>'
    + hero([
      { v: pct(s.coverage_3mm), u: '%', l: 'within 3 mm', tone: tone(100 * s.coverage_3mm, 90, 60), hint: 'True surface with a scan point within 3 mm' + ci(s.coverage_3mm_ci95) },
      { v: pct(s.coverage_100mm), u: '%', l: 'within 100 mm', tone: tone(100 * s.coverage_100mm, 99, 90), hint: 'Coarse coverage' + ci(s.coverage_100mm_ci95) },
    ])
    + drill('score.points', 'Point and part counts', kv([
      ['Points used', f0(p.used), '', `${f0(p.total)} total · ${f0(p.nonfinite)} non-finite`],
      ['Within 3 mm of truth', f0(p.within_3mm), 'pts'],
      ...parts(s.components ?? {}),
    ]))
    + drill('score.map', 'Explore missed areas', missed())
    + drill('score.parts', 'Part coverage', worst(s.components))
    + drill('score.suite', 'Other results', suite());
}
// Coverage before/after (project lead 12/18 09:33 PT): the same Judge samples against Spot's points alone
// (coverage-map ground_only, fuse mask bit 1) and against the fused cloud; the toggle recolours the
// heatmap. Only for joint runs whose map was written after 26e73a6.
function beforeAfter(m) {
  const g = m.ground_only;
  if (!g || !cmap.distGround) return '';
  const gain = 100 * (m.coverage_3mm - g.coverage_3mm);
  return kv([['Spot alone, within 3 mm', pct(g.coverage_3mm), '%', `${f1(g.missed_m2)} m² missed beyond 3 mm`],
      ['Spot + drone, within 3 mm', pct(m.coverage_3mm), '%', `${f1(m.missed_m2)} m² missed beyond 3 mm`],
      ['From the drone', (gain >= 0 ? '+' : '') + f1(gain), 'pp', 'Joint minus Spot alone, same samples']]);
}
const parts = c => [
  ['Components with no coverage', `${f0(c.with_no_coverage)} / ${f0((c.count ?? 0) - (c.unsampled ?? 0))}`, '', 'Sampled separate parts with no scan point within 100 mm'],
  ['Components not sampled', f0(c.unsampled), '', 'Parts too small to get a sample: not scored, so not known to be covered'],
];
// Where the scan missed (Codex review 12/18): the heatmap in the viewer and the largest missed
// regions, each a button that flies to it and boxes it. tools/coverage_map.py writes the map.
function missed() {
  const m = cmap.meta;
  if (!m) return '';
  const rs = m.regions ?? [], max = Math.max(...rs.map(r => r.area_m2), 1e-9);
  return `<h4 class="sub">Where it missed · ${f1(m.missed_m2)} m² of ${f0(m.area_m2)} m²</h4>`
    + beforeAfter(m)
    + (rs.length ? bars(rs.slice(0, 8).map((r, i) => ({ l: `${i + 1}. ${r.facing}`, v: r.area_m2, max, txt: f2(r.area_m2), key: 'm' + i, sel: picked === 'm' + i && pickedCase === state.caseName, hint: `Centre ${r.centroid_m.map(f1).join(', ')} m · click to locate` })), { unit: 'm²', head: ['Missed region', 'Area'] }) : note('Nothing missed at 3 mm.'))
    + note(`Judge samples farther than 3 mm from any scan point, binned ${f2(m.bin_m)} m. Green within 3 mm, amber 3 to 100 mm, red missed (${truth()}).`);
}
// Worst-covered parts at 3 mm among the largest components the Judge reports (UX-016).
function worst(c) {
  const rows = [...(c?.largest ?? [])].sort((a, b) => a.coverage_3mm - b.coverage_3mm).slice(0, 5);
  if (rows.length < 2) return '';
  const foot = note(`Among the ${f0(c.reported ?? rows.length)} largest of ${f0(c.count)} parts.`);
  const hint = x => `${pct(x.coverage_100mm)} % within 100 mm · ${f2(x.area_m2)} m² · ${f0(x.samples)} samples`;
  // With Judge centroids (U7) each part is a button: fly to it and box it in the viewer.
  if (rows.every(x => x.bbox_m)) return `<h4 class="sub">Worst parts at 3 mm</h4>`
    + bars(rows.map(x => ({ l: `Part ${x.component}`, v: x.coverage_3mm, max: 1, txt: pct(x.coverage_3mm), key: String(x.component), sel: pickedCase === state.caseName && picked === x.component, hint: hint(x) + ' · click to locate' })), { unit: '%', head: ['Part', 'Within 3 mm'] })
    + foot.replace('parts.', 'parts. Click one to locate it (truth).');
  return `<h4 class="sub">Worst parts at 3 mm</h4>` + kv(rows.map(x => [`Part ${x.component}`, `${pct(x.coverage_3mm)} % · ${f2(x.area_m2)} m²`, '', hint(x), x.coverage_3mm < 0.5 ? 'bad' : x.coverage_3mm < 0.9 ? 'warn' : '']))
    + foot + empty('Scored before the Judge gave part locations. Rejudge from the saved cloud (no rescan, about a minute), then reload:', rejudgeCmd());
}
// Managed lab runs keep their output in runs/r/<id>/scan; local ones under runs/scan/<name>.
const rejudgeCmd = () => `uv run --locked python tools/run_scan.py --rejudge --out ${/^[0-9a-f]{20}$/.test(scan.id ?? '') ? `runs/r/${scan.id}/scan` : `runs/scan/${scan.id}`}`;
let picked = null, pickedCase = null;
coverage.wire = el => wire(el, { rows: k => locate(el, k), heat: v => set({ heatmap: v === 'on' }, 'view'), heatsrc: v => set({ heatmapSource: v === 'ground' ? 'ground' : null }, 'view') });
// Show the object and clear the envelope cells around the part: close up they bury the box.
function clearView() {
  for (const k of ['candidate', 'unresolved', 'ruled_out']) if (state.env[k]) chooseLayer(k, false);
  if (!state.layers.ghost && !(cmap.xyz && state.heatmap !== false)) chooseLayer('ghost', true); // the heatmap already shows the surface
}
// A missed region ('m<i>') or a Judge component (its number).
const target = key => (key.startsWith('m') ? cmap.meta?.regions?.[+key.slice(1)] : (D.judge?.score?.components?.largest ?? []).find(r => String(r.component) === key));
function locate(el, key) {
  const x = target(key);
  if (!x) return;
  const id = key.startsWith('m') ? key : x.component;
  picked = picked === id && pickedCase === state.caseName ? null : id;
  pickedCase = state.caseName;
  if (picked != null) clearView();
  view.markPart(picked == null ? null : x.bbox_m);
  for (const b of el.querySelectorAll('.br[data-key]')) b.setAttribute('aria-pressed', String(b.dataset.key === String(picked)));
}
function suite() {
  const rows = D.judge?.suite ?? [];
  if (rows.length < 2) return '';
  return kv(rows.map(r => [runLabel(r.run.split('/').pop()), `${pct(r.coverage_3mm)} / ${pct(r.coverage_100mm)}`, '%', `RMS ${f2(r.rms_mm)} mm`]));
}

export function quality() {
  const bad = mismatch(); if (bad) return bad;
  const s = D.judge?.score;
  if (!s) return noJudge();
  const p = s.points ?? {};
  return hero([
    { v: f2(s.rms_mm), u: 'mm', l: 'RMS error', tone: s.rms_mm <= 3 ? 'good' : 'warn', hint: 'Distance from used scan points to the true surface' },
    { v: f1(s.coverage_per_rms_pct_per_mm), u: '%/mm', l: 'coverage per mm RMS' },
  ]) + drill('score.noise', 'Outliers', kv([
    ['Beyond 100 mm', f2(100 * (p.beyond_100mm_share ?? 0)), '%', 'Stray points far from the object'],
    ['Outside hangar interior', f0(p.outside_hangar_interior), 'pts'],
  ]));
}

export function time() {
  const r = scan.report;
  if (!r) return noJudge();
  const bad = mismatch(); if (bad) return bad;
  const t = r.summary.scan_time_s ?? {};
  return hero([{ v: f1((t.total ?? 0) / 60), u: 'min', l: 'to full scan', hint: esc(t.note ?? '') }, { v: t.upper_bound == null ? '–' : f1(t.upper_bound / 60), u: 'min', l: 'upper bound', hint: t.upper_bound == null ? 'Not reported by this run' : '' }])
    + drill('score.time', 'Timing details', scanTiming(r) + note('Instrument time excludes computation.'));
}

export function collisions() {
  const r = scan.report;
  if (!r) return noJudge();
  const bad = mismatch(); if (bad) return bad;
  const all = contacts(), obj = all.filter(c => c.with === 'object').length;
  return hero([{ v: f0(all.length), u: '', l: 'collisions', tone: all.length ? 'bad' : 'good' }, { v: f0(obj), u: '', l: 'with the object', tone: obj ? 'bad' : 'good', hint: 'Any object contact is penalised (R11)' }])
    + (all.length ? kv(all.slice(0, 12).map(c => [`${clock(c.t)} ${esc(c.vehicle)}`, `→ ${esc(c.with)}`, '', where(c.p), c.with === 'object' ? 'bad' : 'warn']))
      : note(motion.data?._detector ? '' : 'No mobile-platform contact log available.'));
}

export function cost() {
  const b = activeBom();
  if (!b) return empty('No BOM generated.', 'uv run --locked python tools/bom.py --all');
  const t = b.total_usd, c = b.confidence_usd ?? {};
  const TONE = { published: 'var(--price-published)', dated: 'var(--price-dated)', market: 'var(--price-market)', unverified: 'var(--price-unverified)', placeholder: 'var(--price-placeholder)' };
  const warning = hardwareNotice();
  return (warning ? note(esc(warning)) : '') + hero([{ v: '$' + f1(t.point / 1000), u: 'k', l: esc(b.title ?? b.assembly) }])
    + drill('score.cost', 'Price range and sources', kv([['Range', `$${f0(t.low / 1000)}k–$${f0(t.high / 1000)}k`, ''], ['Sensors counted', `${f0(b.sensor_count?.yes)} / 20`, '']])
    + stack(Object.entries(c).filter(([k, v]) => TONE[k] && v > 0).map(([k, v]) => ({ v, l: k, c: TONE[k] })), { unit: 'USD' }));
}

// The case's Envelope run, named, and flagged when the scored scan planned from another (UX-029).
// Sidebar audit 14: the two headline numbers; the full breakdown lives in Envelope › Result.
export const envelope = () => D.score ? `<p class="fn">${esc(state.caseName)} / ${esc(state.placement)}${D.pose?.run_id ? ' · run ' + esc(D.pose.run_id) : ''}</p>` + pairNote() + truthHero(D.score)
  + '<button class="lnk" data-go="ENV.RUN">Breakdown in Envelope › Result</button>' : '';
envelope.wire = el => el.addEventListener('click', e => { if (e.target.closest('[data-go]')) go('ENV', 'ENV.RUN'); });

// Cost against performance across setups for one object. Costs are real (BOMs); coverage needs a
// scored run per assembly, which no producer writes yet, so unscored setups sit on the bottom lane.
export function curve() {
  const all = D.boms ?? [];
  if (!all.length) return empty('No BOMs generated.');
  const max = Math.max(...all.map(a => a.total_usd.high)) * 1.05, W = 300, H = 130, x = v => 30 + (W - 40) * v / max;
  const dots = all.map(a => `<g data-hint="${esc(a.title ?? a.assembly)} · $${f0(a.total_usd.point / 1000)}k · not scored yet"><line x1="${x(a.total_usd.low)}" x2="${x(a.total_usd.high)}" y1="${H - 22}" y2="${H - 22}" class="rng"/><circle cx="${x(a.total_usd.point)}" cy="${H - 22}" r="4"/></g>`).join('');
  const ticks = [0, 0.25, 0.5, 0.75, 1].map(t => `<text x="${x(t * max)}" y="${H - 4}" text-anchor="middle">$${f0(t * max / 1000)}k</text>`).join('');
  return `<svg class="curve" viewBox="0 0 ${W} ${H}" role="img" aria-label="Cost against coverage"><text x="4" y="12">coverage at 3 mm (up)</text><line x1="30" x2="${W - 10}" y1="${H - 14}" y2="${H - 14}" class="ax"/><line x1="30" x2="30" y1="18" y2="${H - 14}" class="ax"/>${dots}${ticks}</svg>`
    + note('Coverage is unscored until a run scores each setup on this object.');
}
