import { D } from '../../../data.js';
import { esc } from '../../../format.js';
import './style.css';

function select(el,label,options,value,help,change) {
  const row=document.createElement('label');
  row.className='study-field';
  row.dataset.help=help;
  row.innerHTML='<span>'+esc(label)+'</span><select aria-label="'+esc(label)+'">'+options.map(([k,v])=>'<option value="'+esc(k)+'">'+esc(v)+'</option>').join('')+'</select>';
  const input=row.querySelector('select');
  input.value=String(value ?? '');
  input.dataset.help=help;
  input.onchange=()=>change(input.value);
  el.append(row);
}

function overlapControls(el,s,write) {
  const label=document.createElement('label');
  label.className='study-field';
  label.dataset.help='Count views facing upward instead of the least observed probe normal.';
  label.innerHTML='<span>Up-facing probes</span><input type="checkbox" data-help="Count views facing upward">';
  const input=label.querySelector('input');
  input.checked=!!s.up;
  input.onchange=()=>write({up:input.checked});
  el.append(label);
  select(el,'Slice',[['all','Full volume'],['worst','Lowest mean horizontal slice']],s.slice ?? 'all',
    'The lowest slice minimizes mean view count over nonempty horizontal grid layers.',slice=>write({slice}));
}

function cameraIds(d) {
  return d?.multiview?.cameras ?? D.exposure?.cameras ?? [];
}

function choices(d) {
  const base=[],paint=d.paintedArrays;
  if(d.multiview) {
    if(paint?.points?.length && paint.views?.length && paint.mask?.length)
      base.push(['painted','Painted surfaces'],['camera','One camera']);
    base.push(['overlap','Worst probe'],['occlusion','Hangar occlusion']);
  }
  if(D.exposure) base.push(['model','Model · truth'],['modelCamera','One camera on model · truth'],['hidden','Hangar-hidden model · truth']);
  return base;
}

function availability(host,d) {
  if(!d?.multiview && !D.exposure) host.insertAdjacentHTML('beforeend','<p class="note">No coverage study or object exposure for this selection.</p>');
  if(D.exposureError) {
    const warning=document.createElement('p');
    warning.className='note warn';warning.textContent='Object exposure unavailable · '+D.exposureError;
    host.append(warning);
  }
}

function modeControls(el,mode,d,s,state,set,write) {
  if(mode==='camera' || mode==='modelCamera') select(el,'Camera',cameraIds(d).map((id,i)=>[i,id]),state.selCam ?? 0,
    'Show samples painted by this camera.',v=>set({selCam:Number(v),selCell:null},'select','view','stage'));
  if(mode==='overlap') overlapControls(el,s,write);
  if(mode==='occlusion' && d?.multiview) select(el,'Blocking part',[['','All parts'],...d.multiview.parts.map((p,i)=>[i,p.replaceAll('_',' ')])],
    s.part ?? '','Filter cells by the part blocking the most cameras.',part=>write({part}));
}

function ensureMode(options,s,mode,set) {
  if(options.some(([id])=>id===mode)) return true;
  set({study:{...s,mode:options[0][0]}},'stage','view','select');
  return false;
}

export default {
  controls(host,{state,set}) {
    const d=D.study ?? {},s=state.study ?? {},mode=s.mode ?? 'painted';
    availability(host,d);
    const options=choices(d);
    if(!options.length) return;
    if(d.multiview && options[0][0]==='overlap')
      host.insertAdjacentHTML('beforeend','<p class="note">Painted surface samples unavailable for this layout.</p>');
    if(!ensureMode(options,s,mode,set)) return;
    const write=patch=>set({study:{...s,...patch},...(patch.mode?{selCam:['camera','modelCamera'].includes(patch.mode)?0:null,selCell:null}:{})},'stage','view','select');
    const el=document.createElement('div');
    el.className='study-controls';host.append(el);
    select(el,'Colour by',options,
      mode,'Choose the coverage study displayed in the canvas.',mode=>write({mode}));
    modeControls(el,mode,d,s,state,set,write);
    const names=D.index?.layouts?.filter(l=>l.evaluations?.includes('multiview') && l.name!==state.layout) ?? [];
    select(el,'Compare with',[['','No comparison'],...names.map(l=>[l.name,l.name])],s.compare ?? '',
      'Compare the active layout with a second study.',compare=>write({compare}));
  }
};
