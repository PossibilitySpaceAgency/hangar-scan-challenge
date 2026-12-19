import { products } from '../../sensors/catalog.js';
import { wireActions } from './actions.js';
import { note, esc } from '../../../format.js';
import { human,field } from '../../../fields.js';
import { fold,activate } from '../../../inspector/groups.js';
import { priceBlock } from '../../../inspector/index.js';
import { usage,links } from '../../../inspector/usage.js';
import { heading } from './header.js';
import { specs } from './specs.js';

export function renderProduct(el,p) {
  const used=usage(p.id);
  const {spec,performance,integration,unrecorded}=specs(p);
  const gaps=(p.gaps ?? []).map(k=>field(k).label).join(', ');
  const provenance=fold('Not published by vendor',esc(gaps),false)+
    fold('Not recorded yet',esc(unrecorded.join(', ')),false)+
    fold('Research notes',p.notes?'<p class="narrative research">'+esc(p.notes)+'</p>':'',false);
  const cost=priceBlock(p.price)+note(esc(p.price_issue || ''))+fold('In assemblies',used.length?links(used):note('Not used in any assembly.'));
  el.insertAdjacentHTML('beforeend',heading(p,new Set(used.map(x=>x.b.assembly)).size)+
    fold('Specifications',spec,true,'product')+
    fold('Performance',performance,true,'product','Catalogue conditions')+
    fold('Cost and sourcing',cost,true,'product')+
    fold('Integration',integration,false,'product')+
    fold('Provenance',provenance,false,'product')+
    '<p class="key" tabindex="0" data-help="Arrow opens a source. Focus an information icon to read conditions or the calculation.">'+
    ['spec','vendor','third-party','derived','assumption','measured'].map(k=>'<span data-tone="'+k+'">● '+human(k)+'</span>').join(' ')+'</p>');
  wireActions(el,p);
  activate(el);
}

// Sidebar: header, price line and actions only; the full card (specs, cost, provenance) opens in the
// product modal via Expand (project lead 12/18: rich detail in a modal, the sidebar stays legible).
function renderCompact(el,p) {
  const used=usage(p.id);
  el.insertAdjacentHTML('beforeend',heading(p,new Set(used.map(x=>x.b.assembly)).size));
  wireActions(el,p);
  activate(el);
}

export default {
  results(el,{D,state}) {
    if (state.selCam!=null || state.selCell!=null) { el.hidden=true; return; }
    const {product:p,rejected,selected}=products(D);
    // Only a picked product gets a card (sidebar audit 12/18): a default first-in-list card was noise.
    if (!state.selProduct && !selected) return el.insertAdjacentHTML('beforeend','<div class="empty">No product selected.</div>');
    if (!p) return el.insertAdjacentHTML('beforeend','<div class="crumb">Selection · product</div><h2>No eligible products</h2>'+note(rejected+' rejected. Change the modality or inspect the catalogue.'));
    renderCompact(el,p);
  }
};
