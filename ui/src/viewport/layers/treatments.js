// Site treatments (Scene): the surveyed targets the platforms localise against. Wall panels follow
// the System's nominal layout (hangar.system.ground.localize.fiducial_layout: every 8 m along each
// wall at 1.5, 4, 9 and 16 m, facing inward; the ground robot resects on them). Floor panels are
// notional: the BOM prices floor and catwalk-fascia panels but no layout is modelled yet.
import * as THREE from 'three';
import { fiducial } from '../models/index.js';

const WALL_X = 40, WALL_Y = 36, HEIGHTS = [1.5, 4, 9, 16], PANEL = 3; // fiducial() is 0.34 m: draw ~1 m panels
const range = (a, b, s) => Array.from({ length: Math.floor((b - a) / s) + 1 }, (_, i) => a + i * s);

export function wallPanels() {
  const out = [];
  for (const x of range(-36, 36, 8)) for (const z of HEIGHTS) for (const s of [-1, 1]) out.push({ p: [x, s * (WALL_Y - 0.01), z], n: [0, -s, 0] });
  for (const y of range(-32, 32, 8)) for (const z of HEIGHTS) for (const s of [-1, 1]) out.push({ p: [s * (WALL_X - 0.01), y, z], n: [-s, 0, 0] });
  return out;
}
// Notional: a perimeter lane of floor panels 2 m in from the walls, every 8 m, facing up.
export function floorPanels() {
  const out = [];
  for (const x of range(-36, 36, 8)) for (const s of [-1, 1]) out.push({ p: [x, s * (WALL_Y - 2), 0.01], n: [0, 0, 1], notional: true });
  for (const y of range(-24, 24, 8)) for (const s of [-1, 1]) out.push({ p: [s * (WALL_X - 2), y, 0.01], n: [0, 0, 1], notional: true });
  return out;
}

const X = new THREE.Vector3(1, 0, 0);
function panel(t) {
  const o = fiducial();
  o.scale.setScalar(PANEL);
  o.position.set(...t.p);
  o.quaternion.setFromUnitVectors(X, new THREE.Vector3(...t.n));
  if (t.notional) o.traverse(m => { if (m.material) { m.material = m.material.clone(); m.material.transparent = true; m.material.opacity = 0.55; } });
  return o;
}

export const info = { walls: 0, floor: 0 };
export function update(group, S) {
  group.visible = !!S.layers.treatments;
  if (!group.visible || group.children.length) return;
  const walls = wallPanels(), floor = floorPanels();
  for (const t of [...walls, ...floor]) group.add(panel(t));
  Object.assign(info, { walls: walls.length, floor: floor.length });
}
export const legend = S => (S.layers.treatments ? [`<span><i style="background:var(--ink)"></i>${info.walls} wall targets (surveyed, used by the ground robot) · ${info.floor} floor targets (notional)</span>`] : []);
