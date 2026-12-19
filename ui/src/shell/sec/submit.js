// Submit stage, native sections: what GMR receives, built from the selected BOM assembly and the
// latest scan run, plus a readiness checklist over every S and R objective in the sheet.
import { scan, caseNotice, selectedObject } from '../../scan.js';
import { state } from '../../state.js';
import { suite } from '../../panels/sim/suite.js';
import { contacts, clock, where } from '../../contacts.js';
import { motion } from '../../motion.js';
import { ROWS, isGate } from '../plan.js';
import { hero, kv, empty, note, esc, f0, f1 } from './kit.js';
import { activeBom } from '../bom.js';
import { ic } from '../icons.js';
import { drill } from './drill.js';

const bom = activeBom;
const noBom = () => empty('No BOM generated.', 'uv run --locked python tools/bom.py --all');
const link = (href, label, hint) => `<a href="${href}" download data-hint="${esc(hint ?? '')}">${esc(label)}</a>`;
const TONE = { pass: 'good', warn: 'warn', fail: 'bad' };

export function bomPdf() {
  const b = bom();
  if (!b) return noBom();
  const t = b.total_usd, base = '/api/bom/' + b.assembly + '/';
  const warning = hardwareNotice();
  return (warning ? note(esc(warning)) : '') + `<div class="dl">${(b.exports ?? []).map(f => link(base + f, f, f === 'bom.pdf' ? 'BOM with Notes justifications and the write-up' : 'Lines as CSV')).join('')}</div>`
    + kv([['Assembly', esc(b.title ?? b.assembly), '', `Generated ${b.date ?? ''}. Change it in the BOM.`], ['Total', '$' + f1(t.point / 1000) + 'k', '', `${f0(b.line_count)} lines`]]);
}

export function cfg() {
  const b = bom();
  if (!b) return noBom();
  return `<div class="dl">${link('/api/bom/' + b.assembly + '/sensor-config.json', 'sensor-config.json', 'Sensor configuration with datasheet links')}${link('/api/bom/' + b.assembly + '/compliance.json', 'compliance.json', 'Rule checks on this BOM')}</div>`
    + kv([['Sensors counted', `${f0(b.sensor_count?.yes)} / 20`, '', `${f0(b.sensor_count?.unclear)} unclear, ${f0(b.sensor_count?.no)} not counted`]]);
}

// The selected case's mesh and placement, so the command reproduces what the UI shows (UX-025).
function localCmd() {
  const c = suite?.case.find(x => x.id === state.caseName), pl = c?.placements.find(x => x.name === state.placement);
  const pose = pl ? ` --x ${pl.x ?? 0} --y ${pl.y ?? 0} --yaw ${pl.yaw ?? 0}` : '';
  return `uv run --locked python tools/run_scan.py ${c?.mesh ?? 'OBJECT.stl'}${pose} --stage ground-drone --out runs/scan/${c ? `${c.id}-${state.placement}` : 'NAME'}`;
}
export function local() {
  const obj = scan.report ? selectedObject() : null;
  return (scan.id ? kv([['Selected run', esc(scan.id) + (obj ? ' · ' + esc(obj) : ''), '', `${f0(scan.ids.length)} scan runs on this machine`]]) : kv([['Selected run', 'none', '']]))
    + drill('submit.cmd', 'Command: STL to PLY for this case and pose', `<div class="empty"><code>${esc(localCmd())}</code></div>`);
}

export function writeup() {
  return bom()?.writeup?.length ? '<button class="lnk" data-read>Read write-up ↗</button>' : '';
}
writeup.wire = el => el.addEventListener('click', e => {
  if (!e.target.closest('[data-read]')) return;
  const dialog = document.createElement('dialog');
  dialog.className = 'submission-reader';
  dialog.setAttribute('aria-label', 'System write-up');
  dialog.innerHTML = '<form method="dialog" class="secondary-header"><h2>System write-up</h2><button class="secondary-close" aria-label="Close">' + ic('x') + '</button></form>'
    + bom().writeup.map(s => `<h2>${esc(s.heading)}</h2><p>${esc(s.body)}</p>`).join('');
  document.body.append(dialog);
  dialog.addEventListener('close', () => dialog.remove(), { once: true });
  dialog.showModal();
});

