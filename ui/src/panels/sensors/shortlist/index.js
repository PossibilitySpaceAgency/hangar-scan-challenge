import { products, inspect } from '../catalog.js';
import { human } from '../../../fields.js';
import { picker,slider } from '../controls.js';

export default {
  controls(f,{D,state,set}) {
    const {all,modality,list,product,rejected}=products(D);
    if (!all.length) { f.textContent='No catalogue records. Check config/sensors.toml.'; return; }
    picker(f,'Modality',[...new Set(all.map(p=>p.subtype))].map(id=>[id,human(id)]),modality,'Compare products using the same sensing method.',
      v=>set({modality:v,selProduct:null,selCam:null,selCell:null,back:null},'data','select'));
    if (!list.length) picker(f,'Product',[['none','No candidates for '+human(modality)]],'none',rejected+' rejected. No eligible products.',()=>{});
    slider(f,'Range (m)',state.range,1,110,'Distance at which resolution is compared. Focus and maximum range are not checked.',range=>set({range},'trade','select'));
    if (product?.status==='rejected' && list.length) {
      const button=document.createElement('button');
      button.className='vb flat'; button.textContent='Return to candidates';
      button.dataset.help='Inspect the first eligible model.';
      button.onclick=()=>inspect(list[0].id); f.append(button);
    }
  },
};
