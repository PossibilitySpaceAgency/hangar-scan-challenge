// Hover-card renderers for the shell (project lead 12/18: "hover cards for details … most talking to the
// user should be done in tooltips"). Mechanism: hovercard.js, data-card="<kind>:<key>".
//   product:<catalog id>  catalogue row, fleet line, product id: price, 3 facts, why, 20-count
//   obj:<R|S|J|M|O id>   section chips, readiness rows: what it is and how it counts
//   gates:<id,id,…>       gate chip: the rules a section must pass
//   cam:<camera id>       coverage camera bars: product, field of view, area seen
import { registerCard } from './hovercard.js';
import { by, WEIGHT, isGate, esc } from './plan.js';
import { D } from '../data.js';
import { hfov, vfov } from '../format.js';

const usd = v => v == null ? 'Unpriced' : v >= 1000 ? '$' + (v / 1000).toFixed(1) + 'k' : '$' + Math.round(v);
// Markup follows hovercard.css: title + sub, a key/value grid, a serif "why", a foot line.
const kvs = rows => { const r = rows.filter(([, v]) => v != null && v !== ''); return r.length ? `<div class="hc-kv">${r.map(([k, v, u]) => `<span>${esc(k)}</span><b>${v}</b><span>${esc(u ?? '')}</span>`).join('')}</div>` : ''; };
const head = (title, sub) => `<b>${esc(title)}</b>${sub ? `<span class="hc-sub">${esc(sub)}</span>` : ''}`;
const COUNTS = { yes: 'Counts toward the 20 sensors', no: 'Does not count toward the 20 sensors', unclear: '20-sensor count unclear' };

// Up to three catalogue values, in the order a reader compares products.
const FACTS = [['range_max_m', 'Range', 'm'], ['point_rate_hz', 'Point rate', 'pts/s'], ['fov_h_deg', 'Field of view', '°'], ['frame_rate_hz', 'Frame rate', 'Hz'], ['payload_kg', 'Payload', 'kg'], ['battery_h', 'Battery', 'h'], ['speed_max_mps', 'Top speed', 'm/s'], ['mass_kg', 'Mass', 'kg']];
const facts = p => FACTS.filter(([k]) => p.values?.[k]?.v != null).slice(0, 3).map(([k, l, u]) => [l, esc((+p.values[k].v).toLocaleString('en-US')), u]);
const sub = p => [p.subtype?.replace(/-/g, ' '), p.status === 'rejected' ? 'rejected' : ''].filter(Boolean).join(' · ');
const priceRows = pr => [['Price', usd(pr.point_usd), pr.confidence ?? ''], pr.low_usd != null && ['Range', `${usd(pr.low_usd)} – ${usd(pr.high_usd)}`, '']];
const foot = p => `<p class="hc-foot">${esc(COUNTS[p.counts_toward_20] ?? '')}${['sensor', 'platform'].includes(p.kind) ? ` · <a data-product-modal="${esc(p.id)}">Details</a>` : ''}</p>`;
registerCard('product', (id, el) => {
  const p = (D.catalog?.products ?? []).find(x => x.id === id);
  if (!p) return null;
  const role = el?.dataset.role;
  return head(`${p.make} ${p.model}`, sub(p))
    + kvs([...priceRows(p.price ?? {}), ...facts(p), role && ['Role', esc(role), '']].filter(Boolean))
    + (p.why ? `<p class="hc-why">${esc(p.why)}</p>` : '') + foot(p);
});

function objective(id) {
  const o = by[id];
  if (!o) return null;
  const how = isGate(id) ? 'Must pass' : WEIGHT[id] ? (id === 'M6' ? 'Scored: cost' : `Scored: ${Math.round(WEIGHT[id] * 100)} % of the total`) : o.priority === 'P0' ? 'Required' : 'Our standard';
  return { o, how };
}
registerCard('obj', id => {
  const x = objective(id);
  return x && head(`${id} ${x.o.name}`, x.how) + `<p class="hc-why">${esc(x.o.purpose || x.o.fr)}</p>`;
});
registerCard('gates', ids => {
  const xs = ids.split(',').map(id => [id, by[id]]).filter(([, o]) => o);
  return xs.length ? head(`Must pass · ${xs.length}`, 'Rules this section serves') + kvs(xs.map(([id, o]) => [id, esc(o.name), ''])) : null;
});

function camRows(c) {
  const area = D.study?.painted?.stats?.per_camera_m2?.[c.id], i = c.intrinsics, z = c.pose?.position?.[2];
  return [i && ['Field of view', `${hfov(i).toFixed(0)} × ${vfov(i).toFixed(0)}`, '°'], z != null && ['Height', (+z).toFixed(1), 'm'], area != null && ['Map area seen', Math.round(area).toLocaleString('en-US'), 'm²']].filter(Boolean);
}
registerCard('cam', id => {
  const c = (D.layout?.inst?.cameras ?? []).find(x => x.id === id);
  if (!c) return null;
  const prod = (D.catalog?.products ?? []).find(p => p.id === c.product_id);
  return head(id, prod ? `${prod.make} ${prod.model}` : c.product_id ?? '') + kvs(camRows(c)) + '<p class="hc-foot">Click to paint only this camera</p>';
});
