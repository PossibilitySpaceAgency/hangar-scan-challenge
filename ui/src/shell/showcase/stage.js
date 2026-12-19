// Turntable for the showcase modal: one platform's parametric models (viewport/models, datasheet
// dimensions, not vendor CAD) doing their job in place. Drag to orbit; the turntable stops while you do.
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { platform, sensor } from '../../viewport/models/index.js';
import { at, group, box, cyl, mat, C } from '../../viewport/models/kit.js';

const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim() || '#888';
const D2R = Math.PI / 180;

// Pyramid view volume along local +x: translucent faces plus edges. h, v: full angles (deg).
function cone(len, h, v, color, opacity = 0.14) {
  const y = Math.tan(h * D2R / 2) * len, z = Math.tan(v * D2R / 2) * len;
  const c = [[len, y, z], [len, -y, z], [len, -y, -z], [len, y, -z]];
  const face = [], edge = [];
  c.forEach((q, i) => { const r = c[(i + 1) % 4]; face.push(0, 0, 0, ...q, ...r); edge.push(0, 0, 0, ...q, ...q, ...r); });
  const fg = new THREE.BufferGeometry(); fg.setAttribute('position', new THREE.Float32BufferAttribute(face, 3));
  const eg = new THREE.BufferGeometry(); eg.setAttribute('position', new THREE.Float32BufferAttribute(edge, 3));
  const faces = new THREE.Mesh(fg, new THREE.MeshBasicMaterial({ color, transparent: true, opacity, side: THREE.DoubleSide, depthWrite: false }));
  const lines = new THREE.LineSegments(eg, new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.7 }));
  const g = group(faces, lines); g.userData.fx = true;
  return g;
}

// Vertical laser fan in the head's x-z plane (VZ-600i catalogue: 105° vertical, -40° to +65°).
function fan(color) {
  const m = new THREE.Mesh(new THREE.CircleGeometry(0.9, 32, -40 * D2R, 105 * D2R),
    new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.22, side: THREE.DoubleSide, depthWrite: false }));
  m.rotation.x = Math.PI / 2; m.userData.fx = true;
  return m;
}

function ground() {
  const tint = css('--ground'), bot = platform('boston-dynamics-spot'), tls = sensor('riegl-vz-600i');
  bot.mount.add(tls);
  const f = fan(tint); tls.getObjectByName('head')?.add(f);
  return { root: bot.root, tick(t) {
    bot.pose({ dist: t * 0.5, moving: true });
    const head = tls.getObjectByName('head'); if (head) head.rotation.z = t * 0.9;
    f.material.opacity = 0.16 + 0.08 * Math.sin(t * 6);
  } };
}

function drone() {
  const tint = css('--drone'), d = platform('ascent-spirit'), cam = sensor('photoneo-motioncam3d-l');
  d.gimbal.add(cam); d.gimbal.rotation.y = 45 * D2R; // fixed 45° down, no gimbal (mount_down_deg in config spirit-motioncam-l)
  const fov = cone(1.25, 44, 36, tint); cam.add(fov); // sweet spot 1.252 m, 1027 x 836 mm area (datasheet)
  const holder = group(d.root);
  return { root: holder, tick(t) {
    d.root.position.z = 1.1 + 0.04 * Math.sin(t * 1.7);
    d.root.rotation.x = 0.03 * Math.sin(t * 1.3);
    d.spin(t, true);
    fov.children[0].material.opacity = (Math.sin(t * 10) > 0.6) ? 0.3 : 0.08; // projector flash
  } };
}

// Low-ring Axis on its pole and the roof Lucid, side by side, each with its view cone.
function cameras() {
  const tint = css('--acc');
  const axis = sensor('axis-q1809-le'), lucid = sensor('lucid-trt245s-mc');
  const pole = at(cyl(0.03, 1.4, mat(C.grey)), -0.08, 0, -0.75);
  const low = group(axis, pole, cone(0.9, 87, 64, tint, 0.1)); // 41 MP mode, 87 x 64° (datasheet)
  low.position.set(0, -0.45, 1.45);
  low.rotation.y = 12 * D2R;
  const roof = group(lucid, cone(0.9, 85.8, 74, tint, 0.1), at(box(0.12, 0.12, 0.02, mat(C.grey)), -0.04, 0, 0.04));
  roof.position.set(0, 0.45, 1.65);
  roof.rotation.y = 35 * D2R;
  const root = group(low, roof), faces = [low.children[2].children[0], roof.children[1].children[0]];
  return { root, tick(t) { faces.forEach((f, k) => { f.material.opacity = 0.07 + 0.06 * (0.5 + 0.5 * Math.sin(t * 2.2 + k * Math.PI)); }); } };
}

const RIGS = { ground, drone, cameras };

