// What each platform modal shows. Copy is the BOM's own justification lines; specs, prices and links
// come from the catalogue (runs/bom/catalog.json) with their grade, date and confidence; run figures
// from the selected case's scan_targets.json. Typed by hand: the tab names and the one-line role (KINDS).
import { D } from '../../data.js';
import { state } from '../../state.js';
import { activeBom, SUBMISSION } from '../bom.js';
import { role } from '../sec/run.js';
import { field, usd } from '../../fields.js';
import { tier } from '../../inspector/index.js';
import { esc, f0, f1 } from '../sec/kit.js';
import { judgeText } from '../../chrome/bom/judgeText.js';

export const KINDS = {
  cameras: { tab: 'Cameras', eyebrow: 'Discover', group: 'discovery', what: 'Eight fixed cameras find the object and carve the envelope that both vehicles plan from.', clip: 'hsc-cameras' },
  ground: { tab: 'Ground robot', eyebrow: 'Scan low', group: 'ground', what: 'Walks under wings and fuselage and scans windows near the envelope: undersides, sides and low surfaces.', clip: 'hsc-spot-vz600i', share: 'ground' },
  drone: { tab: 'Drone', eyebrow: 'Scan high', group: 'air', what: 'Covers what the ground plan leaves, mostly up-facing and high surfaces, and resects on the wall targets at every hover.', clip: 'hsc-spirit-motioncam', share: 'drone' },
};

export const product = id => (D.catalog?.products ?? []).find(p => p.id === id);
const bom = () => {
  const a = activeBom();
  return a?.groups?.some(g => Object.values(KINDS).some(k => k.group === g.id)) ? a : D.boms?.find(b => b.assembly === SUBMISSION) ?? a;
};
const group = kind => bom()?.groups?.find(g => g.id === KINDS[kind].group);
const linkOut = (url, label) => url && /^https?:/.test(url) ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(label)} ↗</a>` : '';

export function title(kind) {
  const g = group(kind);
  return g?.title?.replace(/^[^:]*:\s*/, '') ?? KINDS[kind].tab;
}

// Headline figures: what this platform costs in the BOM, how many sensors it counts, its envelope share.
export function hero(kind) {
  const g = group(kind), lines = g?.lines ?? [];
  const sensors = lines.filter(l => l.catalog_kind === 'sensor').reduce((s, l) => s + (+l.qty || 0), 0);
  const out = [{ v: g ? '$' + f0((g.subtotal_usd?.point ?? 0) / 1000) + 'k' : '–', l: 'in the BOM', hint: g ? `Range $${f0(g.subtotal_usd.low / 1000)}k–$${f0(g.subtotal_usd.high / 1000)}k · ${bom().title ?? bom().assembly}` : '' },
    { v: f0(sensors), l: 'sensors toward the 20 cap' }];
  const s = share(KINDS[kind].share);
  if (s) out.push({ v: f0(s.pct) + ' %', l: 'of the envelope boundary', hint: `${f0(s.area)} m² of ${f0(s.all)} m² scan-target patches assigned to this platform, case ${state.caseName ?? ''}` });
  return `<div class="sc-hero">${out.map(o => `<div${o.hint ? ` data-hint="${esc(o.hint)}"` : ''}><b>${o.v}</b><span>${esc(o.l)}</span></div>`).join('')}</div>`;
}
function share(kind) {
  const t = D.targets;
  if (!kind || !t?.patches?.length) return null;
  let area = 0, all = 0;
  for (const p of t.patches) { all += p.area_m2; if (role(p) === kind) area += p.area_m2; }
  return { pct: 100 * area / (all || 1), area, all };
}

// Why: the justification of every line that has one, led by the catalogue product it names.
export function why(kind) {
  const lines = (group(kind)?.lines ?? []).filter(l => l.justification);
  if (!lines.length) return '';
  // Lead sentence in view, the evidence behind it one click away.
  const one = l => {
    const [lead, ...rest] = judgeText(l.justification).split(/(?<=[.;])\s+(?=[A-Z"])/);
    return rest.length ? `<details class="sc-why"><summary><b>${esc(l.item)}.</b> ${esc(lead)}</summary><p>${esc(rest.join(' '))}</p></details>`
      : `<p class="sc-why"><b>${esc(l.item)}.</b> ${esc(lead)}</p>`;
  };
  const trade = { ground: 'ground-platform', drone: 'drone-platform', cameras: 'architecture' }[kind]; // trade-study thread hook
  return `<section><h3>Why this</h3>${lines.map(one).join('')}${trade ? `<button class="tr-open" data-trade="${trade}" data-hint="How this pick scored against the alternatives">Trade study ⚖</button>` : ''}</section>`;
}

const num = v => typeof v === 'number' ? (Math.abs(v) >= 100 ? f0(v) : f1(v).replace(/\.0$/, '')) : esc(String(v));
// Key datasheet values of one product: numeric or short, each with its grade and condition on hover.
function specRows(p) {
  return Object.entries(p.values ?? {}).filter(([, x]) => x && x.v != null && String(x.v).length < 40).slice(0, 9).map(([k, x]) => {
    const f = field(k);
    return `<span class="k">${esc(f.label)}</span><span class="v" data-hint="${esc([x.grade, x.cond, x.src].filter(Boolean).join(' · '))}">${num(x.v)}</span><span class="u">${esc(f.unit)}</span>`;
  }).join('');
}
export const mainProducts = kind => [...new Set((group(kind)?.lines ?? []).filter(l => ['platform', 'sensor'].includes(l.catalog_kind) && l.ref).map(l => l.ref))].map(product).filter(Boolean);

export function specs(kind) {
  return mainProducts(kind).map(p => `<section><h3><button class="sc-prod" data-product="${esc(p.id)}" data-hint="Open the full product card">${esc(p.make.split(' (')[0])} ${esc(p.model.split(/ \(|, MPN| \+ /)[0])}</button></h3>`
    + `<div class="kv">${specRows(p)}</div>`
    + `<p class="sc-links">${[linkOut(p.product_url, 'Product page'), linkOut(p.datasheet?.url, 'Datasheet'), linkOut(p.model_3d?.url, '3D model')].filter(Boolean).join(' · ')}</p></section>`).join('');
}

// Every BOM line of the platform: qty, unit price with its confidence.
export function parts(kind) {
  const g = group(kind);
  if (!g) return '';
  const row = l => {
    const p = l.ref ? product(l.ref) : null, price = p?.price ?? l.price ?? null;
    return `<tr><td>${esc(l.item)}${p ? `<span class="sc-ref">${esc(p.make.split(' (')[0])} ${esc(p.model.split(/ \(|, MPN/)[0])}</span>` : ''}</td><td class="n">${f0(+l.qty)}</td><td class="n">${usd(price?.point_usd)}</td><td>${tier(price)}${price?.date ? `<span class="sc-ref">${esc(price.date)}</span>` : ''}</td></tr>`;
  };
  return `<section><h3>Bill of materials</h3><table class="sc-bom"><thead><tr><th>Item</th><th class="n">Qty</th><th class="n">Unit</th><th>Price basis</th></tr></thead><tbody>${g.lines.map(row).join('')}</tbody></table></section>`;
}

export const modelNote = '<p class="fn">Models are parametric from datasheet dimensions, not vendor CAD. Drag to orbit.</p>';
