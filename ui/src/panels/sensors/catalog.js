import { state, set } from '../../state.js';

function normalize(raw) {
  const values=Object.fromEntries(Object.entries(raw).filter(([,v])=>v?.grade));
  const rows=Object.fromEntries(Object.entries(raw).filter(([,v])=>Array.isArray(v) && v[0]?.grade));
  return {...raw,kind:'sensor',subtype:raw.modality,values,rows};
}

export function products(D, s=state) {
  const records=D.catalog?.products ?? [];
  const map=new Map(records.map(p=>[p.id,p]));
  const all=(D.catalog?.sensors?.sensor ?? []).map(p=>map.get(p.id) ?? normalize(p));
  const modality=s.modality ?? 'area-camera';
  const matches=all.filter(p=>p.subtype===modality);
  const list=matches.filter(p=>p.status!=='rejected');
  const selected=list.find(p=>p.id===s.chosen[modality]);
  const product=matches.find(p=>p.id===s.selProduct) ?? selected ?? list[0];
  return {all,modality,list,product,selected,rejected:matches.length-list.length,shortlist:s.shortlists[modality] ?? []};
}

export const opticsFor=(D,p)=>D.catalog?.optics?.optics?.filter(o=>o.product===p?.id) ?? [];
export function modeFor(D,p) {
  const modes=opticsFor(D,p);
  return modes.find(o=>o.id===state.modes[p.id]) ?? modes[0];
}

export function inspect(id) {
  set({selProduct:id,selCam:null,selCell:null,back:null},'data','select');
}

export function choose(p) {
  set({chosen:{...state.chosen,[p.subtype]:p.id}},'data','select');
}

export function toggle(p) {
  const ids=state.shortlists[p.subtype] ?? [];
  if (ids.length>=5 && !ids.includes(p.id)) return;
  const next=ids.includes(p.id)?ids.filter(id=>id!==p.id):[...ids,p.id];
  set({shortlists:{...state.shortlists,[p.subtype]:next}},'data','select');
}
