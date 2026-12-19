import * as THREE from 'three';
import { hex } from '../colors.js';
import { cellCentre, cellMesh } from './cells.js';
import { scanEnv } from '../../scan.js';

export const ENV_COLORS = { 1: '#4a5a6e', 2: '#c678dd', 3: '#d9a441' };
export const info = { shown: 0 };

function reset(group, env) {
  for (const mesh of group.children) {
    mesh.geometry.dispose();
    mesh.material.dispose();
    mesh.dispose?.();
  }
  group.clear();
  group.userData.env = env;
}

export function update(group, S, D) {
  const env = scanEnv(S) ?? D.env; // the selected scan's own envelope in depth stages (UX-029)
  group.visible = S.layers.envelope && !!env?.arrays.cls;
  if (group.userData.env !== env) reset(group, env);
  info.shown = 0;
  if (!group.visible) return;
  const grid = env.meta.grid;
  for (const [k, key] of [[1, 'ruled_out'], [2, 'candidate'], [3, 'unresolved']]) {
    let mesh = group.getObjectByName(key);
    if (mesh) mesh.visible = S.env[key];
    if (!S.env[key]) continue;
    if (!mesh) {
      const ids = [], rgb = hex(ENV_COLORS[k]), buffer = [];
      env.arrays.cls.forEach((value, i) => {
        if (value !== k) return;
        ids.push(i);
        buffer.push(...(k === 2 ? rgb : cellCentre(grid, i)));
      });
      if (k === 2) {
        mesh = cellMesh(grid, Uint32Array.from(ids), buffer, 0.85, 0.92);
      } else {
        const geo = new THREE.BufferGeometry();
        geo.setAttribute('position', new THREE.Float32BufferAttribute(buffer, 3));
        mesh = new THREE.Points(geo, new THREE.PointsMaterial({
          color: ENV_COLORS[k], size: 1.5, sizeAttenuation: false, transparent: true, opacity: { 1: 0.48, 3: 0.12 }[k], depthWrite: false,
        }));
      }
      mesh.name = key;
      mesh.userData.count = ids.length;
      group.add(mesh);
    }
    info.shown += mesh.userData.count;
  }
}
