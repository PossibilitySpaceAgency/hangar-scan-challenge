import * as THREE from 'three';
import { framingMesh } from './layers/ghost.js';
import { on, set, state } from '../state.js';
import { D } from '../data.js';

// A folded panel leaves only its title above the object.
export function aperture(host) {
  const margin = id => {
    const panel = document.getElementById(id);
    return panel.classList.contains('collapsed') ? 0 : panel.offsetWidth;
  };
  const left = margin('left'), right = margin('right');
  const w = host.clientWidth, h = host.clientHeight;
  return w - left - right < 260 ? { w, h, width: w, offset: 0 }
    : { w, h, width: w - left - right, offset: (right - left) / 2 };
}

// Project each vertex onto the usable rectangle. Orbit needs a fixed distance
// safe for every azimuth, so use the enclosing sphere only during rotation.
function frame(mesh, host, cam, ctl, pad = 1) {
  const { w, h, width, offset } = aperture(host);
  if (!w || !h) return;
  cam.setViewOffset(w, h, offset, 0, w, h);
  const tan = Math.tan(THREE.MathUtils.degToRad(cam.fov / 2));
  const x = tan * (width - 64) / h, y = tan * Math.max(.4, 1 - 184 / h);
  const center = new THREE.Box3().setFromObject(mesh, true).getCenter(new THREE.Vector3());
  const rotation = cam.quaternion.clone().invert();
  const v = new THREE.Vector3(), vertices = mesh.geometry.attributes.position;
  let distance = .1, radiusSq = 0;
  for (let i = 0; i < vertices.count; ++i) {
    v.fromBufferAttribute(vertices, i).applyMatrix4(mesh.matrixWorld).sub(center).applyQuaternion(rotation);
    radiusSq = Math.max(radiusSq, v.lengthSq());
    distance = Math.max(distance, v.z + Math.max(Math.abs(v.x) / x, Math.abs(v.y) / y));
  }
  if (ctl.autoRotate) distance = Math.sqrt(radiusSq) / Math.sin(Math.atan(Math.min(x, y)));
  const direction = cam.position.clone().sub(ctl.target).normalize();
  ctl.target.copy(center);
  cam.position.copy(center).addScaledVector(direction, distance * 1.06 * pad);
  ctl.update(0);
}

// Camera distance that fits a box's corners in the view (x, y are the half-extent slopes).
function fitDistance(box, c, rot, x, y) {
  const v = new THREE.Vector3();
  let distance = 1;
  for (const a of [box.min.x, box.max.x]) for (const b of [box.min.y, box.max.y]) for (const z of [box.min.z, box.max.z]) {
    v.set(a, b, z).sub(c).applyQuaternion(rot);
    distance = Math.max(distance, v.z + Math.max(Math.abs(v.x) / x, Math.abs(v.y) / y));
  }
  return distance * 1.08;
}

export function mountFraming(view, host, cam, ctl, preset, cancelFlight, render) {
  let revision = 0, tracking = false, manual = false;
  const key = () => [state.caseName, state.placement].join('/');
  let current = key();
  function status(name) {
    view.preset = name;
    view.orbiting = ctl.autoRotate;
    host.dispatchEvent(new CustomEvent('camera', { bubbles: true }));
  }
  function stop() {
    ++revision;
    tracking = ctl.autoRotate = false;
    cancelFlight();
    status(view.preset);
  }
  function takeControl() {
    stop();
    fleetFree = true;
    if (state.follow) set({ follow: null }, 'view');
  }
  let padding = 1, objBox = null, fleetFree = true;
  async function fit(pad = padding) {
    tracking = true;
    padding = pad;
    const ticket = ++revision;
    current = key();
    const mesh = await framingMesh(state, D);
    if (ticket !== revision || current !== key()) return;
    if (mesh) { frame(mesh, host, cam, ctl, pad); objBox = new THREE.Box3().setFromObject(mesh, true); }
    else cam.clearViewOffset();
    render();
  }
  view.preset = 'iso';
  view.fitObject = () => { takeControl(); return fit(1); };
  view.fitHangar = (name = 'iso') => { takeControl(); cam.clearViewOffset(); preset(name); status(name); };
  view.setPreset = (name, pad = 1) => { takeControl(); preset(name); status(name); return fit(pad); };
  view.toggleOrbit = () => {
    if (ctl.autoRotate) return stop();
    takeControl();
    if (ctl.getPolarAngle() < .05) preset('iso');
    ctl.autoRotate = true;
    status('free');
    return fit(1);
  };
  view.stopCamera = stop;
  // Scan › Fleet: look from the object toward the fleet at home, with every robot in frame.
  view.fitFrom = async (points, eye) => {
    takeControl(); cam.clearViewOffset();
    const mesh = await framingMesh(state, D);
    const box = mesh ? new THREE.Box3().setFromObject(mesh, true) : null;
    const from = eye ?? (box ? box.getCenter(new THREE.Vector3()).setZ(box.max.z + 2) : new THREE.Vector3(0, 0, 6));
    const c = new THREE.Box3().setFromPoints(points).getCenter(new THREE.Vector3());
    const dir = from.clone().sub(c); dir.z = Math.max(dir.z, dir.length() * 0.35);
    view.keepInFrame(points, { force: true, only: true, dir: dir.normalize(), k: 1 });
    status('free'); render();
  };
  view.snap = () => { takeControl(); status('free'); return fit(1); };
  ctl.addEventListener('start', () => { stop(); manual = true; fleetFree = false; });
  // Scan playback: ease the camera so every vehicle and the object stay in frame, keeping the
  // current view direction. A manual orbit or zoom hands the camera back to the user until the
  // next stage change.
  function ease(c, distance, fixedDir, k) {
    const dir = fixedDir ? fixedDir.clone() : cam.position.clone().sub(ctl.target), now = fixedDir ? distance : dir.length();
    ctl.target.lerp(c, k);
    cam.position.copy(ctl.target).addScaledVector(dir.normalize(), now + (distance - now) * k);
    ctl.update(0);
  }
  const canFrame = (points, opt) => (points.length || objBox) && (opt.force || (fleetFree && !ctl.autoRotate && !view.flying));
  view.keepInFrame = (points, opt = {}) => {
    if (!canFrame(points, opt)) return;
    const all = objBox && !opt.only ? points.concat([objBox.min, objBox.max]) : points;
    const box = new THREE.Box3().setFromPoints(all), c = box.getCenter(new THREE.Vector3());
    const { w, h, width } = aperture(host);
    if (!w || !h) return;
    const tan = Math.tan(THREE.MathUtils.degToRad(cam.fov / 2));
    const x = tan * (width - 64) / h, y = tan * Math.max(.4, 1 - 184 / h);
    if (opt.dir) { cam.position.copy(c).add(opt.dir); cam.lookAt(c); }
    const distance = fitDistance(box, c, cam.quaternion.clone().invert(), x, y);
    ease(c, distance, opt.dir, opt.k ?? 0.12); // k: ease per motion tick
  };
  ctl.addEventListener('change', () => { if (manual && view.preset !== 'free') status('free'); });
  ctl.addEventListener('end', () => { manual = false; });
  on('data', () => { if (tracking && key() !== current) fit(); });
  // Sidebar content and playback can change height every tick.
  let previous;
  const resize = new ResizeObserver(() => {
    const next = JSON.stringify(aperture(host));
    if (tracking && previous !== next) fit();
    previous = next;
  });
  for (const el of [host, document.getElementById('left'), document.getElementById('right')]) resize.observe(el);
}
