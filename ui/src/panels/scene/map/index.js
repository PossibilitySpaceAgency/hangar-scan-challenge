export default {
  controls(f, { state, bind, set, on }) {
    for (const [key, label, tip] of [
      ['structure', 'Structure', 'Show the map or the reference frame if the map is absent.'],
      ['volume', 'Grid bounds', 'Outline the grid including cells outside the search volume.'],
    ]) {
      const model = { ...state.layers };
      const b = bind(f, model, key, { label, tip }, value => set({ layers: { ...state.layers, [key]: value } }, 'view'));
      const off = on('view', () => b.element.isConnected ? (model[key] = state.layers[key], b.refresh()) : off());
    }
  },
};
