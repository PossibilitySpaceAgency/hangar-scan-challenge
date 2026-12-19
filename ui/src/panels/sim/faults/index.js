import { suite } from '../suite.js';
import { loadCase } from '../../../data.js';

export default {
  controls(f, { state, D, bind, monitor }) {
    const faults = suite?.fault ?? [];
    const active = faults.find(x => 'fault-' + x.id === state.caseName);
    const saved = faults.filter(x => D.index.cases.some(c => c.case === 'fault-' + x.id && c.placements.some(p => p.placement === x.placement)));
    bind(f, { id: active?.id ?? '' }, 'id', {
      label: 'Replay', options: { Baseline: '', ...Object.fromEntries(saved.map(x => [x.id, x.id])) },
      tip: 'Load saved fault measurements and scores. Run accepts baseline cases only.',
      off: !saved.length && 'no saved faults. Generate them with the CLI --faults option',
    }, id => {
      const fault = saved.find(x => x.id === id);
      if (fault) loadCase('fault-' + id, fault.placement);
      else if (active) loadCase(active.case, active.placement);
    });
    for (const fault of faults) monitor(f, fault.id, 'Configured fault and target case. Only saved results can be replayed.', () => fault.case + '/' + fault.placement);
  },
};
