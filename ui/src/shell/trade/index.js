// Trade studies (project lead 12/18 09:42 PT: "some kind of engineering analysis component that uses BKMs to
// show/score evaluation of products, capture tradeoffs"). One <dialog>, one tab per decision.
// Method: NASA SE Handbook § 6.8 / INCOSE decision analysis. Kepner-Tregoe musts screen the
// alternatives, a weighted matrix scores the survivors 0-10, then sensitivity (how far each weight
// can move before the winner changes) and uncertainty (values at the ends of their ranges).
// Data: trades.json, written by tools/trade.py from config/trades.toml + catalogue + BOM.
// Open from anywhere: an element with data-trade="<trade id>" (empty = first trade).
import './trade.css';
import { layoutStudy } from '../sec/placement.js';
import { curve } from '../sec/score.js';
import { renderLegacy } from '../legacy.js';
import { on, state } from '../../state.js';
import T from './trades.json';
import { esc, f0, f1 } from '../sec/kit.js';

const SETS = { ...T.weights, custom: { label: 'Custom', note: 'Drag a weight; totals, winner and sensitivity follow. Starts from the set you had open.' } };
let dlg, cur = T.trades[0].id, set = 'customer', custom = null;

const GRADE = { measured: ['M', 'measured', 'measured in our Sim and Judge'], vendor: ['V', 'vendor', 'vendor datasheet'], spec: ['V', 'vendor', 'vendor datasheet'],
  list: ['P', 'vendor', 'published or distributor price'], distributor: ['P', 'vendor', 'distributor price'], derived: ['D', 'derived', 'derived by arithmetic from sourced values'],
  estimate: ['E', 'assumed', 'engineer estimate'], assumption: ['A', 'assumed', 'assumption: not measured for this alternative'], judgment: ['J', 'third', 'judgment against the rubric'] };
const trade = id => T.trades.find(t => t.id === id) ?? T.trades[0];
const altOf = (t, id) => t.alts.find(a => a.id === id);
const short = (t, id) => altOf(t, id)?.label ?? id;

function fmt(v, c) {
  if (v == null) return '–';
  if (c.unit === 'USD') return '$' + (v >= 1e6 ? f1(v / 1e6) + 'M' : f0(v / 1e3) + 'k');
  if (c.unit === '0-10') return f0(v);
  return Math.abs(v) >= 100 ? f0(v) : (+v).toLocaleString('en-US', { maximumFractionDigits: 2 });
}
const unit = c => c.unit === 'USD' || c.unit === '0-10' ? '' : c.unit;

// Weights of the open set; custom starts as a copy of the last preset.
function weights() {
  if (set !== 'custom') return T.weights[set];
  return custom;
}
const W = t => Object.fromEntries(t.criteria.map(c => [c.id, +(weights()[c.id] ?? 0)]));

// The same maths as hangar.catalog.trade, for custom weights (presets read the committed results).
function totals(t, w) {
  const tw = Object.values(w).reduce((s, x) => s + x, 0) || 1, out = {};
  for (const a of t.alts) if (a.feasible) out[a.id] = Object.entries(w).reduce((s, [c, x]) => s + x * a.scores[c], 0) / tw;
  return out;
}
function sensitivity(t, w, win) {
  const feas = t.alts.filter(a => a.feasible);
  return t.criteria.map(({ id: c }) => {
    const rest = a => Object.entries(w).reduce((s, [k, x]) => k === c ? s : s + x * a.scores[k], 0);
    const W0 = altOf(t, win); let lo = 0, hi = Infinity, loTo = null, hiTo = null;
    for (const a of feas) {
      if (a.id === win) continue;
      const d = W0.scores[c] - a.scores[c], r = rest(W0) - rest(a);
      if (d > 0 && -r / d > lo) { lo = -r / d; loTo = a.id; }
      else if (d < 0 && r / -d < hi) { hi = r / -d; hiTo = a.id; }
    }
    return { criterion: c, weight: w[c], holds_from: Math.max(lo, 0), below_wins: lo > 0 ? loTo : null, holds_to: hi === Infinity ? null : hi, above_wins: hiTo };
  });
}
function result(t) {
  if (set !== 'custom') return t.results[set];
  const w = W(t), tot = totals(t, w), rank = Object.keys(tot).sort((a, b) => tot[b] - tot[a]);
  return { totals: tot, rank, winner: rank[0], agrees: rank[0] === t.pick, sensitivity: sensitivity(t, w, rank[0]), uncertainty: null, evidence_share: null };
}

