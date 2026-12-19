import { esc,pct } from '../../format.js';
import { usd } from '../../fields.js';
import { tier } from '../../inspector/index.js';
import { badge } from '../../inspector/groups.js';

export const usd0=n=>usd(Number.isFinite(n)?Math.round(n):n);
const short=n=>n>=1000?'$'+Math.round(n/1000)+'k':usd0(n);
export const range=(t,fmt=usd0)=>'<small class="interval">'+fmt(t.low)+'–'+fmt(t.high)+'</small>';

// Keep the estimate distinct from the action. Full precision and range are in the hint.
export function tab(b) {
  const total = b?.total_usd.point;
  const cost = Number.isFinite(total) ? ' <b>'+short(total)+'</b>' : '';
  return '<svg class="i" viewBox="0 0 16 16" aria-hidden="true"><rect x="2" y="1.5" width="12" height="13" rx="2"/><path d="M5 5h.2M8 5h3M5 8h.2M8 8h3M5 11h.2M8 11h3"/></svg>BOM'+cost;
}
export const tabHint=b=>b?'<b>Bill of materials</b> · '+esc(b.title ?? b.assembly)+'<br>'+usd0(b.total_usd.point)+', range '+usd0(b.total_usd.low)+'–'+usd0(b.total_usd.high)+' · '+esc(b.compliance?.status || 'unchecked')+'<br>Open cost breakdown':'No BOM on this server';

function confidence(b) {
  const parts=Object.entries(b.confidence_usd).filter(([k,v])=>k!=='unpriced_lines' && v>0);
  return '<div class="confidence">'+parts.map(([k,v])=>'<i data-tone="'+esc(k)+'" style="flex:'+v+'" data-hint="'+esc(tier({confidence:k}).replace(/<[^>]+>/g,'')+' · '+usd0(v)+' · '+pct(100*v/b.total_usd.point,0))+'"></i>').join('')+'</div>'+
    '<div class="lg">'+parts.map(([k,v])=>'<span>'+tier({confidence:k})+' '+pct(100*v/b.total_usd.point,0)+'</span>').join('')+'</div>';
}

// Where the money goes: one bar, a segment per group, largest first; click scrolls to the group.
export const GROUP_TONE=['var(--acc)','var(--ground)','var(--drone)','var(--violet)','var(--blue)','var(--good)','var(--warn)','var(--dim)'];
export function split(b,order) {
  const gs=order(b.groups),total=b.total_usd.point || 1;
  const seg=(g,i)=>'<button data-group="'+esc(g.id)+'" style="flex:'+g.subtotal_usd.point+';background:'+GROUP_TONE[i%GROUP_TONE.length]+'" data-hint="'+esc(g.title+' · '+usd0(g.subtotal_usd.point)+' · '+pct(100*g.subtotal_usd.point/total,0))+'"></button>';
  return '<div class="split">'+gs.map(seg).join('')+'</div><div class="split-lg">'+gs.map((g,i)=>'<button data-group="'+esc(g.id)+'"><i style="background:'+GROUP_TONE[i%GROUP_TONE.length]+'"></i>'+esc(g.title.split(/[:(]/)[0].trim())+' <b>'+short(g.subtotal_usd.point)+'</b></button>').join('')+'</div>';
}

export function summary(b,order) {
  const {yes,unclear}=b.sensor_count;
  const share=b.no_public_price?.share_of_value;
  const checks=b.compliance.checks ?? [],bad=checks.filter(c=>c.status!=='pass');
  const ruleLine=checks.length?'<span data-card="bomchecks:'+esc(b.assembly)+'" class="rules-sum">'+(checks.length-bad.length)+' of '+checks.length+' rule checks pass'+(bad.length?' · '+bad.map(c=>badge(c.id+' '+c.status,c.status)).join(' '):'')+'</span>':'';
  return '<div class="totals"><div><span class="l">Priced total</span><strong>'+usd0(b.total_usd.point)+'</strong> '+range(b.total_usd,short)+confidence(b)+'</div>'+
    '<div><span class="l">Perception sensors</span><b class="'+(yes>20?'fail':'')+'">'+yes+' <small>of 20</small>'+(unclear?' <span class="warn">+'+unclear+'?</span>':'')+'</b><meter max="20" value="'+Math.min(20,yes)+'"></meter></div>'+
    '<div><span class="l">No public price</span><b>'+(share==null?'Unknown':pct(share*100,0))+'</b><small>of value · '+b.unpriced_lines.length+' unpriced lines</small></div></div>'+
    split(b,order)+'<div class="checks">'+ruleLine+'</div>';
}

export function checksCard(b) {
  return '<b>Rule checks · '+esc(b.title)+'</b><ul class="hc-list">'+(b.compliance.checks ?? []).map(c=>'<li>'+badge(c.id+' '+c.status,c.status)+' '+esc([c.rule,c.detail].filter(Boolean).join(' · '))+'</li>').join('')+'</ul>';
}

export function heading(b) {
  const links=b.exports.map(f=>'<a download data-hint="Download '+esc(f)+'" href="/api/bom/'+encodeURIComponent(b.assembly)+'/'+f+'">'+f.slice(4).toUpperCase()+'</a>');
  return '<div class="bom-heading"><div><span class="eyebrow">Bill of materials</span><h2>'+esc(b.title)+' '+(b.stage && b.stage!=='research'?badge(b.stage,'state'):'')+'</h2><code>'+
    esc([b.assembly,b.date].filter(Boolean).join(' · '))+' · '+b.line_count+' lines</code></div>'+
    '<button class="tr-open" data-trade="" data-hint="Why each product won: alternatives, weighted scores, sensitivity">Trade studies ⚖</button>'+(links.length?'<span class="exports">Export '+links.join(' ')+'</span>':'')+'<button class="ib bom-x" aria-label="Close" data-hint="Close (Esc)" data-close><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.6"/></svg></button></div>';
}
