import { scan } from '../../../scan.js';

export default {
  controls(f, { bind, monitor, state, set }) {
    monitor(f, 'Saved run', 'Select a run in Input.', () => scan.id ?? 'No saved scan');
    if (state.stage === 'Score') bind(f, { truth:state.showTruth ?? true }, 'truth', {
      label:'True poses', tip:'Orange markers show offline simulator truth for this run.'
    }, truth => set({ showTruth:truth }, 'truth'));
  },
}
