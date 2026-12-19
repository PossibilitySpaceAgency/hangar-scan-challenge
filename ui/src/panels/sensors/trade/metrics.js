import { modeFor } from '../catalog.js';

function sampling(D,p,range) {
  const v=p.values;
  if (p.subtype.includes('camera')) {
    const mode=modeFor(D,p);
    if (!mode) return null;
    const angle=mode.focal_mm ? v.pixel_pitch_um?.v / mode.focal_mm.v : v.ifov_mrad?.v;
    return angle*range;
  }
  const step=v.ang_res_h_deg?.v ?? v.ang_res_v_deg?.v;
  if (step) return step*Math.PI/180*1000*range;
  return p.rows.setting?.[0]?.spacing_mm_at_10m*range/10;
}

function measures(D,p,range) {
  const v=p.values;
  const interval=v.frame_rate_hz?.v ? 1/v.frame_rate_hz.v : v.capture_s?.v ?? p.rows.setting?.[0]?.full_dome_s;
  return {p, Price:p.price?.point_usd, Sampling:sampling(D,p,range), Time:interval,
    Field:v.fov_h_deg?.v*v.fov_v_deg?.v};
}

export function rank(D,list,{range,weights}) {
  const rows=list.map(p=>measures(D,p,range));
  const criteria=Object.keys(weights).filter(k=>weights[k] && rows.some(r=>r[k]>0));
  const total=criteria.reduce((n,k)=>n+weights[k],0);
  for (const r of rows) r.score=total ? 0 : null;
  for (const key of criteria) {
    const values=rows.map(r=>r[key]).filter(v=>v>0);
    for (const r of rows) {
      if (!(r[key]>0)) continue;
      const share=key==='Field'?r[key]/Math.max(...values):Math.min(...values)/r[key];
      r.score+=100*weights[key]*share/total;
    }
  }
  return rows.sort((a,b)=>b.score-a.score);
}
