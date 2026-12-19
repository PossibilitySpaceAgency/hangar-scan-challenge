import { esc } from '../format.js';
import { state,set } from '../state.js';
import { hydrate } from './index.js';

export const badge=(text,tone='')=>'<span class="badge '+(['warn','pass','fail'].includes(tone)?'state ':'')+tone+'">'+esc(text)+'</span>';
export function fold(name,body,open=true,type='',aside='') {
  if (!body) return '';
  const key=type+'.'+name;
  const expanded=type ? state.groups[key] ?? open : open;
  const group=type?' class="major" data-group="'+esc(key)+'"':'';
  return '<details'+group+(expanded?' open':'')+'><summary data-help="Expand or collapse '+esc(name)+'">'+esc(name)+'<small>'+esc(aside)+'</small></summary>'+body+'</details>';
}
export function activate(el) {
  el.classList.add('inspector');
  for (const d of el.querySelectorAll('[data-group]')) d.ontoggle=()=>{
    if(d.isConnected) set({groups:{...state.groups,[d.dataset.group]:d.open}});
  };
  hydrate(el);
}
