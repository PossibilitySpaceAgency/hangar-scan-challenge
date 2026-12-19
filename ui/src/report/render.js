// Run report (project lead 12/18 09:42 PT: "A run should get a modal maybe, and the option to print to
// pdf"). Pure HTML from plain data, no lab imports, so the hosted page can render the same report.
// Three views kept apart (D25): Operator (System outputs only, tools/run_report.py), Engineering
// replay (timing, registration, reproduce), Evaluator (Judge truth, never shown to the operator).
//
// renderReport({ op, run, judge, missed, contacts, bom, generated }) -> HTML string
//   op       hsc.run_report.operator/2, legacy /1 or null (then a command to write it)
//   run      { id, label, dir, summary, rounds, registration, fuse }   (lab report.json telemetry)
//   judge    Judge score (offline-truth.json .score) or null
//   missed   coverage-map.json (missed regions) or null
//   contacts [{ t, p, vehicle, with }] normalised contacts
//   bom      { title, total_usd: { point } } or null

import { scanPhase } from '../scanPhases.js';

const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const num = (v, d) => v == null || Number.isNaN(+v) ? '–' : (+v).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
const f0 = v => num(v, 0), f1 = v => num(v, 1), f2 = v => num(v, 2);
const pct = v => v == null ? '–' : f1(100 * v);
const at = p => p ? `(${p.map(v => f1(v)).join(', ')}) m` : '';
const clock = s => s == null ? '–' : `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}`;
const FACING = { '1,0,0': '+x', '-1,0,0': '−x', '0,1,0': '+y', '0,-1,0': '−y', '0,0,1': 'top', '0,0,-1': 'underside' };
const facing = n => FACING[(n ?? []).map(Math.round).join(',')] ?? 'oblique';
const VERDICT = { pass: 'Pass', review: 'Review', fail: 'Fail' };
const STATE = { pass: 'Pass', warn: 'Warn', fail: 'Fail', unknown: 'Unknown' };
const TILE = { verified: 'Verified', coarse: 'Coarse', sparse: 'Sparse' };
const CHECK = { found: 'Object found', contacts: 'Contacts', time: 'Mission time', unverified: 'Unverified faces', uncertainty: 'Point uncertainty', gaps: 'Unresolved gaps' };

