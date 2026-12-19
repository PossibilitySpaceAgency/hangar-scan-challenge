import * as THREE from 'three';
import { sensor } from '../models/index.js';
import { motion } from '../../motion.js';

// Camera bodies and frusta from installation intrinsics + pose. Rotation columns are camera x right, y down, z forward.
export function basis(cam) {
  const R = cam.pose.rotation, col = j => new THREE.Vector3(R[0][j], R[1][j], R[2][j]);
  return { x: col(0), y: col(1), z: col(2), p: new THREE.Vector3(...cam.pose.position) };
}
export function corners(cam, depth) {
  const k = cam.intrinsics, f = k.focal_m, pp = k.pixel_pitch_m, { x, y, z, p } = basis(cam);
  const cx = k.cx_px ?? k.width_px / 2, cy = k.cy_px ?? k.height_px / 2, L = -cx * pp / f, Rr = (k.width_px - cx) * pp / f, T = -cy * pp / f, B = (k.height_px - cy) * pp / f;
  return [[L, T], [Rr, T], [Rr, B], [L, B]].map(([a, b]) => p.clone().addScaledVector(x, a * depth).addScaledVector(y, b * depth).addScaledVector(z, depth));
}

export function update(group, S, D) {
  group.traverse(o => o.geometry?.dispose());
  group.clear();
  const inst = D.layout?.inst;
  group.visible = !!inst && (S.layers.fov);
  if (!inst) return;
  inst.cameras.forEach((cam, i) => {
    const sel = S.selCam === i, { x, y, z, p } = basis(cam);
    // Pick proxy (shown as a wire box when selected) around the product model (Rule 16). The model's
    // optical axis is its +x and up its +z: map to camera z (forward) and -y (up).
    const body = new THREE.Mesh(new THREE.BoxGeometry(0.7, 0.5, 0.5), new THREE.MeshBasicMaterial({ color: '#ffffff', wireframe: true, visible: sel }));
    body.applyMatrix4(new THREE.Matrix4().makeBasis(x, y, z));
    body.position.copy(p); body.userData.cam = i; group.add(body);
    const model = sensor(cam.product_id);
    model.applyMatrix4(new THREE.Matrix4().makeBasis(z, x.clone().negate(), y.clone().negate()));
    model.scale.setScalar(motion.scale); model.position.copy(p); group.add(model);
    if (!S.layers.fov) return;
    const depth = sel ? 60 : 12, c = corners(cam, depth), pts = [];
    c.forEach((q, n) => { pts.push(p, q, q, c[(n + 1) % 4]); });
    const g = new THREE.BufferGeometry().setFromPoints(pts);
    group.add(new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: sel ? '#ffffff' : '#6cb4ff', transparent: true, opacity: sel ? 0.9 : 0.35 })));
  });
}
