import * as THREE from 'three';
import { cellMesh } from './cells.js';

function palette() {
  const css=getComputedStyle(document.documentElement);
  const color=name=>new THREE.Color(css.getPropertyValue('--'+name).trim());
  const good=color('good'), panel=color('panel'), bad=color('bad');
  const pale=good.clone().lerp(new THREE.Color('white'),0.64);
  return {
    ramp:[panel.clone().lerp(bad,0.55),...[0.3,0.48,0.65,0.82,1].map(t=>pale.clone().lerp(good.clone().multiplyScalar(0.4),t))].map(c=>c.toArray()),
    classes:['good','warn','violet'].map(k=>color(k).toArray()),
    lost:[1,2,3,4,5].map(n=>panel.clone().lerp(color('warn'),0.35+0.13*n).toArray()),
    hidden:bad.toArray()
  };
}

function painted(group,A,mode,camera,colors) {
  if(!A?.points || !A.mask || !A.views) return;
  const xyz=[],rgb=[];
  for(let i=0;i<A.views.length;i++) {
    if(mode==='camera' && !(A.mask[i] & (1<<camera))) continue;
    xyz.push(A.points[3*i],A.points[3*i+1],A.points[3*i+2]);
    rgb.push(...colors.ramp[mode==='camera'?4:Math.min(5,A.views[i])]);
  }
  if(!xyz.length) return;
  const geo=new THREE.BufferGeometry();
  geo.setAttribute('position',new THREE.Float32BufferAttribute(xyz,3));
  geo.setAttribute('color',new THREE.Float32BufferAttribute(rgb,3));
  group.add(new THREE.Points(geo,new THREE.PointsMaterial({size:0.45,vertexColors:true,sizeAttenuation:true})));
}

function worstSlice(g,A,views) {
  const [nx,ny,nz]=g.shape;
  let worst=0,min=Infinity;
  for(let k=0;k<nz;k++) {
    let sum=0,n=0;
    for(let i=0;i<nx;i++) for(let j=0;j<ny;j++) {
      const f=(i*ny+j)*nz+k;
      if(A.cell_class[f]<0) continue;
      sum+=views[f]; n++;
    }
    if(n && sum/n<min) {min=sum/n;worst=k;}
  }
  return worst;
}

function included(f,A,s,mode,worst,nz) {
  if(A.cell_class[f]<0 || (worst!=null && f%nz!==worst)) return false;
  if(mode!=='occlusion') return true;
  if(s.part!=null && s.part!=='') return A.main_blocker?.[f]===Number(s.part);
  return A.cell_class[f]>0 || A.lost_views?.[f]>0; // only cells the hangar costs views
}

const occColor=(A,f,colors)=>A.cell_class[f]===1?colors.hidden:A.cell_class[f]===2?colors.classes[2]:colors.lost[Math.min(4,Math.max(0,(A.lost_views?.[f]??1)-1))];

// Per cell: how many of the 14 probe directions two or more cameras see, scaled to the 0–5 ramp.
function covered(A) {
  if (A.covered) return A.covered;
  const pv=A.probe_views, n=A.cell_class.length, out=new Uint8Array(n);
  if (!pv) return A.min_probe_views;
  for (let f=0;f<n;f++) { let c=0; for (let d=0;d<14;d++) if (pv[d*n+f]>=2) c++; out[f]=Math.round(c*5/14); }
  return (A.covered=out);
}

function cells(group,g,A,s,mode,colors) {
  const [nx,ny,nz]=g.shape;
  const views=s.up?A.up_views:covered(A);
  if(!views || !A.cell_class) return;
  const worst=mode==='overlap' && s.slice==='worst'?worstSlice(g,A,views):null;
  const indices=[],rgb=[];
  for(let f=0;f<nx*ny*nz;f++) {
    if(!included(f,A,s,mode,worst,nz)) continue;
    indices.push(f);
    rgb.push(...(mode==='occlusion'?occColor(A,f,colors):colors.ramp[Math.min(5,views[f])]));
  }
  if(indices.length) group.add(cellMesh(g,Uint32Array.from(indices),rgb,0.8,0.85));
}

function clear(group) {
  group.traverse(obj=>{
    obj.geometry?.dispose();
    if(obj.material) obj.material.dispose();
  });
  group.clear();
}

export function legend(mode='painted',up=false) {
  if(['model','modelCamera','hidden'].includes(mode)) return '';
  const colors=palette();
  const swatch=(rgb,label)=>'<span><i style="background:'+new THREE.Color().fromArray(rgb).getStyle()+'"></i>'+label+'</span>';
  if(mode==='occlusion') return [swatch(colors.hidden,'Hidden by hangar'),swatch(colors.classes[2],'Out of frame'),...colors.lost.map((c,i)=>swatch(c,(i===4?'5+':i+1)+' view'+(i?'s':'')+' lost'))].join(' ');
  if(mode==='camera') return swatch(colors.ramp[4],'Selected camera paints surface');
  if(mode==='overlap' && !up) return colors.ramp.map((rgb,i)=>swatch(rgb,Math.round(i*14/5)+'/14')).join(' ')+' <span>directions seen by ≥ 2 cameras</span>';
  return colors.ramp.map((rgb,i)=>swatch(rgb,i===5?'5+ views':i===1?'1 view':i+' views')).join(' ');
}

const modelMode=mode=>['model','modelCamera','hidden'].includes(mode);

export function update(group,S,D) {
  clear(group);
  const s=S.study,d=D.study;
  group.visible=S.layers.coverage && S.stage==='Coverage' && !!d && !modelMode(s.mode);
  if(!group.visible) return;
  const mode=s.mode ?? 'painted';
  const colors=palette();
  if(mode==='painted' || mode==='camera') {
    painted(group,d.paintedArrays,mode,S.selCam ?? 0,colors);
    return;
  }
  const grid=d.multiview?.grid;
  if(grid && d.multiviewArrays) cells(group,grid,d.multiviewArrays,s,mode,colors);
}
