import * as T from 'three';
import { depth, scan, sourceColor, selectedObject } from '../../scan.js';
import { on, state } from '../../state.js';

function cloud(group,view) {
  const data=scan.points?.data;
  if (!data?.length) return;
  const xyz=new Float32Array(data.length/5*3), rgb=new Float32Array(xyz.length);
  const palette=new Map();
  for (let i=0,j=0;i<data.length;i+=5,j+=3) {
    xyz.set(data.subarray(i,i+3),j);
    const key=data[i+3]*65536+data[i+4];
    if (!palette.has(key)) palette.set(key,new T.Color(sourceColor(data[i+3],data[i+4])));
    palette.get(key).toArray(rgb,j);
  }
  const geo=new T.BufferGeometry();
  geo.setAttribute('position',new T.BufferAttribute(xyz,3));
  geo.setAttribute('color',new T.BufferAttribute(rgb,3));
  group.add(new T.Points(geo,new T.PointsMaterial({size:2,vertexColors:true,sizeAttenuation:false})));
  geo.computeBoundingSphere();
  view.focus(geo.boundingSphere.center.toArray(),geo.boundingSphere.radius*2);
}

function windowLines(w) {
  const ray=(a,e) => new T.Vector3(Math.cos(a)*Math.cos(e),Math.sin(a)*Math.cos(e),Math.sin(e)).multiplyScalar(28);
  const pts=[ray(w.az0,w.el0),ray(w.az0,w.el1),ray(w.az1,w.el1),ray(w.az1,w.el0)];
  return new T.BufferGeometry().setFromPoints(pts.flatMap((v,i)=>[new T.Vector3(),v,v,pts[(i+1)%4]]));
}

function station(group,pose,truth=false) {
  const obj=new T.Group();
  obj.applyMatrix4(new T.Matrix4().set(...pose.world_from_sensor.flat()));
  group.add(obj);
  const geo=truth ? new T.OctahedronGeometry(1.35) : new T.SphereGeometry(.18,10,6);
  const marker=new T.Mesh(geo,new T.MeshBasicMaterial({color:truth ? '#ff9325':'#08baff',wireframe:truth,depthTest:false}));
  obj.add(marker);
  if (truth) return;
  obj.userData.id=pose.sensor_id;
  for (const o of scan.report.observations) {
    if (o.sensor_id!==pose.sensor_id || !o.window || (pose.scan!=null && pose.scan!==o.scan)) continue;
    const mat=new T.LineBasicMaterial({color:'#18dcbc',transparent:true,opacity:.55,depthTest:false});
    obj.add(new T.LineSegments(windowLines(o.window),mat));
  }
}

function activeSensors() {
  const t=scan.report.summary.scan_time_s;
  let elapsed=scan.time-(t?.cameras ?? 0);
  for (const [i,seconds] of (t?.rounds ?? []).entries()) {
    if (elapsed<seconds) return {elapsed,sensors:scan.report.rounds[i]?.sensors ?? {}};
    elapsed-=seconds;
  }
  return {elapsed:-1,sensors:{}};
}

export function mountDepth(scene,view,render,grid) {
  const group=new T.Group();
  scene.add(group);
  function tick() {
    if (!group.children.length || state.stage==='Cloud') return; // nothing drawn: no poses shown
    const {elapsed,sensors}=activeSensors();
    for (const obj of group.children) {
      if (!obj.userData.id) continue;
      const sensor=sensors[obj.userData.id];
      const active=elapsed>=0 && elapsed<sensor?.instrument_s;
      const [marker,...lines]=obj.children;
      marker.material.color.set(active?'#1ce5aa':'#08baff');
      for (const line of lines) line.material.opacity=active && sensor.scans ? .95 : .22;
    }
    render();
  }
  function draw() {
    group.traverse(o=>{o.geometry?.dispose(); o.material?.dispose();});
    group.clear(); render();
    grid.visible=state.stage!=='Cloud';
    if (!depth() || !scan.report) return;
    // Only the dock's object: never leave another object's poses or sight lines in the hangar (UX-019).
    if (selectedObject()!==state.caseName) return;
    if (state.stage==='Cloud') return cloud(group,view);
    // Estimated capture poses (System's own localisation): off by default, View › Fleet › Estimated poses.
    if (!state.layers.poses) return;
    scan.report.poses.forEach(p=>station(group,p));
    if (state.stage==='Score' && state.showTruth!==false) {
      for (const m of Object.values(scan.truth?.private.station_poses ?? {})) station(group,{world_from_sensor:m},true);
    }
    tick();
  }
  on('stage',draw);
  let shown=null;
  on('view',()=>{ if (shown!==!!state.layers.poses) { shown=!!state.layers.poses; draw(); } });
  on('truth',draw); on('scan',draw); on('data',draw); on('timeline',tick); draw();
}
