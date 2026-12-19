import { choose, toggle } from '../../sensors/catalog.js';
import { state } from '../../../state.js';

export function actions(p) {
  if (state.stage !== 'Sensors' || p.kind !== 'sensor' || ['rejected', 'fixture'].includes(p.status)) return '';
  const ids=state.shortlists[p.subtype] ?? [];
  const added=ids.includes(p.id), full=!added && ids.length>=5;
  const chosen=state.chosen[p.subtype]===p.id;
  return '<div class="actions"><button class="vb flat" data-short '+(full?'disabled':'')+' data-help="'+(full?'Remove a product first. Five per modality.':'Toggle this product on your shortlist.')+'">'+(added?'Remove from shortlist':'+ Shortlist')+'</button>'+
    '<button class="vb flat on" data-choose '+(chosen?'disabled':'')+' data-help="'+(chosen?'Already selected for this modality.':'Use as Placement input. Installed cameras stay frozen.')+'">'+(chosen?'Selected':'Select for Placement')+'</button></div>';
}
export function wireActions(el,p) {
  el.querySelector('[data-short]')?.addEventListener('click',()=>toggle(p));
  el.querySelector('[data-choose]')?.addEventListener('click',()=>choose(p));
}
