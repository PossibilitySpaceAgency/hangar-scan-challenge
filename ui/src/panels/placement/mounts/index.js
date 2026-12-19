import { D } from '../../../data.js';
import { table, n2, esc, note } from '../../../format.js';

export default {
  results(el) {
    const m = D.layout?.mounts;
    if (!m?.length) { el.insertAdjacentHTML('beforeend', note('No mounts.json for this layout.')); return; }
    el.insertAdjacentHTML('beforeend', table(['Camera', 'Nearest', 'm', 'Flags'], m.map(x => [esc(x.camera), esc(x.nearest_part), n2(x.distance_to_structure_m), x.ok ? esc((x.flags ?? []).join(', ').replace(/_/g, ' ') || 'ok') : `<span class="fail">fails</span>`])));
  },
};
