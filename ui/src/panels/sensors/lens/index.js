import { products,opticsFor,modeFor } from '../catalog.js';
import { picker } from '../controls.js';

export default {
  controls(f,{D,state,set}) {
    const {product:p}=products(D);
    if (!p?.subtype.includes('camera')) return;
    const options=opticsFor(D,p);
    const mode=modeFor(D,p);
    picker(f,'Lens and mode',options.length?options.map(o=>[o.id,o.mode ?? o.id]):[['none','Needs lens']],mode?.id ?? 'none',
      mode?.note ?? 'No matching optics in config/optics.toml.',
      id=>set({modes:{...state.modes,[p.id]:id}},'trade','select'));
  },
};
