// Ascent AeroSystems Spirit, matched to Ascent's press photos (GlobeNewswire 2025, "Spirit Coaxial UAV"
// and "with Dual Payloads"; 0.648 m rotor span from the vendor compatibility sheet sets the scale):
// - a vertical stack of two matte dark cylinders (~0.11 m dia): an upper pod above the rotors and a
//   lower pod below, each with ribbed bands near its ends and rounded caps;
// - coaxial, counter-rotating two-blade rotors either side of a short, wider motor hub between the pods;
// - status LEDs high on the lower pod and a logo plate near its base;
// - a collar under the lower pod carrying four thin landing legs that splay out and down well below
//   the payload, and a short stem to the bottom quick-connect payload mount.
// Parametric, not vendor CAD. Payload is fixed to the body (no gimbal); `gimbal` is its fixed pitch.
import * as THREE from 'three';
import { mat, box, cyl, at, ball } from './kit.js';

const SPAN = 0.648, R = SPAN / 2, POD_R = 0.055;
const Z = { collar: 0.27, lowTop: 0.5, rotorLo: 0.515, hubTop: 0.565, rotorHi: 0.575, upTop: 0.79 };

const body = () => mat('#3d4146', { rough: 0.75, metal: 0.15 }), band = () => mat('#50555b', { rough: 0.65, metal: 0.2 }), black = () => mat('#16181a', { rough: 0.6 });

// Pod from z0 to z1: cylinder, two ribbed bands near the ends, domed caps.
function pod(z0, z1) {
  const h = z1 - z0, g = new THREE.Group();
  g.add(at(cyl(POD_R, h - 0.03, body()), 0, 0, z0 + h / 2));
  for (const z of [z0 + 0.03, z0 + 0.045, z1 - 0.045, z1 - 0.03]) g.add(at(cyl(POD_R + 0.003, 0.006, band()), 0, 0, z));
  for (const [z, s] of [[z0 + 0.015, -1], [z1 - 0.015, 1]]) {
    const cap = new THREE.Mesh(new THREE.SphereGeometry(POD_R, 20, 8, 0, Math.PI * 2, 0, Math.PI / 2), body());
    cap.rotation.x = s > 0 ? Math.PI / 2 : -Math.PI / 2; cap.scale.set(1, 0.3, 1); cap.position.z = z;
    g.add(cap);
  }
  return g;
}

function rotor(z) {
  const g = new THREE.Group();
  g.position.z = z;
  const blade = sign => {
    const b = box(R - 0.03, 0.04, 0.005, mat('#121314', { rough: 0.85 }));
    b.position.x = sign * (R / 2 + 0.015); b.rotation.x = sign * 0.14;
    b.scale.set(1, 1, 1);
    return b;
  };
  g.add(blade(1), blade(-1), at(cyl(0.035, 0.016, band()), 0, 0, 0), cyl(R, 0.002, mat('#8a9199', { opacity: 0.12 })));
  return g;
}

function legs(frame) {
  const m = black();
  // Legs at ±30° and ±150° from the scanner's facing (+x), not ±45°: with the MotionCam-3D L fixed
  // 45° down, legs at ±45° cross the edges of its 44 x 36° view from both windows; at ±30° / ±150°
  // no leg point is in view at 45° or 60° and none touches the 628 mm bar (numeric check, 12/18).
  for (const deg of [30, 150, 210, 330]) {
    const a = deg * Math.PI / 180;
    const top = new THREE.Vector3(Math.cos(a) * 0.05, Math.sin(a) * 0.05, Z.collar - 0.01);
    const foot = new THREE.Vector3(Math.cos(a) * 0.27, Math.sin(a) * 0.27, 0.012);
    const leg = new THREE.Mesh(new THREE.CylinderGeometry(0.006, 0.008, foot.distanceTo(top), 8), m);
    leg.position.copy(foot).add(top).multiplyScalar(0.5);
    leg.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), top.clone().sub(foot).normalize());
    frame.add(leg, ball(0.012, m, foot.x, foot.y, foot.z));
  }
}

export function spirit() {
  const root = new THREE.Group(), frame = new THREE.Group();
  frame.add(
    pod(Z.collar + 0.02, Z.lowTop), pod(Z.hubTop + 0.012, Z.upTop),
    at(cyl(POD_R + 0.008, Z.hubTop - Z.rotorLo - 0.012, black()), 0, 0, (Z.rotorLo + Z.hubTop) / 2),
    at(cyl(0.016, Z.rotorHi - Z.lowTop, band()), 0, 0, (Z.lowTop + Z.rotorHi) / 2),
    at(cyl(POD_R + 0.012, 0.03, black()), 0, 0, Z.collar + 0.01),
    at(box(0.004, 0.035, 0.03, mat('#9aa0a6', { rough: 0.4 })), POD_R + 0.002, 0, Z.collar + 0.06),
    at(cyl(0.012, 0.05, band()), 0, 0, Z.collar - 0.035),
  );
  for (const y of [-0.018, 0.018]) frame.add(at(box(0.006, 0.012, 0.006, mat('#f4f4f4', { rough: 0.2 })), POD_R + 0.001, y, Z.lowTop - 0.06));
  legs(frame);
  const props = [rotor(Z.rotorLo), rotor(Z.rotorHi)];
  frame.add(...props);
  const gimbal = new THREE.Group();
  gimbal.position.set(0, 0, Z.collar - 0.07);
  frame.add(gimbal);
  root.add(frame);
  return {
    root, gimbal, frame,
    spin(t, on) { props.forEach((p, k) => { p.rotation.z = on ? t * 90 * (k ? 1 : -1) : k * 0.7; }); },
  };
}