// Generic product: whatever model the id maps to, slowly turning, no job animation.
function product(id) {
  const isPlatform = /spot|spirit/.test(id);
  const m = isPlatform ? platform(id) : {};
  const root = isPlatform ? m.root : group(sensor(id));
  if (!isPlatform) { root.scale.setScalar(3); root.updateWorldMatrix(true, true); root.position.z -= new THREE.Box3().setFromObject(root).min.z; }
  return { root, tick(t) { m.pose?.({ dist: t * 0.4, moving: false }); m.spin?.(t, true); } };
}

// Frame the hardware, not its effects (view cones, laser fan): sphere around meshes outside fx groups.
const isFx = o => { for (let p = o; p; p = p.parent) if (p.userData.fx) return true; return false; };
function bounds(root) {
  root.updateWorldMatrix(true, true);
  const b = new THREE.Box3();
  root.traverse(o => { if (o.isMesh && !isFx(o)) b.expandByObject(o, false); });
  const s = b.getBoundingSphere(new THREE.Sphere());
  return { c: s.center, r: Math.max(0.15, s.radius) };
}

function floor() {
  const g = new THREE.GridHelper(6, 24, css('--line'), css('--line'));
  g.rotation.x = Math.PI / 2;
  g.material.transparent = true; g.material.opacity = 0.5;
  const disc = new THREE.Mesh(new THREE.CircleGeometry(3, 64), new THREE.MeshStandardMaterial({ color: css('--canvas'), roughness: 0.9 }));
  disc.position.z = -0.002;
  return group(disc, g);
}

export function mountStage(host, { kind, productId }) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(2, devicePixelRatio));
  host.append(renderer.domElement);
  const scene = new THREE.Scene();
  scene.add(new THREE.HemisphereLight('#ffffff', '#444444', 1.6));
  const sun = new THREE.DirectionalLight('#ffffff', 2.2); sun.position.set(3, -4, 6); scene.add(sun);
  const rim = new THREE.DirectionalLight('#ffffff', 1.5);
  rim.position.set(-3, 4, 2);
  scene.add(rim, floor());
  const rig = kind ? RIGS[kind]() : product(productId);
  const spin = group(rig.root); scene.add(spin);
  const cam = new THREE.PerspectiveCamera(35, 1, 0.05, 100);
  cam.up.set(0, 0, 1);
  rig.tick(0);
  const { c, r } = bounds(rig.root), d = r / Math.sin(17.5 * D2R) * 1.35;
  cam.position.set(c.x + d * 0.62, c.y - d * 0.72, c.z + d * 0.32);
  const orbit = new OrbitControls(cam, renderer.domElement);
  orbit.target.copy(c); orbit.enableDamping = true; orbit.update();
  let turning = true, raf = 0, last = performance.now(), t = 0;
  orbit.addEventListener('start', () => { turning = false; });
  const size = () => { const w = host.clientWidth, h = host.clientHeight; renderer.setSize(w, h, false); cam.aspect = w / (h || 1); cam.updateProjectionMatrix(); };
  const ro = new ResizeObserver(size); ro.observe(host); size();
  const frame = now => {
    const dt = Math.min(0.05, (now - last) / 1000); last = now; t += dt;
    if (turning) spin.rotation.z += dt * 0.35;
    rig.tick(t); orbit.update(); renderer.render(scene, cam);
    raf = requestAnimationFrame(frame);
  };
  raf = requestAnimationFrame(frame);
  return {
    canvas: renderer.domElement,
    toggle() { turning = !turning; return turning; },
    dispose() {
      cancelAnimationFrame(raf); ro.disconnect(); orbit.dispose();
      // models/kit.js caches its MeshStandardMaterials for every view, so those stay; geometries and our effect materials go.
      scene.traverse(o => { o.geometry?.dispose(); if (o.material && !o.material.isMeshStandardMaterial) o.material.dispose(); });
      renderer.dispose(); renderer.domElement.remove();
    },
  };
}

// Record the canvas for `secs` seconds as WebM and hand back a download.
export function recordClip(canvas, name, secs = 8) {
  if (!canvas.captureStream || typeof MediaRecorder === 'undefined') return Promise.reject(new Error('This browser cannot record a canvas.'));
  const rec = new MediaRecorder(canvas.captureStream(30), { mimeType: MediaRecorder.isTypeSupported('video/webm;codecs=vp9') ? 'video/webm;codecs=vp9' : 'video/webm' });
  const parts = [];
  rec.ondataavailable = e => e.data.size && parts.push(e.data);
  return new Promise(resolve => {
    rec.onstop = () => {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob(parts, { type: 'video/webm' })); a.download = name + '.webm'; a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 5000); resolve();
    };
    rec.start(); setTimeout(() => rec.stop(), secs * 1000);
  });
}
