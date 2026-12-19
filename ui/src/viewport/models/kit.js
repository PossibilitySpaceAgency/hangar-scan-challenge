// Shared bits for the parametric product models (Rule 16). Units are metres, z up, x forward.
import * as THREE from 'three';

const cache = new Map();
export function mat(color, { metal = 0.2, rough = 0.6, opacity = 1 } = {}) {
  const key = [color, metal, rough, opacity].join(':');
  if (!cache.has(key)) cache.set(key, new THREE.MeshStandardMaterial({ color, metalness: metal, roughness: rough, transparent: opacity < 1, opacity, depthWrite: opacity === 1 }));
  return cache.get(key);
}
export const C = { body: '#2b2f33', dark: '#16181a', grey: '#8a9199', light: '#d9dde1', spot: '#f2c21b', glass: '#4a7ea8', riegl: '#e8eaec', prop: '#111111' };

export function box(w, d, h, m, x = 0, y = 0, z = 0) {
  const o = new THREE.Mesh(new THREE.BoxGeometry(w, d, h), m);
  o.position.set(x, y, z);
  return o;
}
// Cylinder along z by default; axis 'x' or 'y' rotates it.
export function cyl(r, h, m, axis = 'z', r2 = r, seg = 20) {
  const o = new THREE.Mesh(new THREE.CylinderGeometry(r2, r, h, seg), m);
  if (axis === 'z') o.rotation.x = Math.PI / 2;
  else if (axis === 'x') o.rotation.z = -Math.PI / 2;
  return o;
}
export function at(o, x, y, z) { o.position.set(x, y, z); return o; }
export function group(...kids) { const g = new THREE.Group(); if (kids.length) g.add(...kids); return g; }

// Orient a sensor whose optical axis is local +x so it looks along `dir` (world), keeping z up.
export function aim(o, dir) {
  const d = new THREE.Vector3(...dir).normalize();
  o.quaternion.setFromUnitVectors(new THREE.Vector3(1, 0, 0), d);
  return o;
}

// Box with rounded vertical edges (an extruded rounded rectangle, bevelled top and bottom), centred.
// The bevel grows the shape outward, so the outline is inset by it to keep the outer size w x d x h.
export function rbox(W, D, h, R, m, bevel = Math.min(R, h / 4)) {
  const bs = Math.min(bevel, R * 0.9), w = W - 2 * bs, d = D - 2 * bs, r = Math.max(1e-3, R - bs);
  const s = new THREE.Shape(), x = w / 2 - r, y = d / 2 - r;
  s.moveTo(-x, -d / 2); s.lineTo(x, -d / 2); s.quadraticCurveTo(w / 2, -d / 2, w / 2, -y);
  s.lineTo(w / 2, y); s.quadraticCurveTo(w / 2, d / 2, x, d / 2); s.lineTo(-x, d / 2);
  s.quadraticCurveTo(-w / 2, d / 2, -w / 2, y); s.lineTo(-w / 2, -y); s.quadraticCurveTo(-w / 2, -d / 2, -x, -d / 2);
  const g = new THREE.ExtrudeGeometry(s, { depth: h - 2 * bevel, bevelEnabled: bevel > 0, bevelThickness: bevel, bevelSize: bs, bevelSegments: 3, curveSegments: 6 });
  g.translate(0, 0, -(h - 2 * bevel) / 2);
  return new THREE.Mesh(g, m);
}
export function ball(r, m, x = 0, y = 0, z = 0) { return at(new THREE.Mesh(new THREE.SphereGeometry(r, 16, 12), m), x, y, z); }
// Ring in the xy plane (z axis through it), e.g. a rotor guard.
export function ring(R, r, m) { return new THREE.Mesh(new THREE.TorusGeometry(R, r, 8, 48), m); }