// Every objective a judge or we will check (S, R, J, O), each with its evidence: the BOM's rule
// checks, then live evidence from this machine (files, the selected run), then the serving sections'
// sheet status. Permissions (status n/a, e.g. R14, R15) are not requirements and are counted apart.
const GROUP = { SUBMITREQ: 'Submission', RULES: 'Rules', JUDGE: 'Judging', OURS: 'Our standards' };
// Run evidence counts only for a run of the dock's object (UX-027): another object's contacts must not
// sit beside this case's command. mine() is the report when it belongs to this case.
// Likewise for hardware (UX-032): a run counts for the selected assembly only if it is that assembly's
// stage or every sensor it flew is on the assembly's BOM.
const ofCase = () => (scan.report && !caseNotice() ? scan.report : null);
const sensorRef = s => (typeof s === 'string' ? s.split(':').pop() : s?.product ?? s?.ref ?? '');
export function hardwareNotice() {
  const b = bom(), r = ofCase();
  if (!b || !r || b.assembly === r.summary?.stage) return null;
  const refs = new Set((b.groups ?? []).flatMap(g => g.lines ?? []).map(l => l.ref).filter(Boolean));
  const miss = [...new Set((r.sensors ?? []).map(sensorRef))].filter(x => x && !refs.has(x));
  return miss.length ? `This run used ${r.summary?.stage ?? 'different'} hardware (${miss.join(', ')}). Choose the matching assembly in the BOM to inspect the evidence.` : null;
}
const mine = () => (ofCase() && !hardwareNotice() ? scan.report : null);
const run = () => mine()?.summary, joint = () => run()?.stage === 'ground-drone';
// Contacts of the selected run, deduplicated (UX-024/026): R11 fails on any object contact and names it.
const say = c => `${c.vehicle} → ${c.with} at ${clock(c.t)} ${where(c.p)}`;
function objectContact() {
  if (!mine()) return null;
  const o = contacts().filter(c => c.with === 'object');
  return o.length ? [`${o.length} object contact${o.length > 1 ? 's' : ''}: ${o.map(say).join('; ')}`, 'fail'] : motion.data?._detector ? ['No object contact in the selected run', 'pass'] : null;
}
function hits() {
  if (!mine() || !motion.data) return null;
  if (!motion.data._detector) return ['Run has no contact log', 'warn'];
  const all = contacts();
  return all.length ? [`${all.length} contact${all.length > 1 ? 's' : ''} detected and logged: ${all.map(say).join('; ')}`, 'warn'] : ['Contact check ran: 0 contacts', 'pass'];
}
const EVIDENCE = {
  S1: () => bom()?.exports?.includes('bom.pdf') && ['bom.pdf generated', 'pass'],
  S3: () => bom() && ['sensor-config.json generated', 'pass'],
  S4: () => run() && (joint() ? ['Local run made the joint ground + drone PLY', 'pass'] : [`Selected local run is ${run().stage}, not the submission system`, 'warn']),
  S5: () => ['Hosted link not deployed yet', 'open'],
  R16: () => mine() && motion.data && ['Product models and motion play for the selected run', 'built'],
  R11: () => objectContact(),
  R17: () => hits(),
  J2: () => joint() && ['Ground and drone clouds fused in one frame for the selected run', 'built'],
};
const evidence = id => EVIDENCE[id]?.() || null;
function status(o, checks, served) {
  const c = checks.filter(x => x.id.split('-')[0] === o.id);
  if (c.length) return [c.some(x => x.status === 'fail') ? 'fail' : c.some(x => x.status === 'warn') ? 'warn' : 'pass', c.map(x => `${x.rule}: ${x.status}${x.detail ? ' (' + x.detail.slice(0, 80) + ')' : ''}`).join(' · ')];
  const e = evidence(o.id);
  if (e) return [e[1], e[0]];
  if (o.status === 'met') return ['pass', 'Marked met in the plan sheet'];
  const s = served(o.id), planned = s.filter(r => r.status === 'planned').length;
  return [planned || !s.length ? 'open' : 'built', `${s.length} sections serve it, ${planned} still planned`];
}
// Same set as the section's gate chip: the gates this readiness row traces in the sheet (UX-041).
function split(rows) {
  const traced = new Set((ROWS.find(r => r.id === 'SUBMIT.ready')?.traces ?? []).filter(isGate));
  const must = id => (traced.size ? traced.has(id) : isGate(id));
  const gate = rows.filter(r => must(r.o.id)), rest = rows.filter(r => !must(r.o.id));
  for (const r of gate) r.row[0] += ' · gate';
  return { gate, rest };
}
// Must-pass counts as the headline; everything else in one line beneath.
function headline(gate, rest) {
  const n = (k, rs = gate) => rs.filter(r => r.row[1] === k).length;
  return `<h4 class="sub">Must pass · ${f0(gate.length)} gates</h4>`
    + hero([{ v: f0(n('pass')), u: '', l: 'pass', tone: 'good' }, { v: f0(n('built')), u: '', l: 'built, unchecked' }, { v: f0(n('warn') + n('fail')), u: '', l: 'warn or fail', tone: n('fail') ? 'bad' : 'warn' }, { v: f0(n('open')), u: '', l: 'open', tone: n('open') ? 'warn' : '', hint: `No evidence yet, or a serving section is still planned: ${gate.filter(r => r.row[1] === 'open').map(r => r.o.id).join(', ') || 'none'}` }])
    + note(`Other objectives: ${f0(n('pass', rest))} pass · ${f0(n('built', rest))} built · ${f0(n('warn', rest) + n('fail', rest))} warn or fail · ${f0(n('open', rest))} open.`);
}
// Each objective label opens its hover card (what it is, how it counts); the row hint keeps the evidence.
const cards = html => html.replace(/<span class="k"([^>]*)>([RSJOM]\d+) /g, '<span class="k"$1 data-card="obj:$2">$2 ');
function objectiveRows() {
  const objs = ROWS.filter(r => r.level === 'objective' && /^[SRJO]\d/.test(r.id));
  const perms = objs.filter(o => o.status === 'n/a'), live = objs.filter(o => o.status !== 'n/a');
  const checks = bom()?.compliance?.checks ?? [];
  const served = id => ROWS.filter(r => r.traces.includes(id) && r.level !== 'objective');
  return { perms, rows: live.map(o => { const [st, why] = status(o, checks, served); return { o, row: [`${o.id} ${o.name}`, st, '', why, TONE[st] ?? (st === 'built' ? '' : 'warn')] }; }) };
}
// Must-pass gate counts (stage button headline, agents/research/ui-fresh/stage-buttons.md).
export function gateCounts() {
  const { gate } = split(objectiveRows().rows), n = k => gate.filter(r => r.row[1] === k).length;
  return { total: gate.length, pass: n('pass'), built: n('built'), warn: n('warn'), fail: n('fail'), open: n('open') };
}
export function ready() {
  const { perms, rows } = objectiveRows();
  // The headline counts only must-pass objectives (gates, UX-041); the rest are counted apart.
  const { gate, rest } = split(rows);
  const groups = Object.entries(GROUP).map(([g, label]) => {
    const rs = rows.filter(r => r.o.parent === g);
    return rs.length ? `<h4 class="sub">${label}</h4>` + cards(kv(rs.map(r => r.row))) : '';
  }).join('');
  // Sidebar audit 12/18: the gates that still need work are the to-do list; the rest is a drilldown.
  const todo = gate.filter(r => ['warn', 'fail', 'open'].includes(r.row[1]));
  const msg = caseNotice('pick it in Scan › Cloud') ?? hardwareNotice();
  return (msg ? note(`<b>Run evidence withheld for ${esc(state.caseName)}.</b> ${esc(msg)}`) : run() ? note(`Run evidence from ${esc(scan.id)} · ${esc(state.caseName)} · ${esc(run().stage ?? '')}.`) : '')
    + headline(gate, rest)
    + (todo.length ? `<h4 class="sub">Gates to close</h4>` + cards(kv(todo.map(r => [r.row[0].replace(' · gate', ''), ...r.row.slice(1)]))) : '')
    + drill('submit.ready.all', `All ${rows.length} objectives`, groups
      .replace('<h4 class="sub">', `<h4 class="sub" data-hint="${esc(`Rows marked · gate must pass. pass, warn, fail: BOM rule checks or live evidence from the selected run. built: every section serving it exists, not yet checked.${perms.length ? ` Not requirements: ${perms.map(o => o.id).join(', ')} (permissions).` : ''}`)}">`));
}
