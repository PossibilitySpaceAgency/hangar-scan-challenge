// Boston Dynamics Spot, parametric from the spec sheet (1.1 x 0.5 x 0.61 m standing, 0.191 m sitting)
// with joint offsets and link lengths from the open spot_description URDF (hip_x at ±0.298, ±0.055;
// hip_y +0.111 out; knee 0.321 below; foot 0.337 below the knee). Three joints per leg (abduction, hip,
// knee) solved by two-link IK for a trot gait. Shapes follow product photos: yellow shell with chamfered
// black camera noses front and rear, side camera pairs, payload rails, black hip motors, yellow thighs,
// black shins and rubber feet. Not vendor CAD: BD rights in the meshes are not cleared.
import * as THREE from 'three';
import { mat, C, box, cyl, at, rbox, ball } from './kit.js';

const L1 = 0.3205, L2 = 0.3365, HIP_X = 0.298, HIP_Y = 0.055, THIGH_Y = 0.111, STRIDE = 0.55, LIFT = 0.08;
const LEGS = [['fl', 1, 1, 0], ['fr', 1, -1, 0.5], ['rl', -1, 1, 0.5], ['rr', -1, -1, 0]];
const Y = () => mat(C.spot, { rough: 0.42 }), K = () => mat(C.dark, { rough: 0.55 }), G = () => mat('#3a3f45', { rough: 0.4, metal: 0.3 });
const lens = () => mat(C.glass, { metal: 0.6, rough: 0.1 });

function leg(side) {
  const hip = new THREE.Group(), thigh = new THREE.Group(), knee = new THREE.Group();
  hip.add(at(cyl(0.05, 0.1, K(), 'x'), 0, 0, 0), at(cyl(0.055, 0.07, K(), 'y'), 0, side * 0.07, 0), thigh);
  thigh.position.y = side * THIGH_Y;
  const upper = rbox(0.085, 0.06, L1 * 0.86, 0.025, Y());
  upper.position.set(0, 0, -L1 * 0.47);
  thigh.add(upper, at(cyl(0.04, 0.075, K(), 'y'), 0, 0, 0), knee);
  knee.position.set(0, 0, -L1);
  const shin = cyl(0.016, L2 - 0.03, K(), 'z', 0.026);
  shin.position.z = -(L2 - 0.03) / 2;
  knee.add(at(cyl(0.032, 0.06, K(), 'y'), 0, 0, 0), shin, ball(0.036, mat('#202020', { rough: 0.9 }), 0, 0, -L2));
  return { hip, thigh, knee };
}

// Chamfered black nose with a stereo pair, front (dir 1) or rear (dir -1).
function nose(dir) {
  const g = new THREE.Group(), face = box(0.12, 0.2, 0.13, K());
  face.rotation.y = -dir * 0.45;
  g.add(face);
  for (const y of [-0.05, 0.05]) g.add(at(cyl(0.016, 0.01, lens(), 'x'), dir * 0.035, y, 0.02));
  g.position.set(dir * 0.42, 0, -0.005);
  return g;
}
function sideCams(side) {
  const g = new THREE.Group();
  g.add(box(0.2, 0.01, 0.07, K()));
  for (const x of [-0.05, 0.05]) { const l = cyl(0.012, 0.012, lens(), 'y'); l.position.set(x, side * 0.006, 0); g.add(l); }
  g.position.set(0, side * 0.121, -0.005);
  return g;
}

export function spot() {
  const root = new THREE.Group(), body = new THREE.Group();
  body.add(
    rbox(0.8, 0.24, 0.16, 0.05, Y()),
    at(rbox(0.86, 0.25, 0.045, 0.06, K()), 0, 0, -0.07),
    nose(1), nose(-1), sideCams(1), sideCams(-1),
    at(box(0.5, 0.025, 0.02, G()), 0, 0.075, 0.09), at(box(0.5, 0.025, 0.02, G()), 0, -0.075, 0.09),
    at(box(0.12, 0.16, 0.012, K()), 0.3, 0, 0.081),
  );
  root.add(body);
  const legs = LEGS.map(([name, fx, fy, off]) => {
    const l = leg(fy);
    l.hip.position.set(fx * HIP_X, fy * HIP_Y, -0.03);
    body.add(l.hip);
    return { ...l, fx, fy, off, name };
  });
  const mount = new THREE.Group();
  mount.position.set(0, 0, 0.1);
  body.add(mount);
  let s = 0;
  return {
    root, mount,
    // dist: metres walked so far (drives the gait); moving: walking now; sit: docked or parked.
    pose({ dist = 0, moving = false, sit = false }) {
      s = dist;
      const h = sit ? 0.24 : 0.52;
      body.position.z = h;
      for (const l of legs) {
        let x = 0, z = -h + 0.03 + 0.036;
        if (moving && !sit) {
          const u = ((s / STRIDE + l.off) % 1 + 1) % 1;
          if (u < 0.5) { x = -STRIDE / 4 + (STRIDE / 2) * (u / 0.5); z += LIFT * Math.sin(Math.PI * u / 0.5); }
          else x = STRIDE / 4 - (STRIDE / 2) * ((u - 0.5) / 0.5);
        }
        l.hip.rotation.x = 0; // feet under the thighs (URDF hip_y sits 0.111 m out)
        const r = Math.min(L1 + L2 - 1e-3, Math.hypot(x, z));
        const knee = Math.PI - Math.acos((L1 * L1 + L2 * L2 - r * r) / (2 * L1 * L2));
        const a = Math.atan2(x, -z), b = Math.acos((L1 * L1 + r * r - L2 * L2) / (2 * L1 * r));
        // Knees point backward (Spot's front and hind legs both bend this way): the thigh leans
        // back of the foot line by b, the shank folds forward by the knee angle.
        l.thigh.rotation.y = b - a;
        l.knee.rotation.y = -knee;
      }
    },
  };
}
