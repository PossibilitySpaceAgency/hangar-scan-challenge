// Joint ground + drone run (Rule 16): product models with joint movement and flight attitude,
// paths coloured by phase, captures, FoVs, home pads, fiducials and collisions, posed at the
// playback time. Data: hsc.motion/1 from the run (Sim truth trajectory, evaluation side per D25).
import * as THREE from 'three';
import { motion, at } from '../../motion.js';
import { platform, sensor, fiducial } from '../models/index.js';
import { mat, box, cyl, at as place, group as grp } from '../models/kit.js';

const G = 9.81, MAX_TILT = 0.44, DRAG = 0.035, H = 0.4;
const MC = { h: 2 * Math.atan(0.5135 / 1.252), v: 2 * Math.atan(0.418 / 1.252), d: 1.25 }; // MotionCam-L sweet spot, datasheet p.1
const VZ = { up: THREE.MathUtils.degToRad(60), down: THREE.MathUtils.degToRad(45), r: 4 }; // VZ-600i 105 deg vertical fan, drawn 4 m
const css = k => new THREE.Color(getComputedStyle(document.documentElement).getPropertyValue(k).trim() || '#888');
// Setup shows the fleet parked at home (no paths); Scan plays the mission.
export const showMotion = S => !!motion.data && ['Scene', 'Acquire', 'Cloud'].includes(S.stage);

function phaseColor() {
  return { transit: css('--faint'), survey: css('--faint'), rth: css('--warn'), takeoff: css('--good'), land: css('--good'), dock: css('--faint'), swap: css('--faint') };
}
const unit = (v, p) => { const d = new THREE.Vector3(...v); return Math.abs(d.length() - 1) < 0.05 ? d : d.sub(new THREE.Vector3(...p)).normalize(); };

function pathLines(v, tint) {
  const pc = phaseColor(), pos = [], col = [];
  v.samples.forEach((s, k) => {
    if (!k) return;
    const c = pc[v.samples[k - 1].phase] ?? tint;
    pos.push(...v.samples[k - 1].p, ...s.p); col.push(c.r, c.g, c.b, c.r, c.g, c.b);
  });
  const geo = () => { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3)); return g; };
  const all = new THREE.LineSegments(geo(), new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.28, depthWrite: false }));
  const done = new THREE.LineSegments(geo(), new THREE.LineBasicMaterial({ vertexColors: true }));
  return { all, done };
}

function capturePoints(v, tint) {
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(v.captures.flatMap(c => c.p), 3));
  const all = new THREE.Points(g, new THREE.PointsMaterial({ color: tint, size: 5, sizeAttenuation: false, transparent: true, opacity: 0.3 }));
  const done = new THREE.Points(g, new THREE.PointsMaterial({ color: tint, size: 6, sizeAttenuation: false }));
  return { all, done };
}

function pad(p, tint) {
  const g = grp(place(cyl(0.6, 0.02, mat('#3a3f44')), 0, 0, 0.01), place(box(0.5, 0.06, 0.005, mat(`#${tint.getHexString()}`)), 0, 0, 0.025), place(box(0.06, 0.5, 0.005, mat(`#${tint.getHexString()}`)), 0, 0, 0.025));
  g.position.set(p[0], p[1], 0);
  return g;
}

function frustum() {
  const x = MC.d, y = Math.tan(MC.h / 2) * MC.d, z = Math.tan(MC.v / 2) * MC.d, o = [0, 0, 0];
  const c = [[x, y, z], [x, -y, z], [x, -y, -z], [x, y, -z]], pts = [];
  c.forEach((q, i) => pts.push(...o, ...q, ...q, ...c[(i + 1) % 4]));
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pts, 3));
  return new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: '#ffffff', transparent: true, opacity: 0.8 }));
}

