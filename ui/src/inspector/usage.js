import { D } from '../data.js';
import { esc,n0 } from '../format.js';
import { tier } from './index.js';

export function usage(id) {
  return (D.boms ?? []).flatMap(b=>b.groups.flatMap(g=>g.lines.flatMap((l,i)=>
    l.ref===id ? [{b,g,l,key:g.id+':'+i}] : [])));
}

export function links(rows) {
  return rows.map(({b,g,l,key})=>'<button class="usage" data-assembly="'+esc(b.assembly)+'" data-line="'+esc(key)+'" data-help="Locate this line in the bill of materials"><b>'+esc(b.title)+'</b><small>'+esc(g.title+' · '+l.item)+'</small>'+
    esc(l.qty)+' × '+(l.price?'$'+n0(l.price.point_usd):'Unpriced')+' '+tier(l.price)+(l.extended_usd?' · $'+n0(l.extended_usd.point):'')+'</button>').join('');
}
