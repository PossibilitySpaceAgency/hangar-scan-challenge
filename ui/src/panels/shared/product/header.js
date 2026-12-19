import { esc,n0 } from '../../../format.js';
import { human } from '../../../fields.js';
import { safeLink,tier } from '../../../inspector/index.js';
import { badge } from '../../../inspector/groups.js';
import { actions } from './actions.js';

const drawings={
  camera:'M7 17h27v20H7z M34 23l9-5v18l-9-5z M15 17v-4h10v4 M20 37v6m-7 0h14',
  platform:'M8 16h34v18H8z M16 16v-5h18v5 M12 35v6h6v-6m14 0v6h6v-6 M15 25h20',
  sensor:'M15 10h20v27H15z M15 16h20M15 29h20M25 37v6M17 43h16 M21 18v9h8v-9z',
  component:'M8 15l17-7 17 7v21l-17 7-17-7z M8 15l17 7 17-7M25 22v21'
};
function thumbnail(p) {
  const path=drawings[p.subtype.includes('camera')?'camera':p.kind] ?? drawings.component;
  const art=p.local_image ? '<img src="'+esc(p.local_image)+'" alt="Product">' :
    '<svg viewBox="0 0 50 50" fill="none" stroke="currentColor" stroke-width="1.5"><path d="'+path+'"/></svg>';
  return '<span tabindex="0" class="thumbnail" data-help="'+(p.local_image?'Catalogue image':'Generic illustration · no product image')+'">'+art+'<span class="preview">'+art+'</span></span>';
}

function quick(label,url,help) {
  const name=esc(label);
  if (!safeLink(url)) return '<span class="muted" tabindex="0" data-help="'+esc(label+' unavailable. '+help)+'">'+name+'</span>';
  return '<a target="_blank" rel="noopener noreferrer" href="'+esc(url)+'" data-help="'+esc(help||url)+'">'+name+' ↗</a>';
}
function quickLinks(p) {
  const d=p.datasheet ?? {};
  return '<div class="quick">'+quick('Datasheet',d.url,[d.title,d.version,d.retrieved].filter(Boolean).join(' · '))+
    quick('Product page',p.product_url,'Manufacturer page')+quick('3D model',p.model_3d?.url,p.model_3d?.license || 'Rule 16 · CAD or URDF required')+
    quick('Price source',p.price?.src,p.price?.date ?? 'No public source recorded')+'</div>';
}

export const shortName=p=>[p.make,p.model?.split(/ \(|, MPN/)[0]].filter(Boolean).join(' ');
function tags(p) {
  const count={yes:'Counts toward 20',no:'Does not count',unclear:'20-count unclear'};
  return badge(human(p.status),'state '+p.status)+badge(human(p.kind)+' · '+human(p.subtype))+
    (p.roles ?? []).map(r=>badge(human(r))).join('')+(count[p.counts_toward_20]?badge(count[p.counts_toward_20]):'');
}
function answer(p,count) {
  const flags=(p.gaps ?? []).map(human);
  if (p.kind!=='component' && !p.model_3d?.url) flags.push('No 3D model');
  if (!p.price || ['dated','unverified','placeholder'].includes(p.price.confidence)) flags.push('Verify price');
  const price=p.price?.point_usd!=null ? '$'+n0(p.price.point_usd):'Unpriced';
  return '<div class="answer"><strong>'+price+'</strong>'+tier(p.price)+' · In '+count+' assembl'+(count===1?'y':'ies')+
    (flags.length?' · <span class="warn" tabindex="0" data-help="'+esc(flags.join(' · '))+'">'+flags.length+(flags.length===1?' flag':' flags')+'</span>':'')+'</div>';
}
export function heading(p,count) {
  const qualifier=p.model.slice(p.model.split(/ \(|, MPN/)[0].length).replace(/^, /,'');
  return '<div class="crumb">Selection · product<button class="sc-open identity-x" data-product-modal="'+esc(p.id)+'" data-hint="Open the full card with the 3D model">Expand ⤢</button></div><div class="identity">'+thumbnail(p)+'<div><h2>'+esc(shortName(p))+'</h2>'+
    (qualifier?'<div class="qual">'+esc(qualifier)+'</div>':'')+
    '<div class="badges">'+tags(p)+'<span class="key">'+esc(p.id)+'</span></div></div></div>'+
    quickLinks(p)+answer(p,count)+actions(p)+
    (p.status==='rejected'?'<div class="banner bad">Rejected: '+esc(p.why ?? '')+'</div>':'<p class="narrative">'+esc(p.why ?? '')+'</p>');
}
