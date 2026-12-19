// Small render kit for native sections (spec §6, D24 / UX14–16): value and unit in their own
// columns, data earns its prominence, legends as footnotes, hints instead of labels. HTML strings only.
import { scanPhase, groundScan } from '../../scanPhases.js';
import { esc } from '../plan.js';

export { esc };
const num = (v, d) => v == null || Number.isNaN(+v) ? '–' : (+v).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
export const f0 = v => num(v, 0), f1 = v => num(v, 1), f2 = v => num(v, 2);
const hintAttr = h => h ? ` data-hint="${esc(h)}"` : '';

// Key figures: [{ v, u, l, hint, tone }]
export const hero = items => `<div class="hero">${items.map(i =>
  `<div class="hf"${hintAttr(i.hint)}${i.tone ? ` data-tone="${i.tone}"` : ''}><b>${i.v}</b><span class="u">${i.u ?? ''}</span><span class="l">${esc(i.l)}</span></div>`).join('')}</div>`;

// Value rows: [label, value, unit, hint?, tone?]
// A plain number never breaks across lines ("10,206,\n300" in a narrow panel, red-team 12/18).
const whole = v => /^[-−+]?[\d.,]+$/.test(String(v)) ? ' style="white-space:nowrap;min-width:max-content"' : '';
export const kv = rows => `<div class="kv">${rows.map(([l, v, u, h, t]) =>
  `<span class="k"${hintAttr(h)}>${esc(l)}</span><span class="v"${t ? ` data-tone="${t}"` : ''}${whole(v)}>${v}</span><span class="u">${u ?? ''}</span>`).join('')}</div>`;

// Part-to-whole bar with 2 px gaps and a footnote legend. parts: [{ v, l, c (CSS colour), hint }]
// cap names what the shares divide (UX-028), shown above the bar, not only in the hover.
// A share that is above zero never reads 0 % (24 m³ of 156,000 m³ reads <1 %).
const share = (v, total) => { const p = 100 * (v || 0) / total; return p > 0 && p < 0.5 ? '&lt;1' : f0(p); };
export function stack(parts, { unit = '', fmt = f0, legend = true, cap = '' } = {}) {
  const total = parts.reduce((s, p) => s + (p.v || 0), 0) || 1;
  const segs = parts.filter(p => p.v > 0).map(p =>
    `<i style="flex:${p.v / total};background:${p.c}" data-hint="${esc(`${p.l}: ${fmt(p.v)} ${unit} · ${f1(100 * p.v / total)} %${p.hint ? ' · ' + p.hint : ''}`)}"></i>`).join('');
  const keys = legend ? `<div class="lg">${parts.map(p => `<span><i style="background:${p.c}"></i>${esc(p.l)} <b>${share(p.v, total)}</b> %</span>`).join('')}</div>` : '';
  return `${cap ? `<p class="fn">${esc(cap)}</p>` : ''}<div class="stack">${segs}</div>${keys}`;
}

// Rows with an inline magnitude bar: [{ l, v, max, txt, hint, sel, key }]
export const bars = (rows, { unit = '', head } = {}) => `<div class="bars">${head ? `<div class="bh"><span>${esc(head[0])}</span><span>${esc(head[1])}</span></div>` : ''}${rows.map(r =>
  `<button class="br" ${r.key != null ? `data-key="${esc(r.key)}"` : 'disabled'} aria-pressed="${!!r.sel}"${hintAttr(r.hint)}><span class="bl">${esc(r.l)}</span><span class="bt"><i style="width:${Math.max(0, Math.min(100, 100 * r.v / (r.max || 1)))}%"></i></span><span class="bv">${r.txt ?? f0(r.v)}</span><span class="u">${unit}</span></button>`).join('')}</div>`;

// Segmented control. options: [[value, label, hint?]]
export const seg = (name, options, value) => `<div class="seg" role="group" data-seg="${name}">${options.map(([v, l, h]) =>
  `<button data-v="${esc(v)}" aria-pressed="${String(v) === String(value)}"${hintAttr(h)}>${esc(l)}</button>`).join('')}</div>`;

export const truth = () => '<span class="chip truth" data-hint="Simulator truth: shown to evaluate the result. The scanning system never reads it.">truth</span>';
// Empty state: the sentence says what is missing; a command, if any, is one copy icon away (its hover
// shows it), not a code block (project lead 12/18: talk in tooltips).
export const empty = (msg, cmd) => `<div class="empty">${esc(msg)}${cmd ? ` <button class="cpy" data-cmd="${esc(cmd)}" data-hint="Copy command:<br><code>${esc(cmd)}</code>" aria-label="Copy command">⧉</button>` : ''}</div>`;
document.addEventListener('click', e => { const b = e.target.closest?.('button.cpy[data-cmd]'); if (b) { navigator.clipboard?.writeText(b.dataset.cmd); b.textContent = '✓'; setTimeout(() => { b.textContent = '⧉'; }, 1200); } });
export const note = t => `<p class="fn">${t}</p>`;
export const tone = (v, good, warn) => v == null ? '' : v >= good ? 'good' : v >= warn ? 'warn' : 'bad';

// Wire segmented controls and bar-row buttons inside el. handlers: { [segName]: v => …, rows: key => … }
export function wire(el, handlers) {
  el.addEventListener('click', e => {
    const b = e.target.closest('button'); if (!b || !el.contains(b)) return;
    const s = b.closest('[data-seg]');
    if (s && handlers[s.dataset.seg]) handlers[s.dataset.seg](b.dataset.v);
    else if (b.dataset.key != null && handlers.rows) handlers.rows(b.dataset.key);
  });
}

export function scanTiming(report) {
  const t = report.summary.scan_time_s ?? {};
  const phases = (t.rounds ?? []).map((v, i) => {
    const l = scanPhase(report.rounds, i, report.summary.stage);
    const c = l === groundScan ? 'var(--ground)' : 'var(--drone)';
    return { v, l, c };
  });
  const chart = stack([{ v: t.cameras ?? 0, l: 'Cameras + envelope', c: 'var(--env-cand)' }, ...phases], { unit: 's' });
  const sum = (t.cameras ?? 0) + (t.rounds ?? []).reduce((a, b) => a + b, 0);
  if (sum <= (t.total ?? 0) + 1) return chart;
  return chart + `<p class="fn">The bar shows ${f0(sum)} s of combined instrument time. Ground and aerial work overlap, so elapsed time is ${f1((t.total ?? 0) / 60)} min.</p>`;
}
