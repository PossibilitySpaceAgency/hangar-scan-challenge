import { D } from '../../../data.js';
import { clipRange } from '../../../viewport/layers/coverage.js';

export default {
  controls(f, { bind, state, set, button, monitor }) {
    const g = D.layout?.cov?.grid;
    if (!g) return monitor(f, 'Coverage', 'Generate a design study for this layout.', () => 'Unavailable');
    const upd = () => set({}, 'view');
    const c = state.cov;
    bind(f, c, 'mode', { label: 'Colour by', tip: 'Views: count of cameras seeing the cell. GSD: best ground sample distance. Separation: two views at least 60° apart.', options: { 'Views': 'views', 'GSD': 'gsd', 'Separation 60°': 'sep60' } }, upd);
    bind(f, c, 'min', { label: 'Show ≥ views', tip: 'Draw cells seen by at least this many cameras. 0 includes blind cells.', min: 0, max: 8, step: 1 }, upd);
    bind(f, c, 'deficient', { label: 'Only below req.', tip: `Draw only cells below the required view count (${D.layout.cov.min_views_required}), the cells that fail.` }, upd);
    bind(f, c, 'opacity', { label: 'Opacity', tip: 'Cell opacity.', min: 0.1, max: 1, step: 0.05 }, upd);
    bind(f, c, 'scale', { label: 'Cell size', tip: 'Drawn cube size as a fraction of the grid pitch.', min: 0.3, max: 1, step: 0.05 }, upd);
    const slab = a => {
      const lo = g.origin_m[a], hi = lo + g.pitch_m * (g.shape[a] - 1), [a0, a1] = clipRange(state, g, a);
      const o = { r: { min: a0, max: a1 } };
      bind(f, o, 'r', { label: `Slice ${'xyz'[a]} m`, tip: `Draw only cells whose centre lies in this ${'xyz'[a]} range. Slide to read the interior.`, min: lo, max: hi, step: g.pitch_m }, ev => { state.cov['xyz'[a]] = { min: ev.min, max: ev.max }; upd(); });
    };
    [2, 0, 1].forEach(slab);
    button(f, 'Reset slice', 'Restore all three axes to the full grid extent.', () => {
      state.cov.x = state.cov.y = state.cov.z = null;
      set({}, 'stage', 'view');
    });
  },
};
