// Scan targets (hsc.scan_targets/1, truth-free): envelope boundary patches as tiles on their face,
// coloured by assignment (E-6: ground robot, drone, or explore when neither reaches it) and shaded by
// value; a thin line joins each patch to its assigned viewpoint. Older files without `assign` fall
// back to the height-based access label. Display only.
import * as THREE from 'three';

const LEGACY = { under: 'ground', ground: 'ground', overhead: 'air', elevated: 'air' };
export const who = p => p.assign ?? LEGACY[p.access] ?? 'explore';
export const CSS = { ground: '--ground', air: '--drone', explore: '--warn' };
export const keep = (p, f) => f === 'all' || (f === 'high' ? p.uncertainty === 'high' : who(p) === (f === 'drone' ? 'air' : f));

function clear(group) {
  for (const o of group.children) { o.geometry?.dispose(); o.material?.dispose(); o.dispose?.(); }
  group.clear();
}

function tiles(ps, col, vmax) {
  const mesh = new THREE.InstancedMesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ side: THREE.DoubleSide, transparent: true, opacity: 0.88, depthWrite: false }), ps.length);
  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), z = new THREE.Vector3(0, 0, 1), n = new THREE.Vector3(), s = new THREE.Vector3(), c = new THREE.Vector3();
  ps.forEach((p, i) => {
    q.setFromUnitVectors(z, n.fromArray(p.normal).normalize());
    const side = Math.sqrt(p.area_m2) * 0.92;
    m.compose(c.fromArray(p.centroid_m), q, s.set(side, side, 1));
    mesh.setMatrixAt(i, m);
    // Value shades the tile: the most valuable patch at full colour, the least at 35 %.
    const v = p.value ?? (p.uncertainty === 'high' ? 1 : 0.5);
    mesh.setColorAt(i, col[who(p)].clone().multiplyScalar(0.35 + 0.65 * Math.min(1, v / vmax)));
  });
  return mesh;
}

function rays(ps, col) {
  const pos = [], rgb = [];
  for (const p of ps) {
    const v = p.reach?.[who(p)];
    if (!v) continue;
    const c = col[who(p)];
    pos.push(...p.centroid_m, ...v); rgb.push(c.r, c.g, c.b, c.r, c.g, c.b);
  }
  if (!pos.length) return null;
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('color', new THREE.Float32BufferAttribute(rgb, 3));
  const lines = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.55 }));
  const dots = new THREE.Points(g, new THREE.PointsMaterial({ vertexColors: true, size: 5, sizeAttenuation: false }));
  return [lines, dots];
}

export function update(group, S, D) {
  const t = D.targets, f = S.targets ?? 'all';
  group.visible = S.stage === 'Envelope' && S.envView === 'targets' && !!t;
  const key = [t && t.patches.length, f, document.documentElement.dataset.theme].join(':');
  if (group.userData.t === t && group.userData.key === key) return;
  clear(group);
  Object.assign(group.userData, { t, key });
  if (!t) return;
  const ps = t.patches.filter(p => keep(p, f));
  if (!ps.length) return;
  const css = getComputedStyle(document.documentElement);
  const col = Object.fromEntries(Object.entries(CSS).map(([k, v]) => [k, new THREE.Color(css.getPropertyValue(v).trim())]));
  const vmax = Math.max(...t.patches.map(p => p.value ?? 1)) || 1;
  group.add(tiles(ps, col, vmax));
  const r = rays(ps, col);
  if (r) group.add(...r);
}

export function legend(S, D) {
  if (S.stage !== 'Envelope' || S.envView !== 'targets' || !D.targets) return [];
  const has = D.targets.patches.some(p => p.assign);
  return ['<span><i style="background:var(--ground)"></i>Ground robot</span>', '<span><i style="background:var(--drone)"></i>Drone</span>',
    ...(has ? ['<span><i style="background:var(--warn)"></i>Explore (neither reaches)</span>', '<span>Brighter: higher value · line: to the assigned viewpoint</span>'] : ['<span>Height-based labels (rerun the case for assignments)</span>'])];
}
