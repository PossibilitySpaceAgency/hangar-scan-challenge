import { loadLayout, sweepsOf } from '../../../data.js';

export default {
  controls(f, { D, state, bind, monitor }) {
    const sweeps = sweepsOf(state.layout);
    bind(f, { sweep: state.sweep ?? '' }, 'sweep', {
      label: 'Coverage', options: { Parked: '', ...Object.fromEntries(sweeps.map(x => [x, x])) },
      tip: 'Preview empty-room coverage in Placement. This does not move the crane in Run.',
      off: !sweeps.length && 'this study has no crane sweeps',
    }, v => loadLayout(state.layout, v || null));
    const telemetry = D.meas?.meta?.crane_x_m;
    for (const [label, x] of [['Run X', D.layout?.inst?.crane_x_m], ['Background', telemetry?.background], ['Capture', telemetry?.capture]]) {
      monitor(f, label, 'Bridge X in metres. Background and capture are recorded telemetry for the loaded run.', () => x == null ? '—' : x + ' m');
    }
  },
};
