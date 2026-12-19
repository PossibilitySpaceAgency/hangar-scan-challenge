export default {
  controls(f, { D, state, bind, monitor, set }) {
    const cams = D.meas?.cameras ?? [];
    const method = D.env?.meta.method;
    if (cams.length) bind(f, { camera: cams.includes(state.mask) ? state.mask : cams[0] }, 'camera', {
      label: 'Change mask', options: Object.fromEntries(cams.map(c => [c,c])), tip: 'Measured image shown in Results. Grey means no data.',
    }, mask => set({ mask }, 'select'));
    monitor(f, 'Method', 'System algorithm saved with the envelope.', () => method?.name ?? 'Run a case');
    if (!method?.params) return;
    monitor(f, 'Min support', 'Required number of supporting views.', () => method.params.min_support);
    monitor(f, 'Rule out at', 'Contradicting views needed to rule out a cell.', () => method.params.min_contradictions);
  },
};
