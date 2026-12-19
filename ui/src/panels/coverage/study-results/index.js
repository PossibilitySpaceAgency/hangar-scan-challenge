import { getJSON } from '../../../api.js';
import { esc,n0,note } from '../../../format.js';

const label=k=>esc(k.replaceAll('_',' '));
const percent=v=>v==null?'–':v.toFixed(2)+' %';
const row=(a,b)=>'<tr><td>'+a+'</td><td>'+b+'</td></tr>';
const table=(head,rows)=>'<table><thead><tr><th>'+head[0]+'</th><th>'+head[1]+'</th></tr></thead><tbody>'+rows.join('')+'</tbody></table>';
const metricKeys=[
  ['Volume ≥ 1 view','multiview','stats','volume_ge1_pct'],['Volume ≥ 3 views','multiview','stats','volume_ge3_pct'],
  ['Probes ≥ 1 view','multiview','stats','probe_ge1_pct'],['Probes ≥ 2 views','multiview','stats','probe_ge2_pct'],
  ['Probes ≥ 3 views','multiview','stats','probe_ge3_pct'],['Up ≥ 2 views','multiview','stats','up_ge2_pct'],
  ['Up ≥ 2 below 12 m','multiview','stats','up_ge2_z_le_12m_pct'],
  ['Floor ≥ 2 roof views','painted','stats','floor_roof_views_ge2_pct'],
  ['Hidden by hangar','occlusion','whole_volume','hidden_by_hangar_pct'],
  ['Below 3 due to hangar','occlusion','whole_volume','below_3_views_because_of_hangar_pct']
];
function measures(d) {
  return metricKeys.map(([label,report,section,key])=>[label,d?.[report]?.[section]?.[key]]);
}

function cameraReport(m,p,index) {
  const id=m.cameras[index];
  return table(['Camera','Painted area'],[row(label(id ?? 'Unknown'),p?.stats?.per_camera_m2?.[id]!=null?n0(p.stats.per_camera_m2[id])+' m²':'–')])+
    note('Interior map samples painted by this camera. Two-sided surface estimate.');
}
function paintedReport(p) {
  return table(['Views','Surface area'],Object.entries(p.stats.overlap_area_m2 ?? {}).map(([k,v])=>row(esc(k),n0(v)+' m²')))+
    table(['Part','≥ 2 views'],Object.entries(p.stats.parts ?? {}).map(([k,v])=>row(label(k),percent(v.ge2_pct))))+
    note('Interior map surface · '+n0(p.stats.area_m2)+' m² · two-sided samples.');
}
function occlusionReport(o) {
  return table(['Cell class','Share'],[row('Seen',percent(o.seen_pct)),row('Hidden by hangar',percent(o.hidden_by_hangar_pct)),row('Out of frame',percent(o.out_of_frame_pct))])+
    '<h4>Blockers by part</h4><table><thead><tr><th>Part</th><th>Hidden</th><th>Below 3</th></tr></thead><tbody>'+
    Object.entries(o.by_part ?? {}).map(([k,v])=>'<tr><td>'+label(k)+'</td><td>'+n0(v.cells_hidden)+'</td><td>'+n0(v.cells_below_3_views)+'</td></tr>').join('')+'</tbody></table>'+
    note(n0(o.cells)+' search cells. Part counts can overlap for below-three views.');
}
function report(d,s,state) {
  const m=d.multiview,p=d.painted,o=d.occlusion?.whole_volume;
  switch(s.mode ?? 'painted') {
    case 'camera': return cameraReport(m,p,state.selCam ?? 0);
    case 'painted': if(p?.stats) return paintedReport(p); break;
    case 'occlusion': if(o) return occlusionReport(o); break;
  }
  return table(['Measure','Share'],measures(d).map(([k,v])=>row(k,percent(v))))+
    note(n0(m.stats.cells)+' search cells × '+m.normal_names.length+' probe normals · '+m.max_incidence_deg+'° incidence limit. Empty hangar; probes ignore object self-occlusion.');
}

export default {
  results(el,{D,state}) {
    const d=D.study,s=state.study ?? {};
    const modelMode=['model','modelCamera','hidden'].includes(s.mode);
    if (modelMode && !s.compare) {el.hidden=true;return;}
    if(!modelMode && !d?.multiview) {el.insertAdjacentHTML('beforeend',note('No multi-view study for this layout.'));return;}
    const m=d?.multiview;
    if(!modelMode) el.insertAdjacentHTML('beforeend','<h3>'+esc(m.installation)+'</h3>'+report(d,s,state));
    if(!s.compare || !m) return;
    const target=document.createElement('section');
    el.append(target);
    target.innerHTML=note('Loading comparison…');
    Promise.all(['multiview','painted','occlusion'].map(k=>getJSON('/api/'+k+'/'+encodeURIComponent(s.compare)))).then(([multiview,painted,occlusion])=>{
      if(!target.isConnected) return;
      if(!multiview) {target.innerHTML=note('Comparison study unavailable.');return;}
      const a=measures(d),b=measures({multiview,painted,occlusion});
      const delta=(x,y)=>x==null || y==null?'–':(y-x>=0?'+':'')+(y-x).toFixed(2)+' pp';
      target.innerHTML='<h4>Layout comparison</h4><table><thead><tr><th>Measure</th><th>'+esc(m.installation)+'</th><th>'+esc(s.compare)+'</th><th>Δ</th></tr></thead><tbody>'+
        a.map(([k,v],i)=>'<tr><td>'+k+'</td><td>'+percent(v)+'</td><td>'+percent(b[i][1])+'</td><td>'+delta(v,b[i][1])+'</td></tr>').join('')+'</tbody></table>'+
        note('Delta is comparison minus active layout, in percentage points. Check grid and study assumptions before comparing.');
    });
  }
};
