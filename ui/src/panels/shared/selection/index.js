import { installedCamera,hfov,vfov,gsdAt,n1,n2,n0,esc,note } from '../../../format.js';
import { human } from '../../../fields.js';
import { cellCentre } from '../../../viewport/layers/cells.js';
import { valueRow,calc,marker,chip,tier } from '../../../inspector/index.js';
import { activate,badge,fold } from '../../../inspector/groups.js';
import { usage,links } from '../../../inspector/usage.js';
import { shortName } from '../product/header.js';
import { renderProduct } from '../product/index.js';

const xyz=coords=>coords.map(n1).join(', ');
const artifact=(name)=>marker('Reported · '+name);
export function keyFacts(p) {
  const v=p.values;
  const facts=[v.resolution?.v?.split(' (')[0],v.fov_h_deg && v.fov_h_deg.v+'° horizontal',v.ifov_mrad && v.ifov_mrad.v+' mrad',
    v.range_max_m && v.range_max_m.v+' m',v.point_rate_hz && n0(v.point_rate_hz.v)+' Hz',v.payload_kg && v.payload_kg.v+' kg payload',
    v.battery_h && v.battery_h.v+' h',v.speed_max_mps && v.speed_max_mps.v+' m/s'].filter(Boolean).slice(0,3);
  return note(esc(facts.join(' · '))+(p.price?' · $'+n0(p.price.point_usd)+' ':' ')+tier(p.price));
}
function cell(b,i) {
  const a=b.arrays,g=b.cov.grid;
  const centre=cellCentre(g,i);
  const source=artifact('Coverage grid');
  const gsd=a.gsd_mm?.[i];
  return '<div class="crumb">Selection · search cell</div><h2>Search cell <code>'+i+'</code></h2>'+fold('Specifications',
    valueRow('Centre XYZ',xyz(centre),'m',calc('Grid origin + (index + ½) × pitch'))+valueRow('Pitch',g.pitch_m,'m',source),true,'cell')+
    fold('Performance here',valueRow('Views',a.views?.[i],'',source)+valueRow('Required',b.cov.min_views_required,'',source)+
    valueRow('Best GSD',Number.isFinite(gsd)?n2(gsd):'Unseen','mm',source)+
    valueRow('Two views ≥ 60°',a.sep60?.[i]?'Yes':'No','',source),true,'cell');
}

function installed(c,p,mode) {
  const k=c.intrinsics;
  const pitch=p?.values.pixel_pitch_um;
  const source=marker('Derived · Installation pinhole. '+(mode?.note ?? 'Installed intrinsics'),'derived');
  return valueRow('Resolution',k.width_px+' × '+k.height_px,'px',source)+
    valueRow('Focal length',n2(1000*k.focal_m),'mm',source)+
    valueRow('Pixel pitch',k.pixel_pitch_m*1e6,'µm',pitch && Math.abs(pitch.v-k.pixel_pitch_m*1e6)<1e-6?chip(pitch,p):artifact('Installation'))+
    valueRow('FOV H × V',n1(hfov(k))+' × '+n1(vfov(k)),'°',calc('Sum of edge angles from principal point, pixel pitch and focal length'))+
    [20,50,100].map(m=>valueRow('Sampling at '+m+' m',n2(gsdAt(k,m)),'mm/px',calc('Range × pixel pitch ÷ focal length'))).join('');
}