const chip = v => { const g = GRADE[v.grade] ?? ['?', 'assumed', v.grade]; return `<i class="tr-g" style="--g:var(--grade-${g[1]})" aria-label="${esc(g[2])}">${g[0]}</i>`; };
const hint = (v, c) => esc([`${c.label}: ${fmt(v.v, c)} ${unit(c)}`.trim(), v.lo != null && v.hi != null && (v.lo !== v.v || v.hi !== v.v) ? `range ${fmt(v.lo, c)}–${fmt(v.hi, c)}` : '', GRADE[v.grade]?.[2] ?? v.grade, v.src, v.why].filter(Boolean).join(' · '));

function verdict(t, r) {
  const pick = short(t, t.pick), win = short(t, r.winner), tot = r.totals;
  const gap = r.agrees ? (r.rank[1] ? tot[t.pick] - tot[r.rank[1]] : null) : tot[r.winner] - tot[t.pick];
  const head = r.agrees
    ? `The matrix agrees with the pick: <b>${esc(pick)}</b>${gap != null ? `, ${f1(gap)} points ahead of ${esc(short(t, r.rank[1]))}` : ''}.`
    : `The matrix prefers <b>${esc(win)}</b> over the pick (<b>${esc(pick)}</b>) by ${f1(gap)} points under these weights.`;
  const other = Object.entries(t.results).filter(([k]) => k !== set).map(([k, x]) => `${esc(T.weights[k].label)}: ${esc(short(t, x.winner))}`).join(' · ');
  const u = r.uncertainty ? (r.uncertainty.robust ? 'Holds with every value at the bad end of its range.' : `Not robust to value ranges: ${esc(short(t, r.uncertainty.flips_to))} wins if the winner's values sit at the bad end of their range and its own at the good end.`) : '';
  const ev = r.evidence_share != null ? `${f0(100 * r.evidence_share)} % of the winner's score rests on measured or vendor values${r.evidence_share < 0.995 ? '; the rest is derived, estimated or judged' : ''}.` : '';
  return `<div class="tr-verdict" data-tone="${r.agrees ? 'good' : 'warn'}"><p>${head}</p><p class="fn">${[u, ev, other ? 'Other weight sets: ' + other : ''].filter(Boolean).join(' ')}</p></div>`;
}

function screen(t) {
  if (!t.musts?.length) return '';
  const rows = t.musts.map(m => `<tr><th scope="row">${esc(m.label)}${m.law ? ' <span class="tr-law" data-hint="A rule or a Decisions row">rule</span>' : ''}<span class="tr-src">${esc(m.src)}</span></th>${t.alts.map(a => {
    const s = a.musts[m.id];
    return `<td data-pass="${s.pass}"><b>${s.pass ? '✓' : '✗'}</b> ${esc(s.text.replace(/^fail:\s*/i, ''))}</td>`;
  }).join('')}</tr>`).join('');
  return `<section><h3>Screen: musts</h3><p class="fn">Kepner-Tregoe screen. An alternative that fails one is shown but not scored.</p><table class="tr-tab"><thead><tr><th></th>${t.alts.map(a => `<th>${esc(a.label)}</th>`).join('')}</tr></thead><tbody>${rows}</tbody></table></section>`;
}

