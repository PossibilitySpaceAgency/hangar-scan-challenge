import { suite, caseLabel, caseOptions } from '../suite.js';
import { loadCase } from '../../../data.js';

export default {
  summary: ({ state }) => caseLabel(state.caseName),
  controls(f, { state, D, bind, monitor }) {
    const options = caseOptions(D.index.cases);
    const current = state.caseName?.startsWith('fault-') ? suite?.fault.find(x => 'fault-' + x.id === state.caseName)?.case : state.caseName;
    if (!options.size) return monitor(f, 'Object', 'No case definitions or saved results.', () => 'Unavailable');
    bind(f, { id: current ?? '' }, 'id', { label: 'Case', options: Object.fromEntries([...options].map(([id,label]) => [label,id])),
      tip: 'Load a saved case or choose the first public placement for a new run.' }, id => {
      const p = suite?.case.find(c => c.id === id)?.placements.find(q => !q.held_out)?.name ??
        D.index.cases.find(c => c.case === id)?.placements[0]?.placement;
      loadCase(id, p);
    });
  },
};
