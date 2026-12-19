import * as THREE from 'three';
import { STLLoader } from 'three/examples/jsm/loaders/STLLoader.js';

let geoPromise = null;
export const mapState = { loaded: false, fallback: false };

function loadMap() {
  geoPromise ??= fetch('/api/map.stl').then(r => (r.ok ? r.arrayBuffer() : null)).then(b => (b ? new STLLoader().parse(b) : null)).catch(() => null);
  return geoPromise;
}

// S1 metric frame box (floor z = 0, 80 x 72 m, eaves 24 m, ridge 31 m) when the gated map is absent.
function frameBox() {
  const X = 40, Y = 36, pts = [];
  const quad = z => [[-X, -Y, z], [X, -Y, z], [X, Y, z], [-X, Y, z]];
  const base = quad(0), eave = quad(24);
  for (let i = 0; i < 4; i++) { const a = base[i], b = base[(i + 1) % 4], c = eave[i], d = eave[(i + 1) % 4]; pts.push(a, b, c, d, a, c); }
  pts.push([-X, -Y, 24], [-X, 0, 31], [-X, Y, 24], [-X, 0, 31], [X, -Y, 24], [X, 0, 31], [X, Y, 24], [X, 0, 31], [-X, 0, 31], [X, 0, 31]);
  const g = new THREE.BufferGeometry().setFromPoints(pts.map(p => new THREE.Vector3(...p)));
  return new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: '#5d626b' }));
}

export async function update(group, S, D, requestRender) {
  group.visible = S.layers.structure;
  if (!S.layers.structure || group.userData.built || group.userData.building) return;
  group.userData.building = true;
  const geo = D.index?.map ? await loadMap() : null;
  group.userData.building = false; group.userData.built = true;
  group.clear();
  mapState.loaded = !!geo; mapState.fallback = !geo;
  if (!geo) { group.add(frameBox()); requestRender(); return; }
  const mesh = new THREE.Mesh(geo, new THREE.MeshLambertMaterial({ color: '#7d838d', transparent: true, opacity: 0.18, side: THREE.DoubleSide, depthWrite: false }));
  const edges = new THREE.LineSegments(new THREE.EdgesGeometry(geo, 35), new THREE.LineBasicMaterial({ color: '#5d626b', transparent: true, opacity: 0.55 }));
  group.add(mesh, edges);
  requestRender();
}
