import { slider } from '../controls.js';
import { fold } from '../../../inspector/groups.js';
export default {
  controls(f,{state,set}) {
    f.insertAdjacentHTML('beforeend',fold('Weights','<div class="weight-inputs"></div>',false));
    for (const [name,value] of Object.entries(state.weights)) slider(f.querySelector('.weight-inputs'),name,value,0,10,
      'Relative importance in the comparison score. Zero excludes this criterion.',
      n=>set({weights:{...state.weights,[name]:n}},'trade'));
  },
};
