import { D } from '../../../data.js';
import { human } from '../../../fields.js';
import { table, n0, esc, note } from '../../../format.js';

export default {
  results(el) {
    const b = D.layout?.cov?.blockers;
    if (!b?.length) { el.insertAdjacentHTML('beforeend', note('None listed.')); return; }
    el.insertAdjacentHTML('beforeend', table(['Part', 'Cells'], b.map(x => [esc(human(x.part)), n0(x.cells)])));
  },
};
