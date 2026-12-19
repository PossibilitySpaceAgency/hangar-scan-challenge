import { D } from '../../data.js';
import { on,set,state } from '../../state.js';
import { hydrate } from '../../inspector/index.js';
import { activate } from '../../inspector/groups.js';
import { esc } from '../../format.js';
import { tab,tabHint,heading,summary,checksCard } from './summary.js';
import { filters,table,inspect,lineCard,order } from './lines.js';
import { registerCard } from '../../shell/hovercard.js';
import { activeBom,SUBMISSION } from '../../shell/bom.js';
// Only the final configuration (project lead 12/18 14:16 PT: "we're only using the final config, don't show others").
const final=()=>D.boms?.find(a=>a.assembly===SUBMISSION) ?? activeBom();
import './style.css';
import { judgeText } from './judgeText.js';

const drawer=document.querySelector('#bom'),button=document.querySelector('#bom-tab');
const find=selector=>drawer.querySelector(selector);
let active,returnTo;
let background=[];
const lineOf=key=>active?.groups.flatMap(g=>g.lines.map((line,i)=>({line,key:g.id+':'+i}))).find(r=>r.key===key)?.line;
// Full screen (project lead 12/18 09:33 PT: "BOM ... converted to a modal and made more legible ... hover
// cards for details"). Click a row to pin it on the right; hover for its card; Expand opens the product.
function select(key) {
  const side=find('.bom-detail');
  const l=lineOf(key);
  set({selBomLine:key});
  for (const row of drawer.querySelectorAll('[data-key]')) row.classList.toggle('active',row.dataset.key===key);
  side.scrollTop=0;
  if (!l) {
    side.innerHTML='<h3>The design</h3><p class="narrative">'+esc(judgeText(active.summary))+'</p>';
    return;
  }
  side.innerHTML=inspect(l,D.catalog.products.find(x=>x.id===l.ref));
  activate(side);
}
function renderRows(key) {
  const rows=find('.bom-rows');
  rows.innerHTML=table(active,drawer.querySelectorAll('.bom-filter input'));
  hydrate(rows);
  rows.querySelectorAll('[data-key]').forEach(row=>{
    row.onclick=e=>{if (!e.target.closest('a')) select(row.dataset.key);};
    row.onkeydown=e=>{if (e.target===row && e.key==='Enter') select(row.dataset.key);};
  });
  select(key);
  find('tr.active')?.scrollIntoView({block:'nearest'});
}
function open(b,key=null) {
  if (drawer.hidden) {
    returnTo=document.activeElement;
    background=[...document.querySelectorAll(':is(.topbar,#workspace,#dock):not([inert])')];
    for (const el of background) el.inert=true;
  }
  drawer.hidden=false;
  button.setAttribute('aria-expanded','true');
  if (!b) {
    drawer.innerHTML='<p>No BOM written. Run <code>python tools/bom.py --all</code>.</p><button class="vb flat" data-help="Close bill of materials">Close</button>';
    find('button').onclick=close;
  } else {
    active=b;
    if (state.assembly !== b.assembly) set({assembly:b.assembly}, 'data');
    button.innerHTML=tab(b); button.dataset.hint=tabHint(b);
    drawer.innerHTML='<div class="bom-win" role="dialog" aria-modal="true" aria-label="Bill of materials">'+heading(b)+'<div class="bom-body">'+
      '<div class="bom-center">'+summary(b,order)+filters+'<div class="bom-rows"></div></div><div class="bom-detail inspector"></div></div></div>';
    for (const el of drawer.querySelectorAll('[data-group]')) el.onclick=()=>find('#bomg-'+el.dataset.group)?.scrollIntoView({behavior:'smooth',block:'start'});
    find('[data-close]').onclick=close;
    find('.bom-filter').oninput=()=>renderRows(null);
    renderRows(key);
  }
  hydrate(drawer);
  find('button').focus();
}
function close() {
  drawer.hidden=true;
  drawer.replaceChildren();
  for (const el of background) el.inert=false;
  background=[];
  button.setAttribute('aria-expanded','false');
  returnTo?.focus();
  if (document.activeElement===document.body) button.focus();
}
function modalKey(e) {
  // Native dialogs above the BOM own their own Tab and Escape behavior.
  if (drawer.hidden || document.querySelector('dialog:modal') || e.defaultPrevented) return;
  if (e.key==='Escape') return close();
  if (e.key!=='Tab') return;
  const items=[...drawer.querySelectorAll('button,input,select,textarea,a[href],summary,[tabindex]')]
    .filter(el=>el.tabIndex>=0 && !el.matches(':disabled') && el.getClientRects().length);
  const first=items[0],last=items.at(-1);
  if (!drawer.contains(e.target) || e.target===(e.shiftKey?first:last)) {
    e.preventDefault();
    (e.shiftKey?last:first)?.focus();
  }
}
export function mountBom() {
  // The modal always shows the final configuration; the topbar figure follows it.
  const sync=()=>{
    const b=final();
    if (b===active && button.innerHTML) return;
    active=b; button.innerHTML=tab(b); button.dataset.hint=tabHint(b);
    if (!drawer.hidden && b) open(b,null);
  };
  sync();
  on('data',sync);
  registerCard('bom',key=>{const l=lineOf(key); return l && lineCard(l,D.catalog?.products.find(x=>x.id===l.ref));});
  registerCard('bomchecks',id=>{const b=D.boms?.find(a=>a.assembly===id); return b && checksCard(b);});
  drawer.addEventListener('pointerdown',e=>{if (e.target===drawer) close();});
  button.onclick=()=>drawer.hidden?open(final(),state.selBomLine):close();
  document.addEventListener('keydown',modalKey);
  document.addEventListener('click',e=>{
    const link=e.target.closest('.usage');
    if (link) open(final(),link.dataset.line);
  });
  on('stage',()=>{if (!drawer.hidden) close();});
}