function matrix(t, r) {
  const w = W(t), tw = Object.values(w).reduce((s, x) => s + x, 0) || 1, maxT = Math.max(...Object.values(r.totals));
  const col = a => `${a.id === t.pick ? ' data-pick' : ''}${a.id === r.winner ? ' data-win' : ''}${a.feasible ? '' : ' data-out'}`;
  const head = `<tr><th>Criterion</th><th class="n" data-hint="${esc(SETS[set].note ?? '')}">Weight</th>${t.alts.map(a => `<th${col(a)}>${esc(a.label)}${a.id === t.pick ? '<span class="tr-tag">pick</span>' : ''}${a.id === r.winner ? '<span class="tr-tag win">top</span>' : ''}${a.feasible ? '' : '<span class="tr-tag out">screened out</span>'}</th>`).join('')}</tr>`;
  const rows = t.criteria.map(c => {
    const wv = w[c.id];
    const wcell = set === 'custom' ? `<input type="range" min="0" max="50" step="1" value="${wv}" data-w="${c.id}" aria-label="Weight of ${esc(c.label)}"><span>${f0(wv)}</span>` : `${f0(wv)}<span class="tr-pct">${f0(100 * wv / tw)} %</span>`;
    return `<tr${wv ? '' : ' data-zero'}><th scope="row" data-hint="${esc(c.help)}">${esc(c.label)}<span class="tr-src">${esc(unit(c) || (c.unit === 'USD' ? 'USD' : 'rubric 0–10'))}${c.better === 'lower' ? ', lower is better' : ''}</span></th><td class="n tr-w">${wcell}</td>${t.alts.map(a => {
      const v = a.values[c.id], s = a.scores?.[c.id];
      return `<td${col(a)} data-hint="${hint(v, c)}"><span class="tr-v">${fmt(v.v, c)}${v.v != null && v.lo != null && v.hi != null && (v.lo !== v.v || v.hi !== v.v) ? '<sup>±</sup>' : ''}</span>${chip(v)}${s != null ? `<span class="tr-bar"><i style="width:${10 * s}%"></i></span><span class="tr-s">${f1(s)}</span>` : ''}</td>`;
    }).join('')}</tr>`;
  }).join('');
  const foot = `<tr class="tr-tot"><th scope="row">Weighted score</th><td class="n">/10</td>${t.alts.map(a => {
    const v = r.totals[a.id];
    return `<td${col(a)}>${v != null ? `<b>${f1(v)}</b><span class="tr-bar big"><i style="width:${100 * v / (maxT || 1)}%"></i></span><span class="tr-s">#${r.rank.indexOf(a.id) + 1}</span>` : '–'}</td>`;
  }).join('')}</tr>`;
  return `<section><h3>Decision matrix</h3><p class="fn">Scores 0–10: measured values by ratio to the best survivor, rubric values as judged. Grade: ${Object.entries({ M: 'measured', V: 'vendor', P: 'price', D: 'derived', E: 'estimate', A: 'assumption', J: 'judgment' }).map(([k, l]) => `${chip({ grade: { M: 'measured', V: 'vendor', P: 'list', D: 'derived', E: 'estimate', A: 'assumption', J: 'judgment' }[k] })} ${l}`).join(' ')}. Hover a cell for its source.</p>
  <div class="tr-scroll"><table class="tr-tab tr-mx"><thead>${head}</thead><tbody>${rows}</tbody><tfoot>${foot}</tfoot></table></div></section>`;
}