function fan(tint) {
  const g = new THREE.CircleGeometry(VZ.r, 24, -VZ.down, VZ.up + VZ.down);
  const m = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: tint, transparent: true, opacity: 0.22, side: THREE.DoubleSide, depthWrite: false }));
  m.rotation.x = Math.PI / 2; // circle in the local x-z plane (vertical, facing the head's window)
  return m;
}

function build(group, m) {
  const tints = { ground: css('--ground'), drone: css('--drone') };
  const rigs = m.vehicles.map(v => {
    const tint = tints[v.kind] ?? css('--ink'), model = platform(v.product), head = sensor(v.sensor);
    const lines = pathLines(v, tint), caps = capturePoints(v, tint);
    group.add(lines.all, lines.done, caps.all, caps.done);
    if (v.home) group.add(pad(v.home, tint));
    let fov;
    if (v.kind === 'drone') { model.gimbal?.add(head); fov = frustum(); head.add(fov); }
    else { model.mount?.add(head); fov = fan(tint); head.getObjectByName('head')?.add(fov); }
    group.add(model.root);
    return { v, model, head, lines, caps, fov, yaw: v.samples[0]?.yaw ?? 0 };
  });
  for (const s of m.stations ?? []) {
    const o = sensor(s.product); o.position.set(...s.p);
    if (s.look) o.rotation.z = Math.atan2(s.look[1] - s.p[1], s.look[0] - s.p[0]);
    group.add(o);
  }
  for (const f of m.fiducials ?? []) {
    const o = fiducial(); o.position.set(...f.p);
    o.quaternion.setFromUnitVectors(new THREE.Vector3(1, 0, 0), new THREE.Vector3(...(f.n ?? [1, 0, 0])).normalize());
    group.add(o);
  }
  const hits = (m.collisions ?? []).map(c => {
    const o = new THREE.Mesh(new THREE.SphereGeometry(0.35, 16, 12), new THREE.MeshBasicMaterial({ color: css('--bad'), transparent: true, opacity: 0.75, depthWrite: false }));
    o.position.set(...c.p); o.userData.t = c.t; group.add(o); return o;
  });
  return { rigs, hits };
}

const count = (list, t) => { let lo = 0, hi = list.length; while (lo < hi) { const k = (lo + hi) >> 1; if (list[k].t <= t) lo = k + 1; else hi = k; } return lo; };
const V = (a) => new THREE.Vector3(...a);

// Body attitude: logged roll/pitch if the run has them; otherwise a multirotor tilts its thrust
// toward the horizontal acceleration it needs, plus drag at speed.
function attitude(r, st, t, face) {
  const pm = V(at(r.v, t - H).p), p0 = V(st.p), pp = V(at(r.v, t + H).p);
  const vel = pp.clone().sub(pm).divideScalar(2 * H), acc = pp.clone().add(pm).sub(p0.multiplyScalar(2)).divideScalar(H * H);
  if (st.yaw != null) r.yaw = st.yaw; else if (face != null) r.yaw = face; else if (Math.hypot(vel.x, vel.y) > 0.3) r.yaw = Math.atan2(vel.y, vel.x);
  const yawQ = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), r.yaw);
  if (st.roll != null || st.pitch != null) return yawQ.multiply(new THREE.Quaternion().setFromEuler(new THREE.Euler(st.roll ?? 0, st.pitch ?? 0, 0, 'XYZ')));
  const h = new THREE.Vector3(acc.x + DRAG * G * vel.x, acc.y + DRAG * G * vel.y, 0).divideScalar(G);
  const ang = Math.min(MAX_TILT, Math.atan(h.length()));
  const tilt = ang > 1e-3 ? new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1).cross(h).normalize(), ang) : new THREE.Quaternion();
  return tilt.multiply(yawQ);
}

