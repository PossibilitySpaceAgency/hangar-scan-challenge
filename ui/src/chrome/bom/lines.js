import { esc } from '../../format.js';
import { human } from '../../fields.js';
import { tier,priceBlock,safeLink } from '../../inspector/index.js';
import { badge,fold } from '../../inspector/groups.js';
import { keyFacts } from '../../panels/shared/selection/index.js';
import { shortName } from '../../panels/shared/product/header.js';
import { range,usd0,GROUP_TONE } from './summary.js';
import { judgeText } from './judgeText.js';

export const filters='<div class="bom-filter"><input type="search" aria-label="Filter hardware" placeholder="Filter item, make, model or ID" data-hint="Search all assembly lines">'+
  '<label><input type="checkbox" data-hint="Show premium items only"> Premium</label>'+
  '<label><input type="checkbox" data-hint="Exclude published prices"> Not published</label></div>';

// The platforms first (they are the design), then the site, compute and safety groups.
const LEAD=['discovery','ground','air'];
const SHOWCASE={discovery:'cameras',ground:'ground',air:'drone'};
export const order=groups=>[...groups].sort((a,b)=>{
  const i=LEAD.indexOf(a.id),j=LEAD.indexOf(b.id);
  return (i<0?99:i)-(j<0?99:j) || b.subtotal_usd.point-a.subtotal_usd.point;
});

function line(l,key) {
  const unit=l.price?.unit;
  return '<tr tabindex="0" data-key="'+esc(key)+'" data-card="bom:'+esc(key)+'"><td><b>'+esc(l.item)+'</b>'+(l.premium?badge('Premium'):'')+
    (l.counts_toward_20==='yes'?badge('Sensor'):'')+'<small>'+esc(shortName(l))+'</small></td>'+
    '<td class="n">'+esc(l.qty)+(unit && unit!=='each'?' <small class="u">'+esc(unit)+'</small>':'')+'</td><td class="n">'+usd0(l.price?.point_usd)+'</td><td class="n"><b>'+usd0(l.extended_usd?.point)+'</b></td>'+
    '<td>'+tier(l.price)+'</td></tr>';
}
function head(g,i) {
  const sc=SHOWCASE[g.id];
  return '<tr class="subtotal" id="bomg-'+esc(g.id)+'"><th colspan="3"><i class="sw" style="background:'+GROUP_TONE[i%GROUP_TONE.length]+'"></i>'+esc(g.title)+
    (sc?' <button class="sc-open" data-showcase="'+sc+'" data-hint="Model, specs and why, full screen">Showcase ⤢</button>':'')+'</th><th class="n" colspan="2">'+usd0(g.subtotal_usd.point)+' '+range(g.subtotal_usd)+'</th></tr>';
}
function list(name,items) {
  return items?.length ? fold(name,'<ul>'+items.map(x=>'<li>'+esc(x)+'</li>').join('')+'</ul>',false) : '';
}
export function table(b,inputs) {
  const [q,premium,other]=inputs;
  const query=q.value.toLowerCase().trim();
  const match=l=>(!premium.checked || l.premium) && (!other.checked || l.price?.confidence!=='published') &&
    [l.item,l.make,l.model,l.ref].join(' ').toLowerCase().includes(query);
  const body=order(b.groups).map((g,i)=>{
    const rows=g.lines.map((l,k)=>match(l)?line(l,g.id+':'+k):'').join('');
    return rows?head(g,i)+rows:'';
  }).join('');
  return '<table><thead><tr><th>Item</th><th class="n">Qty</th><th class="n">Unit</th><th class="n">Extended</th><th>Price basis</th></tr></thead><tbody>'+
    (body || '<tr><td colspan="5">No matching lines</td></tr>')+'<tr class="subtotal total"><th colspan="3">Assembly total</th><th class="n" colspan="2">'+usd0(b.total_usd.point)+' '+range(b.total_usd)+'</th></tr></tbody></table>'+
    list('Assumptions',b.assumptions)+list('Exclusions',b.exclusions);
}

const lead=t=>{ const s=String(t ?? '').split(/(?<=[.;])\s+(?=[A-Z"])/); return s.slice(0,2).join(' ')+(s.length>2?' …':''); };
function srcRow(pr) {
  const src=safeLink(pr?.src);
  return src?'<span>Source</span><a href="'+esc(src)+'" target="_blank" rel="noopener noreferrer">'+esc(new URL(src).hostname)+' ↗</a><span></span>':'';
}
// Hover card for one line: what it is, why, what it costs and on what basis, where the price is from.
export function lineCard(l,p) {
  const pr=l.price;
  return '<b>'+esc(l.item)+'</b><small class="hc-sub">'+esc([l.make,l.model].filter(Boolean).join(' · ') || shortName(l))+'</small>'+
    (l.justification?'<p class="hc-why">'+esc(lead(judgeText(l.justification)))+'</p>':'')+
    '<div class="hc-kv"><span>Unit</span><b>'+usd0(pr?.point_usd)+'</b>'+tier(pr)+
    '<span>Basis</span><b>'+esc(human(pr?.basis ?? '–'))+'</b><span>'+esc(pr?.date ?? '')+'</span>'+
    srcRow(pr)+'</div>'+
    (pr?.note?'<p class="hc-note">'+esc(pr.note)+'</p>':'')+(p?keyFacts(p):'')+'<p class="hc-foot">Click the row to pin it'+(p?'; Expand opens the full card':'')+'</p>';
}

export function inspect(l,p) {
  const tags=[l.catalog_kind,l.role,l.vehicle,l.premium && 'Premium'].filter(Boolean);
  const why=l.justification?'<p class="narrative">'+esc(judgeText(l.justification))+'</p>':l.premium?'<p class="fail">Rule 13 · Premium justification missing</p>':'';
  return '<h2>'+esc(l.item)+'</h2>'+esc([l.make,l.model].filter(Boolean).join(' · '))+
    '<div class="badges">'+tags.map(t=>badge(t)).join('')+'</div>'+why+
    (l.price_issue?'<p class="warn">'+esc(l.price_issue)+'</p>':'')+
    fold('Cost and sourcing',priceBlock(l.price,l.qty,l.extended_usd),true,'line')+
    (l.note?'<p class="narrative">'+esc(l.note)+'</p>':'')+
    (p?keyFacts(p)+'<button class="vb flat" data-product-modal="'+esc(p.id)+'" data-hint="Full product card with its model">Expand ⤢</button>':'');
}