// One strip per criterion: the weight range over which the winner holds, the current weight, who takes over.
function sens(t, r) {
  const tw = Object.values(W(t)).reduce((s, x) => s + x, 0) || 1, top = Math.max(50, tw);
  const rows = r.sensitivity.map(s => {
    const c = t.criteria.find(x => x.id === s.criterion);
    const a = Math.min(s.holds_from, top), b = s.holds_to == null ? top : Math.min(s.holds_to, top);
    const pct = x => `${100 * x / top}%`;
    const txt = [s.below_wins ? `below ${f0(s.holds_from)}: ${esc(short(t, s.below_wins))}` : '', s.above_wins ? `above ${s.holds_to > top ? f0(top) + '+' : f0(s.holds_to)}: ${esc(short(t, s.above_wins))}` : ''].filter(Boolean).join(' · ') || 'never changes the winner';
    const tight = (s.below_wins && s.weight - s.holds_from < 0.2 * tw) || (s.above_wins && s.holds_to - s.weight < 0.2 * tw);
    return `<div class="tr-sr"${tight ? ' data-tight' : ''}><span class="tr-sl">${esc(c.label)}</span><span class="tr-st" data-hint="${esc(`Weight ${f0(s.weight)} now. ${short(t, r.winner)} stays on top for weights ${f0(s.holds_from)}–${s.holds_to == null ? 'any' : f0(s.holds_to)}, other weights unchanged.`)}"><i class="hold" style="left:${pct(a)};width:${pct(Math.max(0, b - a))}"></i><i class="now" style="left:${pct(Math.min(s.weight, top))}"></i></span><span class="tr-sx">${txt}</span></div>`;
  }).join('');
  return `<section><h3>Sensitivity: how far each weight can move</h3><p class="fn">One weight at a time, the others fixed (scale 0–${f0(top)} points). Shaded: ${esc(short(t, r.winner))} stays on top. Tick: the weight now. Amber rows flip within 20 % of the total weight.</p><div class="tr-sens">${rows}</div></section>`;
}

function body(t) {
  const r = result(t);
  // Show only the decision ids; the provenance note in trades.json is for the repo, not judges.
  const ids = String(t.decision ?? '').match(/\bD\d+\b/g) ?? [];
  return `<p class="sc-eyebrow">Trade study${ids.length ? ' · ' + esc(ids.join(', ')) : ''}</p><h2>${esc(t.title)}</h2><p class="sc-lede">${esc(t.question)}</p>`
    + verdict(t, r) + screen(t) + matrix(t, r) + sens(t, r)
    + `<section><h3>Basis</h3><p class="tr-note"><b>Case.</b> ${esc(t.case)}</p>${t.note ? `<p class="tr-note"><b>Evidence.</b> ${esc(t.note)}</p>` : ''}<p class="tr-note"><b>Weights.</b> ${esc(SETS[set].label)}: ${esc(SETS[set].note)}</p><p class="fn">Method: ${esc(T.method)} Source: config/trades.toml, scored by tools/trade.py.</p></section>`;
}

let disposeStudy;
function comparisons(article) {
  disposeStudy?.();
  article.insertAdjacentHTML('beforeend', '<details class="comparisons"><summary>Compare camera layouts and assembly costs</summary><div class="layouts"></div><div class="comparison"></div><h3>Assembly costs</h3>' + curve() + '</details>');
  const box = article.querySelector('.comparisons'), layouts = box.querySelector('.layouts');
  layoutStudy.wire(layouts);
  const update = () => {
    layouts.innerHTML = layoutStudy();
    box.querySelector('.comparison').hidden = state.compare.length < 2;
  };
  box.ontoggle = () => {
    disposeStudy?.();
    disposeStudy = null;
    if (!box.open) return;
    update();
    const off = [on('data', update), on('view', update), renderLegacy('ENV.PLC.cmp', box.querySelector('.comparison'))];
    disposeStudy = () => off.forEach(f => f());
  };
}
function render() {
  const t = trade(cur);
  for (const b of dlg.querySelectorAll('.tr-tabs [data-t]')) b.setAttribute('aria-selected', String(b.dataset.t === t.id));
  for (const b of dlg.querySelectorAll('.tr-sets [data-set]')) b.setAttribute('aria-pressed', String(b.dataset.set === set));
  dlg.querySelector('.tr-body').innerHTML = body(t);
  comparisons(dlg.querySelector('.tr-body'));
}

