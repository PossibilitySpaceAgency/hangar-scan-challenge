import { human } from '../../../fields.js';
import { D } from '../../../data.js';

export default {
  controls(f, { monitor }) {
    const cams = D.layout?.inst?.cameras ?? [];
    const kinds = {};
    cams.forEach(c => { const k = c.mount?.kind ?? 'unknown'; kinds[k] = (kinds[k] ?? 0) + 1; });
    monitor(f, 'Fixed mounts', 'Cameras on fixed mounts, by kind (low = wall/corner, roof = hung from roof structure).', () => Object.entries(kinds).map(([k, n]) => `${n} ${human(k)}`).join(', ') || '–');
    monitor(f, 'Crane', 'Crane bridge x assumed when coverage was computed. The crane is a movable platform option (D4); no cameras ride it in this layout.', () => (D.layout?.cov?.crane_x_m != null ? `x ${D.layout.cov.crane_x_m} m, no cameras` : '–'));
  },
};
