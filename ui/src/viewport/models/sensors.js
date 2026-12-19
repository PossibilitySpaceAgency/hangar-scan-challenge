// Sensor bodies from datasheet dimensions (parametric, not vendor CAD). Optical axis is local +x.
import * as THREE from 'three';
import { mat, C, box, cyl, at, group, rbox, ring } from './kit.js';

// RIEGL VZ-600i: dark base on the tribrach, a rotating light-grey head (~0.36 m tall overall) with the
// horizontal mirror drum in a black window across the front, a top carry handle and a side display
// (product photos, datasheet dimensions class). Parametric, not vendor CAD. The head turns about z.
export function vz600i() {
  const light = mat(C.riegl, { rough: 0.4 }), dark = mat(C.dark, { rough: 0.5 }), glass = mat(C.glass, { metal: 0.6, rough: 0.1 });
  const base = group(at(cyl(0.1, 0.06, dark), 0, 0, 0.03), at(cyl(0.085, 0.03, mat('#55595e')), 0, 0, 0.075));
  const window = group(at(box(0.04, 0.17, 0.11, dark), 0.09, 0, 0.12), at(cyl(0.05, 0.15, glass, 'y'), 0.085, 0, 0.12));
  const handle = ring(0.07, 0.011, dark);
  handle.rotation.x = Math.PI / 2; handle.position.set(0, 0, 0.235); handle.scale.set(1, 1, 1);
  const head = group(
    at(rbox(0.19, 0.2, 0.23, 0.04, light), 0, 0, 0.115), window,
    at(box(0.005, 0.09, 0.06, mat('#1d2a33', { metal: 0.4, rough: 0.2 })), -0.096, 0, 0.13),
    at(box(0.12, 0.03, 0.02, dark), 0, 0, 0.232), handle,
    at(box(0.02, 0.204, 0.01, mat('#b0161d')), 0.03, 0, 0.02),
  );
  head.position.z = 0.09;
  head.name = 'head';
  return group(base, head);
}

// Photoneo MotionCam-3D L: 628 x 68 x 85 mm bar, projector and camera 550 mm apart, faces +x; dark
// anodised body with cooling ribs on the back and the two front windows (datasheet drawing).
export function motioncamL() {
  const dark = mat(C.dark, { rough: 0.5 }), glass = mat(C.glass, { metal: 0.6, rough: 0.1 });
  const bar = rbox(0.085, 0.628, 0.068, 0.012, mat('#24272b', { rough: 0.7, metal: 0.15 }));
  const g = group(bar);
  for (let k = -5; k <= 5; k++) g.add(at(box(0.012, 0.006, 0.06, dark), -0.046, k * 0.045, 0));
  g.add(at(box(0.004, 0.09, 0.05, dark), 0.044, 0.275, 0), at(cyl(0.017, 0.012, glass, 'x'), 0.048, 0.275, 0),
    at(box(0.004, 0.07, 0.045, dark), 0.044, -0.275, 0), at(cyl(0.022, 0.012, glass, 'x'), 0.048, -0.275, 0),
    at(box(0.003, 0.03, 0.01, mat('#d23c2a')), 0.044, 0, 0.02));
  return g;
}

// Axis Q1809-LE bullet: ~0.37 m long white housing with a sunshield, dark front glass, on the T91B47
// pole bracket with its arm and wall plate.
export function axisQ1809() {
  const white = mat(C.light, { rough: 0.35 });
  const body = at(rbox(0.3, 0.12, 0.12, 0.05, white), -0.01, 0, 0);
  const hood = at(rbox(0.38, 0.15, 0.012, 0.03, white), 0.03, 0, 0.072);
  const front = at(cyl(0.052, 0.012, mat(C.dark), 'x'), 0.145, 0, 0);
  const glass = at(cyl(0.045, 0.01, mat(C.glass, { metal: 0.6, rough: 0.1 }), 'x'), 0.152, 0, 0);
  const arm = group(at(box(0.04, 0.04, 0.14, white), -0.08, 0, -0.12), at(cyl(0.03, 0.04, white), -0.08, 0, -0.065), at(box(0.1, 0.1, 0.01, white), -0.08, 0, -0.19));
  return group(body, hood, front, glass, arm);
}

// LUCID Triton 29 x 29 mm body inside the IP67 tube (59 mm dia x 81 mm) with the 8 mm UAV lens.
export function lucidTriton() {
  const tube = at(cyl(0.0295, 0.081, mat(C.grey, { metal: 0.6, rough: 0.35 }), 'x'), 0, 0, 0);
  const back = at(box(0.045, 0.045, 0.045, mat(C.body)), -0.06, 0, 0);
  const glass = at(cyl(0.024, 0.004, mat(C.glass, { metal: 0.6, rough: 0.1 }), 'x'), 0.042, 0, 0);
  return group(tube, back, glass);
}

// Leica TS16 total station on a tripod; head ~0.36 m tall, instrument height ~1.5 m.
export function ts16() {
  const legs = group();
  for (let k = 0; k < 3; k++) {
    const a = k * 2 * Math.PI / 3, leg = cyl(0.015, 1.45, mat('#c7a35a'), 'z');
    leg.rotation.set(0, 0, 0);
    leg.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), new THREE.Vector3(0.45 * Math.cos(a), 0.45 * Math.sin(a), -1.3).normalize().negate());
    leg.position.set(0.22 * Math.cos(a), 0.22 * Math.sin(a), 0.62);
    legs.add(leg);
  }
  const head = group(
    at(box(0.2, 0.2, 0.08, mat('#e6e6e6')), 0, 0, 1.33),
    at(box(0.06, 0.22, 0.24, mat('#e6e6e6')), 0, 0, 1.49),
    at(cyl(0.045, 0.18, mat(C.dark), 'x'), 0, 0, 1.5),
  );
  return group(legs, at(cyl(0.09, 0.04, mat('#c7a35a')), 0, 0, 1.27), head);
}

// Printed wall target (fiducial): 0.3 m checker on a white backing, faces local +x.
export function fiducial() {
  const g = group(box(0.005, 0.34, 0.34, mat('#ffffff', { rough: 0.9 })));
  for (const [y, z] of [[-0.075, 0.075], [0.075, -0.075]]) g.add(box(0.008, 0.15, 0.15, mat('#000000', { rough: 0.9 }), 0.002, y, z));
  return g;
}

// Trimble X9 / X7 class TLS: ~0.18 x 0.2 x 0.34 m, rotating head with mirror window (datasheet class).
export function trimbleX9() {
  const base = at(box(0.18, 0.2, 0.08, mat('#3b3f44')), 0, 0, 0.04);
  const head = group(
    at(box(0.18, 0.2, 0.2, mat('#5a6068', { rough: 0.45 })), 0, 0, 0.1),
    at(cyl(0.06, 0.13, mat(C.dark), 'y'), 0, 0, 0.12),
    at(box(0.04, 0.16, 0.04, mat('#ffcc00')), 0, 0, 0.22),
  );
  head.position.z = 0.08;
  head.name = 'head';
  return group(base, head);
}
