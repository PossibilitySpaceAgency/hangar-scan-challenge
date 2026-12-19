import { tip } from '../chrome/tip.js';
import { esc } from '../format.js';
import { number, usd, human } from '../fields.js';
import './style.css';

const tiers={unpriced:'Unpriced',published:'Published',dated:'Dated',market:'Market',unverified:'Unverified',placeholder:'Placeholder'};
const grades={spec:'Datasheet',vendor:'Vendor','third-party':'Third-party',derived:'Derived',measured:'Measured',assumption:'Assumption'};
const info='<circle cx="8" cy="8" r="6"/><path d="M8 7v5M8 4v1.5"/>';
const out='<path d="M9 2h5v5M14 2 7 9M6 3H2v11h11v-4"/>';
export const safeLink = url => /^https?:\/\/[^\s]+$/i.test(url) ? url : '';
export function marker(text,color='unknown',href='') {
  const attrs='class="marker" data-tone="'+esc(color)+'" data-help="'+esc(text)+'" aria-label="'+esc(text)+'"';
  const icon='<svg aria-hidden="true" width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6">'+(href?out:info)+'</svg>';
  return href ? '<a '+attrs+' href="'+esc(href)+'" target="_blank" rel="noopener noreferrer">'+icon+'</a>' : '<span tabindex="0" '+attrs+'>'+icon+'</span>';
}
function source(value,product) {
  const raw=String(value.src ?? '');
  const direct=raw.match(/^https?:\/\/[^\s]+/i)?.[0];
  if (['derived','assumption','measured'].includes(value.grade)) return '';
  if (direct) return safeLink(direct);
  const page=raw.match(/^p\.\s*(\d+)/i);
  const pdf=safeLink(product?.datasheet?.url);
  if (!pdf || value.grade!=='spec') return '';
  return page ? pdf.split('#')[0]+'#page='+page[1] : pdf;
}
export function chip(value,product) {
  const text=[grades[value.grade] ?? 'Source not recorded',value.src,value.cond,value.grade==='spec' ? product?.datasheet?.title : '',value.grade==='spec' ? product?.datasheet?.version : ''].filter(Boolean).join(' · ');
  return marker(text,value.grade,source(value,product));
}
export const calc = formula => marker('Calc · Display only · '+formula,'calc');
export function tier(price) {
  const key=price ? price.confidence : 'unpriced';
  return '<span class="tier" data-tone="'+esc(key ?? 'unknown')+'">'+(tiers[key] ?? 'Unknown')+'</span>';
}
export function valueRow(label,value,unit='',mark='',key='',condition='') {
  const formatted=typeof value==='number' ? number(value) : value ?? 'Not recorded';
  const long=String(formatted).length>24;
  const missing=['Not published','Not recorded'].includes(formatted);
  const cond=condition ? ' tabindex="0" class="condition" data-help="'+esc('Condition · '+condition)+'"' : '';
  return '<div class="value-row '+(long?'long ':'')+(missing?'missing':'')+'"><span>'+(mark || marker('Reported · '+label))+'</span><span tabindex="0" data-help="'+esc(key || label)+'">'+esc(label)+'</span><strong'+cond+'>'+esc(formatted)+'</strong><small>'+esc(unit)+'</small></div>';
}

export function rangeBar(low,point,high,max=null) {
  const start=max==null ? low : 0;
  max??=high;
  if (![low,point,high,max].every(Number.isFinite) || !max) return '';
  const span=max-start || 1;
  const pos=x=>100*(x-start)/span;
  return '<div class="price-range"><i style="left:'+pos(low)+'%;width:'+(pos(high)-pos(low))+'%"></i><b style="left:'+pos(point)+'%"></b></div>';
}

export function priceBlock(price,qty=1,extended=null) {
  if (price?.point_usd==null) return tier(null)+noteText(price?.note || 'Purchase price not recorded.');
  const {point_usd:base,low_usd:low,high_usd:high}=price;
  const src=marker([price.confidence,price.src,price.range_rule].filter(Boolean).join(' · '),price.confidence,safeLink(price.src));
  let html=valueRow('Unit price',usd(base),'/ '+(price.unit || 'each'),src)+tier(price);
  if (low!=null && high!=null) html+=rangeBar(low,base,high)+valueRow('Range',usd(low)+' – '+usd(high),'USD',src)+noteText(price.range_rule);
  if (extended) html+=valueRow('Extended × '+number(qty),usd(extended.point),'USD',src)+valueRow('Range',usd(extended.low)+' – '+usd(extended.high),'USD',src);
  return html+priceMeta(price);
}
function priceMeta(price) {
  let html='';
  const link=safeLink(price.src);
  html+='<div class="price-meta">'+esc(human(price.basis || 'Unknown'))+' · <code>'+esc(price.date ?? 'Undated')+'</code>'+(link?'<a data-help="Price source" target="_blank" rel="noopener noreferrer" href="'+esc(link)+'">'+esc(new URL(link).hostname)+'</a>':'')+'</div>';
  if (price.note) html+='<details><summary data-help="Read price conditions">Price note</summary>'+noteText(price.note)+'</details>';
  return html;
}
const noteText = text => text?'<p class="note">'+esc(text)+'</p>':'';

export function facts(rows) {
  return rows.map(([label,value,unit,mark])=>{
    if (!unit && String(value).endsWith(' %')) return valueRow(label,value.slice(0,-2),'%',mark);
    return valueRow(label,value,unit,mark);
  }).join('');
}
export function hydrate(root) {
  for (const el of root.querySelectorAll('[data-help]')) {
    if (el._tippy) continue;
    tip(el,el.dataset.help,'top');
    el._tippy?.setProps({trigger:'mouseenter focus'});
  }
}
