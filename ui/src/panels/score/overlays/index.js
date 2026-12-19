export default {
  controls(f, { D, state, monitor, bind, set, on }) {
    monitor(f, 'Case', 'Saved Judge result for the Sim selection.', () => state.caseName + '/' + state.placement);
    for (const [key, label, tip, off] of [
      ['envelope', 'Envelope', 'Draw the saved System classes.', !D.env && 'no envelope file'],
      ['ghost', 'File ghost', 'Raw mesh in its file frame. Do not infer registration from this overlay.', !D.index.objects.includes(state.caseName) && 'no matching preview mesh'],
    ]) {
      const model = { ...state.layers };
      const b = bind(f, model, key, { label, tip, off }, value => set({ layers: { ...state.layers, [key]: value } }, 'view'));
      const stop = on('view', () => b.element.isConnected ? (model[key] = state.layers[key], b.refresh()) : stop());
    }
  },
};
