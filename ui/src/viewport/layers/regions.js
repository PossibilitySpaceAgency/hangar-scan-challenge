// Reproduce the envelope/1 display ordering (26 adjacency, stable size rank).
// Never assign by bounding box: separate components may overlap in projection.
import * as THREE from 'three';
import { cellMesh } from './cells.js';

function neighbours(f, [,ny,nz], visit) {
  const z = f % nz, y = Math.floor(f / nz) % ny;
  for (let dx = -1; dx <= 1; dx++)
    for (let dy = Math.max(-y,-1); dy <= Math.min(ny-1-y,1); dy++)
      for (let dz = Math.max(-z,-1); dz <= Math.min(nz-1-z,1); dz++)
        visit(f + (dx * ny + dy) * nz + dz);
}

function components(env) {
  const left = env.arrays.cls.slice(), groups = [];
  for (let f = 0; f < left.length; f++) {
    if (left[f] !== 2) continue;
    const ids = [f];
    left[f] = 0;
    for (const cell of ids) neighbours(cell, env.meta.grid.shape, next => {
      if (left[next] === 2) { ids.push(next); left[next] = 0; }
    });
    groups.push(ids);
  }
  return groups.sort((a,b) => b.length - a.length);
}

export function highlight(group, env, region) {
  if (group.userData.selection === region) return;
  group.userData.selection = region;
  for (const mesh of group.children) {
    mesh.dispose?.(); mesh.geometry.dispose(); mesh.material.dispose();
  }
  group.clear();
  if (!region) return;
  env.groups ??= components(env);
  const ids = env.groups[region.id - 1];
  const lo = new THREE.Vector3(...region.bbox_min_m), hi = new THREE.Vector3(...region.bbox_max_m);
  group.add(new THREE.Box3Helper(new THREE.Box3(lo, hi), 0x00cfc8));
  if (ids?.length !== region.cells) return;
  const colors = new Float32Array(ids.length * 3);
  for (let i = 0; i < ids.length; i++) colors.set([0,0.9,0.78], 3*i);
  group.add(cellMesh(env.meta.grid, Uint32Array.from(ids), colors, 1, 1));
}
