// Keep design studies and evaluation truth separate from the installation and job inputs.
import { getArray,getJSON,scoped } from './api.js';
import { on,state,emit } from './state.js';
import { D } from './data.js';

async function arrays(url,meta,keys,run) {
  const pairs=await Promise.all(keys.filter(k=>meta?.arrays?.[k]).map(async k=>{
    const raw=await getArray(scoped(url+'/'+k+'.bin',run));
    return [k,raw?.data];
  }));
  return Object.fromEntries(pairs);
}
async function design(layout) {
  const names=D.index.layouts.find(l=>l.name===layout)?.evaluations ?? [];
  const study={};
  await Promise.all(names.map(async name=>{
    const url='/api/'+name+'/'+layout;
    const meta=await getJSON(url);
    study[name]=meta;
    study[name+'Arrays']=await arrays(url,meta,Object.keys(meta?.arrays ?? {}).filter(k=>!['normals','area_m2'].includes(k)));
  }));
  return study;
}
async function exposure() {
  const pose=D.pose;
  if (!pose?.exposure) return {};
  const url='/api/exposure/'+state.caseName+'/'+state.placement;
  const meta=await getJSON(scoped(url,pose.run_id));
  if (!meta?.stats) return {exposureError:'Run the selected case to generate exposure.'};
  if (meta.stats.installation!==state.layout)
    return {exposureError:'Saved for '+meta.stats.installation+'. Run again with the active layout.'};
  if (state.stage==='Envelope' && D.env?.meta.installation!==meta.stats.installation)
    return {exposureError:'The saved envelope and model have different installations.'};
  const data=await arrays(url,meta,['points','views','mask','mask_without_hangar'],pose.run_id);
  if (!data.points || !data.views) return {exposureError:'Missing surface sample arrays. Run again.'};
  return {exposure:{...meta,...data}};
}
function applyStudy(study,result) {
  Object.assign(D,{study},result);
  const model=!!D.exposure;
  if (state.stage==='Coverage') {
    const known=['painted','camera','overlap','occlusion',...(model?['model','modelCamera','hidden']:[])];
    state.study={...state.study,mode:known.includes(state.study.mode)?state.study.mode:'painted',compare:null};
  }
  emit('data','view');
}

export function mountStudies() {
  let key='',generation=0;
  const load=async()=>{
    const next=[state.stage,state.layout,state.sweep,state.caseName,state.placement,D.runVersion].join('/');
    if (next===key) return;
    key=next;
    const seq=++generation;
    Object.assign(D,{study:null,exposure:null,exposureError:null});
    if (!D.index || !['Coverage','Envelope'].includes(state.stage)) return;
    if (state.sweep) {
      D.exposureError='Choose the parked crane for the saved study.';
      return;
    }
    const [study,result]=await Promise.all([state.stage==='Coverage'?design(state.layout):null,exposure()]);
    if (seq===generation) applyStudy(study,result);
  };
  on('stage',load);
  on('data',load);
  load();
}