function integration(c,b) {
  const mount=c.mount ?? {};
  const m=b.mounts?.find?.(x=>x.camera===c.id) ?? mount.check;
  const source=artifact('Installation');
  return valueRow('Position XYZ',xyz(c.pose.position),'m',source)+
    (mount.aim?valueRow('Aim XYZ',xyz(mount.aim),'m',source):'')+
    (m?valueRow('Nearest structure',human(m.nearest_part),'',artifact('Mount check'))+
      valueRow('Clearance',m.distance_to_structure_m,'m',artifact('Mount check'))+
      (m.flags ?? []).map(f=>'<p class="warn">'+esc(human(f))+'</p>').join(''):note('No mount check in this design study.'));
}
function performance(c,b) {
  const pc=b.cov?.per_camera?.find(x=>x.id===c.id);
  let result=pc?valueRow('Cells seen',n0(pc.cells_seen),'of '+n0(b.cov.denominator_cells),artifact('Coverage')):'';
  const stats=b.evaluation?.painted?.stats;
  if (stats) {
    result+=valueRow('Painted area',stats.per_camera_m2[c.id],'m²',artifact('Painted surfaces'));
    const shared=Object.entries(stats.overlap_area_m2).reduce((s,[k,v])=>s+(+k>=2?v:0),0);
    result+=note('Whole installation')+valueRow('Overlap ≥ 2 views',n1(100*shared/stats.area_m2),'%',calc('Area seen by two or more cameras ÷ interior area × 100'))+
      valueRow('Floor ≥ 2 roof views',stats.floor_roof_views_ge2_pct,'%',artifact('Painted surfaces'));
  }
  const lost=b.evaluation?.occlusion?.whole_volume.views_lost_to_hangar;
  if (lost!=null) result+=valueRow('Layout views lost',lost,'',artifact('Hangar occlusion'));
  return result || note('No camera coverage in this design study.');
}
const isFixture=(c,b)=>c.product_id?.startsWith('assumed:') || b.cov?.synthetic;
function camera(el,c,{D,set,state}) {
  const mode=D.catalog.optics?.optics?.find(o=>o.id===c.product_id);
  const fixture=isFixture(c,D.layout);
  const p=fixture ? null : D.catalog.products.find(x=>x.id===(mode?.product ?? c.product_id));
  const link=title=>'<button class="camera-product product-link" data-help="Open the catalogue product">'+esc(title)+' ›</button>';
  const warning=fixture?'<p class="warn">Synthetic fixture. Not a commercial sensor.</p>':'<p class="fail">Not in the catalogue</p>';
  const summary=p?fold('Product summary',keyFacts(p)+link('Full product card'),false):'';
  const lines=p?links(usage(p.id)):'';
  el.insertAdjacentHTML('beforeend','<div class="crumb">Selection · camera</div><h2>'+esc(installedCamera(c,D.catalog).mount)+'</h2>'+
    '<div class="badges">'+(p?link(shortName(p)):'')+cameraTags(mode,c)+'</div>'+(p?'':warning)+
    fold('Specifications',installed(c,p,mode)+summary,false,'camera')+
    fold('Performance here',performance(c,D.layout),true,'camera')+
    fold('Cost and sourcing',lines,true,'camera')+
    fold('Integration',integration(c,D.layout),false,'camera'));
  for (const button of el.querySelectorAll('.camera-product')) button.onclick=()=>set({selProduct:p.id,back:{camera:state.selCam}},'select');
}

function cameraTags(mode,c) {
  return (mode?.mode?'<span tabindex="0" data-help="'+esc(mode.note)+'">'+badge(mode.mode ?? mode.id)+'</span>':'')+badge(human(c.mount?.kind ?? 'No mount'));
}

export default {
  results(el,ctx) {
    const {state,D,set}=ctx,b=D.layout;
    const c=b?.inst?.cameras[state.selCam];
    if (c && state.back?.camera===state.selCam) {
      el.insertAdjacentHTML('beforeend','<button class="vb flat" data-help="Return to the camera">‹ '+esc(installedCamera(c,D.catalog).mount)+'</button>');
      el.querySelector('button').onclick=()=>set({back:null,selProduct:null},'select');
      const product=D.catalog.products.find(p=>p.id===state.selProduct);
      if (product) renderProduct(el,product);
      else el.insertAdjacentHTML('beforeend','<div class="banner bad">Not in the catalogue.</div>');
    } else if (c) camera(el,c,ctx);
    else if (state.selCell!=null && b?.arrays) el.insertAdjacentHTML('beforeend',cell(b,state.selCell));
    else if (state.stage!=='Placement') { el.hidden=true; return; }
    else el.insertAdjacentHTML('beforeend','<div class="crumb">Selection</div>Click a camera or a coverage cell.');
    activate(el);
  },
};
