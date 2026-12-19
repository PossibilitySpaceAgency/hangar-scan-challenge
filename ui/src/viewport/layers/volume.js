import * as THREE from 'three';

// Outline of the search-volume grid (cell-edge bounds).
export function update(group, S, D) {
  group.clear();
  const g = D.layout?.cov?.grid;
  group.visible = S.layers.volume && !!g;
  if (!g) return;
  const h = g.pitch_m / 2, lo = g.origin_m.map(v => v - h), hi = g.origin_m.map((v, a) => v + g.pitch_m * (g.shape[a] - 1) + h);
  const b = new THREE.Box3(new THREE.Vector3(...lo), new THREE.Vector3(...hi));
  group.add(new THREE.Box3Helper(b, new THREE.Color('#6cb4ff')));
  group.children[0].material.transparent = true; group.children[0].material.opacity = 0.5;
}