// No gimbal (the project lead's pick): the scanner is fixed to the body `mount_down_deg` below horizontal
// (default 60) and the whole drone yaws to aim it at the capture's look direction.
function poseDrone(r, st, t) {
  const c = r.v.captures[Math.min(count(r.v.captures, t), r.v.captures.length - 1)];
  const near = c && Math.abs(c.t - t) < Math.max(1, motion.speed / 30);
  const look = near && st.phase === 'scan' ? unit(c.look, c.p) : null;
  const face = look && Math.hypot(look.x, look.y) > 0.1 ? Math.atan2(look.y, look.x) : null;
  r.model.root.quaternion.copy(attitude(r, st, t, face));
  r.model.spin?.(t, st.phase !== 'dock' && st.phase !== 'swap');
  r.model.gimbal.rotation.set(0, THREE.MathUtils.degToRad(r.v.mount_down_deg ?? 60), 0);
  r.fov.visible = !!look;
}

function poseGround(r, st, t) {
  const pp = at(r.v, t + 0.5).p, pm = at(r.v, t - 0.5).p, dx = pp[0] - pm[0], dy = pp[1] - pm[1];
  if (st.yaw != null) r.yaw = st.yaw; else if (Math.hypot(dx, dy) > 0.2) r.yaw = Math.atan2(dy, dx);
  r.model.root.rotation.set(0, 0, r.yaw);
  r.model.pose?.({ dist: st.dist, moving: st.moving, sit: st.phase === 'dock' });
  const head = r.head.getObjectByName('head');
  const scanning = st.phase === 'scan' || st.phase === 'stance'; // a ground stance is a TLS window scan
  if (head) head.rotation.z = scanning ? (t / 30) * 2 * Math.PI : 0; // VZ-600i panorama ~30 s (datasheet example)
  r.fov.visible = scanning;
}

export function update(group, S) {
  const m = motion.data;
  group.visible = showMotion(S);
  if (group.userData.m !== m) {
    group.traverse(o => { o.geometry?.dispose(); });
    group.clear();
    group.userData = { m, built: m ? build(group, m) : null };
  }
  group.userData.bots = S.stage === 'Scene' ? 'none' : S.bots ?? 'all';
  tick(group);
}

export function tick(group) {
  const b = group.userData.built;
  if (!b || !group.visible) return;
  const t = motion.t;
  for (const r of b.rigs) {
    if (!r.v.samples.length) continue;
    const st = at(r.v, t);
    r.model.root.position.set(st.p[0], st.p[1], r.v.kind === 'drone' ? st.p[2] : 0); // ground robots stand on the floor
    r.model.root.scale.setScalar(motion.scale);
    r.fov.scale.setScalar(1 / motion.scale); // FoVs stay true size when models are drawn larger
    if (r.v.kind === 'drone') poseDrone(r, st, t); else poseGround(r, st, t);
    const k = count(r.v.samples, t);
    r.lines.done.geometry.setDrawRange(0, Math.max(0, 2 * (k - 1)));
    r.caps.done.geometry.setDrawRange(0, count(r.v.captures, t));
    // Path view selector (project lead 12/18): all paths, one vehicle's, or none; models always show.
    const sel = group.userData.bots, show = sel === 'all' || sel === r.v.id || sel === r.v.kind;
    for (const o of [r.lines.all, r.lines.done, r.caps.all, r.caps.done]) o.visible = show;
  }
  for (const h of b.hits) h.visible = t >= h.userData.t;
}

export function legend(S) {
  if (!showMotion(S) || S.stage === 'Scene') return [];
  return ['<span><i style="background:var(--ground)"></i>Ground robot</span>', '<span><i style="background:var(--drone)"></i>Drone</span>',
    '<span><i style="background:var(--good)"></i>Take-off / landing</span>', '<span><i style="background:var(--warn)"></i>Return home</span>',
    '<span><i style="background:var(--faint)"></i>Transit</span>', ...(motion.data.collisions.length ? ['<span><i style="background:var(--bad)"></i>Collision</span>'] : [])];
}

// Where a vehicle is now (for the follow camera), or null.
export function rigAt(group, id) {
  const r = group.userData.built?.rigs.find(x => x.v.id === id);
  return r ? r.model.root.position : null;
}
