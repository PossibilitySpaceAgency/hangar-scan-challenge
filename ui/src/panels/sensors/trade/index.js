import { products, inspect } from '../catalog.js';
import { rank } from './metrics.js';
import { esc, n0, n2, note } from '../../../format.js';
import { tier, hydrate } from '../../../inspector/index.js';
import './style.css';

function cost(p) {
  const v=p.price;
  if (v?.point_usd==null) return '<small data-help="'+esc(p.price_issue || 'Purchase price not recorded')+'">Unpriced</small>';
  return '<span class="quote" data-help="'+esc([v.confidence,v.low_usd==null?null:'$'+n0(v.low_usd)+'–$'+n0(v.high_usd)].filter(Boolean).join(' · '))+'" data-tone="'+esc(v.confidence ?? 'unknown')+'">$'+n0(v.point_usd)+' '+tier(v)+'</span>';
}

function reading(n,missing='–') {
  return Number.isFinite(n) ? n2(n) : '<small>'+missing+'</small>';
}

function details({p,score}) {
  const fov=[p.values.fov_h_deg?.v,p.values.fov_v_deg?.v];
  return ' · Score '+(score?.toFixed(1) ?? 'unavailable')+(fov.every(Number.isFinite)?' · FOV '+fov.join(' × ')+'°':' · FOV not recorded');
}
function row(r,ctx,camera) {
  const {p}=r;
  const chosen=ctx.selected?.id===p.id;
  const name=esc(p.make.split(' ')[0]+' '+p.model.split(/ \(|, MPN/)[0]);
  const flag=chosen?'✓ ':ctx.shortlist.includes(p.id)?'★ ':'';
  return '<tr tabindex="0" data-id="'+esc(p.id)+'" class="'+(chosen?'chosen ':'')+(ctx.product?.id===p.id?'current':'')+'" data-help="'+name+esc(details(r))+' · Inspect product">'+
    '<td>'+flag+name+'</td><td>'+cost(p)+'</td><td>'+reading(r.Sampling,camera?'Needs lens':'–')+'</td><td>'+reading(camera && r.Time != null ? r.Time*1000 : r.Time)+'</td></tr>';
}

export default {
  render(el,{D,state}) {
    const ctx=products(D);
    const camera=ctx.modality.includes('camera');
    const grades=[...new Set(ctx.list.flatMap(p=>Object.values(p.values).map(v=>v.grade)))].join(', ');
    const heads=[
      ['Product','Click a row to inspect the product. ✓ selected, ★ shortlisted.'],
      ['Price','Unit price in USD. Confidence colour indicates the price source.'],
      [camera?'mm/px':'mm/step','Calc · IFOV (mrad) × range (m), or angular step (rad) × range (m) × 1000. Camera optics are required.'],
      [camera?'ms':'s',camera?'Calc · 1000 ÷ frame rate in Hz.':'First recorded scan duration.']
    ];
    const rejected=ctx.all.filter(p=>p.subtype===ctx.modality && p.status==='rejected');
    el.innerHTML='<table class="trade"><thead><tr>'+heads.map(([name,help],i)=>'<th scope="col" tabindex="0" data-help="'+esc(help+(i>=2?' Upstream grades · '+grades:''))+'">'+name+'</th>').join('')+'</tr></thead><tbody>'+
      rank(D,ctx.list,state).map(r=>row(r,ctx,camera)).join('')+'</tbody></table>'+
      note(ctx.shortlist.length+' of 5 shortlisted · '+rejected.length+' rejected. Select a row to inspect. Price dot shows confidence.')+
      rejected.map(p=>'<button class="vb flat" data-id="'+esc(p.id)+'" data-help="'+esc(p.why)+'">'+esc(p.model.split(' (')[0])+' · Rejected</button>').join('');
    for (const item of el.querySelectorAll('[data-id]')) {
      item.onclick=()=>inspect(item.dataset.id);
      item.onkeydown=e=>{if(e.key==='Enter' && item.tagName==='TR') item.click();};
    }
    hydrate(el);
  },
};