const X = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.6"/></svg>';
function shell() {
  if (dlg) return dlg;
  dlg = document.createElement('dialog');
  dlg.className = 'sc tr';
  dlg.setAttribute('aria-label', 'Trade studies');
  const dot = t => `<i class="tr-dot" data-tone="${t.results.customer?.agrees && t.results.brief?.agrees ? 'good' : t.results.customer?.agrees || t.results.brief?.agrees ? 'mixed' : 'warn'}" aria-hidden="true"></i>`;
  dlg.onclose = () => { disposeStudy?.(); disposeStudy = null; };
  dlg.innerHTML = `<header><b class="tr-title">Trade studies</b><nav class="sc-tabs tr-tabs" role="tablist">${T.trades.map(t => `<button role="tab" data-t="${t.id}" data-hint="${esc(t.question)}">${dot(t)}${esc(t.title)}</button>`).join('')}</nav><span class="grow"></span>`
    + `<div class="tr-sets" role="group" aria-label="Weight set">${Object.entries(SETS).map(([k, v]) => `<button data-set="${k}" data-hint="${esc(v.note)}">${esc(v.label)}</button>`).join('')}</div>`
    + `<button class="tr-print" data-hint="Print every trade study, or save it as PDF from the print dialog">Print / PDF</button><button class="ib sc-x" aria-label="Close" data-hint="Close (Esc)">${X}</button></header><article class="tr-body sc-text"></article>`;
  document.body.append(dlg);
  dlg.addEventListener('click', e => {
    if (e.target === dlg) return dlg.close();
    const b = e.target.closest('button'); if (!b) return;
    if (b.classList.contains('sc-x')) dlg.close();
    else if (b.dataset.t) { cur = b.dataset.t; render(); dlg.querySelector('.tr-body').scrollTop = 0; }
    else if (b.dataset.set) { if (b.dataset.set === 'custom' && set !== 'custom') custom = { ...T.weights[set] }; set = b.dataset.set; render(); }
    else if (b.classList.contains('tr-print')) print();
  });
  dlg.addEventListener('input', e => {
    const k = e.target.dataset?.w; if (!k) return;
    custom[k] = +e.target.value;
    const keep = dlg.querySelector('.tr-body').scrollTop;
    render();
    dlg.querySelector('.tr-body').scrollTop = keep;
    dlg.querySelector(`[data-w="${k}"]`)?.focus();
  });
  return dlg;
}

// Print every trade under the open weight set, one per page, outside the dialog.
function print() {
  const keep = cur, out = document.createElement('div');
  out.className = 'tr-printout';
  out.innerHTML = `<h1>Trade studies</h1><p class="fn">Weights: ${esc(SETS[set].label)}. ${esc(T.method)}</p>` + T.trades.map(t => { cur = t.id; return `<article class="tr-page">${body(t)}</article>`; }).join('');
  cur = keep;
  document.body.append(out);
  const root = document.documentElement, theme = root.dataset.theme;
  root.classList.add('tr-printing'); root.dataset.theme = 'light'; // paper is light whatever the screen theme
  const done = () => { out.remove(); root.classList.remove('tr-printing'); if (theme) root.dataset.theme = theme; else delete root.dataset.theme; window.removeEventListener('afterprint', done); };
  window.addEventListener('afterprint', done);
  window.print();
}

export function openTrade(id) {
  shell();
  if (id && T.trades.some(t => t.id === id)) cur = id;
  render();
  if (!dlg.open) dlg.showModal();
  dlg.querySelector('.tr-tabs [aria-selected=true]')?.focus();
}

// Delegated: any [data-trade] opens the dialog on that trade.
export function mountTrade() {
  document.addEventListener('click', e => {
    const t = e.target.closest('[data-trade]');
    if (!t || t.closest('dialog.tr')) return;
    e.preventDefault(); e.stopPropagation();
    openTrade(t.dataset.trade);
  }, true);
}
