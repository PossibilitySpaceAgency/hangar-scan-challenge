export default {
  controls(f, { D, state, bind, emit }) {
    if (!D.env) return;
    for (const [key, label, tip] of [
      ['candidate', 'Candidate', 'Cells with sufficient positive evidence.'],
      ['unresolved', 'Unresolved', 'Insufficient evidence. Further observation needed.'],
      ['ruled_out', 'Ruled out', 'Contradicted cells. This may draw over a million points.'],
    ]) bind(f, state.env, key, { label, tip }, () => {
      state.layers.envelope = true;
      emit('view');
    });
  },
};
