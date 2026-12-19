// Local evaluation overlay. No geometry, pose or bounds feed back into a job or installation.
import * as THREE from 'three';
import { STLLoader } from 'three/examples/jsm/loaders/STLLoader.js';
import { suite } from '../../panels/sim/suite.js';

const geos = new Map();
export const info = { label: '' };
const material = new THREE.MeshLambertMaterial({
  color: '#00afac', emissive: '#003b42', transparent: true, side: THREE.DoubleSide,
});
material.forceSinglePass = true;

export function placement(S, D) {
  if (!D.index?.objects.includes(S.caseName)) return null;
  return suite?.case.find(c => c.id === S.caseName)?.placements.find(p => p.name === S.placement);
}

function geometry(name) {
  if (!geos.has(name)) {
    const load = fetch('/api/object/' + encodeURIComponent(name) + '.stl').then(async r => {
      if (!r.ok) throw new Error(r.statusText);
      return new STLLoader().parse(await r.arrayBuffer());
    }).catch(() => { geos.delete(name); return null; });
    geos.set(name, load);
  }
  return geos.get(name);
}

export async function update(group, S, D) {
  const pose = placement(S, D), name = S.caseName;
  const through = !!S.layers.envelope; // see the object through envelope voxels; otherwise robots may pass in front
  const key = [name, S.placement, S.layers.ghost, through].join('/');
  if (group.userData.key === key) return;
  group.userData.key = key;
  group.visible = false;
  group.clear();
  info.label = '';
  if (!S.layers.ghost || !pose) return;
  info.label = 'Loading object…';
  const geo = await geometry(name);
  if (group.userData.key !== key) return;
  if (!geo) {
    info.label = 'Mesh unavailable · toggle Object to retry';
    return;
  }
  const mesh = placedMesh(geo, pose);
  // With envelope voxels on, draw through them, retaining the mesh's own depth.
  if (through) {
    mesh.renderOrder = 100;
    mesh.onBeforeRender = renderer => renderer.clearDepth();
  }
  group.add(mesh);
  group.visible = true;
  info.label = '';
}

// Display-only camera framing also works with the object layer switched off.
export async function framingMesh(S, D) {
  const pose = placement(S, D);
  const geo = pose && await geometry(S.caseName);
  return geo && placedMesh(geo, pose);
}

function placedMesh(geo, pose) {
  const mesh = new THREE.Mesh(geo, material);
  mesh.rotation.z = THREE.MathUtils.degToRad(pose.yaw ?? 0);
  mesh.position.set(pose.x ?? 0, pose.y ?? 0, 0);
  return mesh;
}
