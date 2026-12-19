import { D, loadLayout, bundle, sweepsOf } from '../../../data.js';

export default {
  controls(f, { bind, state, set, tip }) {
    const names = D.index.layouts.filter(l => l.installation).map(l => l.name);
    const o = { active: state.layout };
    bind(f, o, 'active', { label: 'Active', tip: 'Layout drawn in the viewport and shown in Results.', options: Object.fromEntries(names.map(n => [n, n])) }, v => loadLayout(v));
    const sw = sweepsOf(state.layout);
    if (sw.length) {
      const s = { crane: state.sweep ?? '' };
      const label = n => n.replace(/^crane/, 'x ') + ' m';
      bind(f, s, 'crane', { label: 'Crane', tip: 'Coverage with the crane bridge moved to another x, from the design study crane sweep. Same cameras; parked uses the map as supplied.', options: { parked: '', ...Object.fromEntries(sw.map(n => [label(n), n])) } }, v => loadLayout(state.layout, v || null));
    }
    const cmp = {};
    names.forEach(n => { cmp[n] = state.compare.includes(n); });
    const sub = f.addFolder({ title: 'Compare', expanded: false });
    tip(sub.element.querySelector('.control-heading'), 'Layouts shown side by side in Results. At most three.');
    names.forEach(n => bind(sub, cmp, n, { label: n, tip: `Include ${n} in the comparison table.` }, async () => {
      const on = names.filter(x => cmp[x]).slice(0, 3);
      await Promise.all(on.map(n => bundle(n)));
      set({ compare: on }, 'view');
    }));
  },
};