const table = (head, rows, cls = '') => `<table class="rr-t ${cls}"><thead><tr>${head.map(h => `<th>${esc(h)}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table>`;
const tr = cells => `<tr>${cells.map(c => `<td>${c}</td>`).join('')}</tr>`;
const chip = (state, label) => `<span class="rr-chip" data-s="${esc(state)}">${esc(label)}</span>`;
const figs = items => `<div class="rr-figs">${items.map(([v, u, l, s]) => `<div${s ? ` data-s="${s}"` : ''}><b>${v}</b><span>${esc(u)}</span><em>${esc(l)}</em></div>`).join('')}</div>`;
const sec = (title, body, note) => `<section class="rr-sec"><h3>${esc(title)}</h3>${body}${note ? `<p class="rr-note">${note}</p>` : ''}</section>`;

// Top-down map of the report tiles (fill by status), unverified zones (rings) and contacts (crosses).
function bounds(op, contacts) {
  const xs = [], ys = [];
  for (const r of op.regions) { xs.push(r.bbox_m[0][0], r.bbox_m[1][0]); ys.push(r.bbox_m[0][1], r.bbox_m[1][1]); }
  for (const z of op.zones) { xs.push(z.centroid_m[0]); ys.push(z.centroid_m[1]); }
  for (const c of contacts) if (c.p) { xs.push(c.p[0]); ys.push(c.p[1]); }
  if (!xs.length) return null;
  const pad = Math.max(0.5, op.tile_m || 1);
  return { x0: Math.min(...xs) - pad, x1: Math.max(...xs) + pad, y0: Math.min(...ys) - pad, y1: Math.max(...ys) + pad };
}
// One tile per (x, y) column, the worst status wins so a verified roof doesn't hide a sparse side.
function columns(tiles) {
  const rank = { sparse: 0, coarse: 1, verified: 2 }, col = new Map();
  for (const r of tiles) {
    const k = r.bbox_m[0][0] + ',' + r.bbox_m[0][1], o = col.get(k);
    if (!o || rank[r.status] < rank[o.status]) col.set(k, r);
  }
  return [...col.values()];
}
const LEGEND = `<div class="rr-legend">${['verified', 'coarse', 'sparse'].map(k => `<span><i class="rr-${k}"></i>${TILE[k]}</span>`).join('')}<span><i class="rr-ring"></i>Unverified zone</span><span><i class="rr-x"></i>Contact</span><span><i class="rr-ring rr-big"></i>Recommended action</span></div>`;
const LABELS = 10;
const zoneSizeOf = z => (z.kind === 'face' ? z.area_m2 : z.volume_m3) || 0;
function plan(op, contacts) {
  const b = bounds(op, contacts);
  if (!b) return '';
  const W = 520, H = Math.max(160, Math.min(380, W * (b.y1 - b.y0) / (b.x1 - b.x0))), s = Math.min(W / (b.x1 - b.x0), H / (b.y1 - b.y0));
  const X = x => (x - b.x0) * s, Y = y => H - (y - b.y0) * s;
  const rects = columns(op.regions).map(r => `<rect class="rr-${r.status}" x="${X(r.bbox_m[0][0])}" y="${Y(r.bbox_m[1][1])}" width="${(r.bbox_m[1][0] - r.bbox_m[0][0]) * s}" height="${(r.bbox_m[1][1] - r.bbox_m[0][1]) * s}" data-hint="${esc(r.id)} · ${esc(TILE[r.status])} · ${pct(r.grade3_share)} % 3 mm-grade"></rect>`).join('');
  // Many zones (large objects) would bury the map: label the largest LABELS, the rest are dots.
  const big = new Set(op.zones.slice().sort((p, q) => zoneSizeOf(q) - zoneSizeOf(p)).slice(0, LABELS));
  const rings = op.zones.map(z => big.has(z) ? `<g class="rr-zone"><circle cx="${X(z.centroid_m[0])}" cy="${Y(z.centroid_m[1])}" r="7"/><text x="${X(z.centroid_m[0]) + 9}" y="${Y(z.centroid_m[1]) + 4}">${esc(z.id)}</text></g>` : `<circle class="rr-dot" cx="${X(z.centroid_m[0])}" cy="${Y(z.centroid_m[1])}" r="1.5"/>`).join('');
  const hits = contacts.filter(c => c.p).map(c => `<g class="rr-hit"><path d="M${X(c.p[0]) - 6} ${Y(c.p[1]) - 6}l12 12m0 -12l-12 12"/></g>`).join('');
  const a = op.action && op.action.at_m, act = a ? `<circle class="rr-act" cx="${X(a[0])}" cy="${Y(a[1])}" r="12"/>` : '';
  const bar = Math.pow(10, Math.floor(Math.log10((b.x1 - b.x0) / 4)));
  return `<svg class="rr-map" viewBox="0 0 ${W} ${H}" role="img" aria-label="Top-down map of measured tiles and unverified zones">${rects}${rings}${hits}${act}<g class="rr-scale"><path d="M10 ${H - 10}h${bar * s}"/><text x="10" y="${H - 14}">${bar} m</text></g></svg>` + LEGEND;
}

const hitState = contacts => contacts.length ? 'fail' : 'pass';
function topFigures(op, contacts) {
  const t = op.scan_time_s || {};
  return figs([
    [f1((t.total || 0) / 60), 'min', 'scan time'],
    [f1(op.measured_m2), 'm²', 'surface measured'],
    [pct(op.grade3_share), '%', 'points 3 mm-grade'],
    [pct(op.unverified_face_share), '%', 'envelope face area unverified', op.zones.length ? 'warn' : 'pass'],
    [f0(contacts.length), '', 'contacts', hitState(contacts)],
  ]);
}
function tileTable(op) {
  const tiles = op.regions.slice(0, 24);
  const rows = tiles.map(r => tr([esc(r.id), at(r.bbox_m[0]), f2(r.measured_m2), f0(r.pts_per_m2), f1(r.sigma_mm), pct(r.grade3_share), pct(r.drone_share), chip(r.status === 'verified' ? 'pass' : 'warn', TILE[r.status])]));
  const more = op.regions.length > tiles.length ? ` Showing the ${tiles.length} largest of ${op.regions.length} tiles.` : '';
  return [table(['Tile', 'Where (min corner)', 'Measured m²', 'Points / m²', 'σ mm', '3 mm-grade %', 'Drone %', ''], rows, 'rr-num'), more];
}
const zoneWhat = z => z.kind === 'face' ? `Envelope face (${esc(facing(z.normal))}) with no measured surface within one cell` : 'Unresolved gap beside the object, no returns and not seen empty';
const zoneSize = z => z.kind === 'face' ? f2(z.area_m2) + ' m²' : f1(z.volume_m3) + ' m³';
function zoneTable(zones) {
  if (!zones.length) return '<p>None: every flagged face and gap beside the object was measured or seen empty.</p>';
  const top = zones.slice().sort((p, q) => zoneSizeOf(q) - zoneSizeOf(p)).slice(0, 24), faces = zones.filter(z => z.kind === 'face').length;
  const more = zones.length > top.length ? `<p class="rr-note">The ${top.length} largest of ${f0(zones.length)} zones (${f0(faces)} faces, ${f0(zones.length - faces)} gaps).</p>` : '';
  return table(['Zone', 'What', 'Where', 'Size', 'Access'], top.map(z => tr([esc(z.id), zoneWhat(z), at(z.centroid_m), zoneSize(z), esc(z.access)]))) + more;
}
function contactTable(contacts) {
  if (!contacts.length) return '<p>No contacts logged.</p>';
  return table(['Time', 'Vehicle', 'Hit', 'Where'], contacts.map(c => tr([clock(c.t), esc(c.vehicle), chip('fail', c.with), at(c.p)])));
}
const missingOp = run => run.hosted ? sec('Report not available for this run', '<p>This run finished without an operator report. The Evaluator view still shows the Judge result.</p>') : sec('Operator report not written yet', `<p>Write it from the saved cloud (seconds; reads no truth), then reopen:</p><pre class="rr-cmd">uv run --locked python tools/run_report.py ${esc(run.dir || 'runs/scan/<run>')}</pre>`);

function operator(raw, run, contacts) {
  if (!raw) return missingOp(run);
  const op = { ...raw, regions: raw.regions || [], zones: raw.zones || [], criteria: raw.criteria || [], action: raw.action || {}, method: raw.method || {} };
  const head = `<div class="rr-verdict" data-s="${esc(op.verdict)}"><span>${esc(VERDICT[op.verdict] || op.verdict)}</span><p><b>Recommended action.</b> ${esc(op.action.text)}</p></div>`;
  const checks = table(['Check', 'Rule', 'Result', ''], op.criteria.map(c => tr([esc(CHECK[c.id] || c.id), esc(c.rule), esc(c.value), chip(c.state, STATE[c.state] || c.state)])));
  const [tiles, more] = tileTable(op);
  return head + topFigures(op, contacts)
    + sec('Acceptance checks', checks, 'Proposed operator acceptance rules (ours, not challenge law). Fail when nothing was measured, on any contact, on an overrun or with more than half the flagged face area unverified; everything else asks for review.')
    + sec(`Coverage and uncertainty by region · ${f1(op.tile_m)} m tiles`, plan(op, contacts) + tiles,
      `${op.method.calibration ? 'σ estimates point-to-surface RMS using robot-specific fits where available. ' + f0(op.method.calibration.raw_points) + ' points retain fused σ.' : 'σ is the fuser’s uncertainty estimate.'} 3 mm-grade is the share of points expected within 3 mm of the surface, given each point’s σ. Judge coverage counts surface samples near a point. Verified: dense and at least half 3 mm-grade; coarse: dense, sensor-limited; sparse: under ${f0(op.method.min_pts_per_m2)} points per m².${more}`)
    + sec('Unverified zones', zoneTable(op.zones), `Where the fixed cameras flagged possible object, the scan measured nothing and no scanner ray passed through: either empty or missed.${op.seen_empty?.length ? ` ${f0(op.seen_empty.length)} more were seen empty (rays passed through) and are cleared.` : ''}`)
    + sec('Contacts', contactTable(contacts), 'Any contact fails (Rule 17), whatever it hit. In simulation these come from the simulator\'s contact check, standing in for the robots\' own bump and contact detection.');
}

const busy = r => Math.max(0, ...Object.values(r.sensors || {}).map(x => x.instrument_s || 0));
const caps = r => Object.values(r.sensors || {}).reduce((a, x) => a + (x.captures || x.scans || 0), 0);
function timing(t, rounds, stage) {
  const plat = Object.entries(t.per_platform || {}).map(([k, v]) => tr([esc(k), f1(v / 60) + ' min']));
  const rows = rounds.map((r, i) => tr([scanPhase(rounds, i, stage), esc(r.platform), esc(Object.keys(r.sensors || {}).join(', ')), f1(busy(r) / 60) + ' min', f0(caps(r))]));
  return sec('Timing', table(['Platform', 'Busy'], plat) + (rows.length ? table(['Phase', 'Platform', 'Sensors', 'Instrument', 'Captures'], rows) : ''), esc(t.note));
}
const regQuality = (k, r) => k === 'ground'
  ? `${f0(r.stations)} stations · fit ${f2(r.fit_rms_sigma_max)}σ · check ${f2(r.check_max_sigma_max)}σ · ≥ ${f0(r.targets_min)} targets`
  : `${f0(r.captures)} captures · ${f0(r.pairs)} pairs · last ICP step ${f2(r.last_step_mm)} mm`;
function registration(reg) {
  const rows = Object.entries(reg).map(([k, r]) => tr([esc(k), esc(r.method), regQuality(k, r)]));
  return sec('Registration (System-measured pose quality)', rows.length ? table(['Platform', 'Method', 'Quality'], rows) : '<p>No registration report in this run.</p>');
}
function cloud(op, s, fuse) {
  const pts = op.points_by_platform || fuse.merged || {}, env = op.envelope_m3 || s.envelope_m3 || {};
  return sec('Cloud', table(['Item', 'Value'], [
    tr(['Points', f0(op.points || s.points)]), tr(['Ground / drone / both', `${f0(pts.ground)} / ${f0(pts.drone)} / ${f0(pts.both_contributed)}`]),
    tr(['Fusion voxel', f2(op.voxel_mm) + ' mm']), tr(['Sensors', esc((op.sensors || s.sensors || []).join(', '))]),
    tr(['Envelope m³ candidate / unresolved', `${f1(env.candidate)} / ${f1(env.unresolved)}`])]));
}
function engineering(raw, run) {
  const op = raw || {}, s = run.summary || {}, dir = esc(run.dir || '<run>');
  return timing(s.scan_time_s || op.scan_time_s || {}, run.rounds || [], s.stage || op.stage) + registration(op.registration || {}) + cloud(op, s, run.fuse || {})
    + sec('Reproduce', `<pre class="rr-cmd">uv run --locked python tools/run_scan.py --rejudge --out ${dir}\nuv run --locked python tools/run_report.py ${dir}</pre>`, esc(op.method && op.method.note));
}

function missedTable(missed) {
  const regs = ((missed && missed.regions) || []).slice(0, 8);
  if (!regs.length) return sec('Where it missed', '<p>No coverage map for this run (tools/coverage_map.py).</p>');
  return sec(`Where it missed · ${f1(missed.missed_m2)} of ${f0(missed.area_m2)} m²`, table(['#', 'Facing', 'Area m²', 'Centre'], regs.map((r, i) => tr([String(i + 1), esc(r.facing), f2(r.area_m2), at(r.centroid_m)]))));
}
function worstParts(c) {
  const worst = (c.largest || []).filter(x => x.area_m2 >= 0.01).sort((a, b) => a.coverage_3mm - b.coverage_3mm).slice(0, 6);
  return worst.length ? sec('Worst parts at 3 mm (parts of 0.01 m² or more)', table(['Part', 'Within 3 mm %', 'Within 100 mm %', 'Area m²'], worst.map(x => tr([esc(x.component), pct(x.coverage_3mm), pct(x.coverage_100mm), f2(x.area_m2)])), 'rr-num')) : '';
}
function evaluator(judge, missed) {
  if (!judge) return sec('No Judge score for this run', '<p>The evaluator view needs the Judge report (score.json).</p>');
  const c = judge.components || {}, scored = (c.count || 0) - (c.unsampled || 0);
  return '<p class="rr-truth">Truth · evaluation only (D25). The operator never sees this: it compares the cloud with the reference model.</p>'
    + figs([[pct(judge.coverage_3mm), '%', 'within 3 mm', judge.coverage_3mm >= 0.9 ? 'pass' : 'warn'], [pct(judge.coverage_100mm), '%', 'within 100 mm'], [f2(judge.rms_mm), 'mm', 'RMS error', judge.rms_mm <= 3 ? 'pass' : 'warn'],
      [`${f0(c.with_no_coverage)} / ${f0(scored)}`, '', 'parts with no coverage', c.with_no_coverage ? 'warn' : 'pass']])
    + missedTable(missed) + worstParts(c);
}

const heading = (op, run) => run.label || run.id || (op && op.run) || 'Scan run';
function metaLine(op, run, bom, generated) {
  const s = run.summary || {};
  const kit = bom ? `${esc(bom.title || bom.assembly)} · $${f0(((bom.total_usd || {}).point || 0) / 1000)}k` : '';
  return [esc((op && op.stage) || s.stage), kit, `Generated ${esc(generated.toISOString().slice(0, 16).replace('T', ' '))} UTC`].filter(Boolean).join(' · ');
}

export const VIEWS = [['op', 'Operator'], ['eng', 'Engineering replay'], ['eval', 'Evaluator (truth)']];

export function renderReport({ op = null, run = {}, judge = null, missed = null, contacts = [], bom = null, generated = new Date() } = {}) {
  return `<header class="rr-head"><p class="rr-eyebrow">Scan run report</p><h2>${esc(heading(op, run))}</h2><p class="rr-meta">${metaLine(op, run, bom, generated)}</p></header>`
    + `<div class="rr-view" data-view="op"><h2 class="rr-ph">Operator</h2>${operator(op, run, contacts)}</div>`
    + `<div class="rr-view" data-view="eng"><h2 class="rr-ph">Engineering replay</h2>${engineering(op, run)}</div>`
    + `<div class="rr-view" data-view="eval"><h2 class="rr-ph">Evaluator (truth)</h2>${evaluator(judge, missed)}</div>`;
}
