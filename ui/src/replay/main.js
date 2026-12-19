// Hosted replay (Rule 16 at the judge link): one job's motion.json played in the same parametric
// scene as the lab viewer: hangar frame, fixed cameras, wall targets, product models with their
// FoVs, paths, captures and contacts, and the object as the Judge's surface samples coloured by
// coverage. Built by `npm run build:replay` into src/hangar/service/static/replay/.
import '../theme.css';
import { followTheme } from '../themeMode.js';
import './replay.css';
import { sampleCloud } from './ply.js';
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import * as structure from '../viewport/layers/structure.js';
import * as treatments from '../viewport/layers/treatments.js';
import * as motionLayer from '../viewport/layers/motion.js';
import { basis, corners } from '../viewport/layers/frusta.js';
import { sensor } from '../viewport/models/index.js';
import { motion, setMotion, onMotion, seek, play, duration } from '../motion.js';
import install from '../../../config/layouts/multiview8c03.installation.json';

const $ = id => document.getElementById(id);
const css = k => getComputedStyle(document.documentElement).getPropertyValue(k).trim();
const job = decodeURIComponent(location.hash.slice(1));
const example = /^example-([a-z0-9-]+)$/.exec(job)?.[1];
const files = name => example ? `../examples/${example}-${name}` : `../api/jobs/${encodeURIComponent(job)}/files/${name}`;
const clock = t => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, '0')}`;
const esc = t => String(t ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

// --- Scene ----------------------------------------------------------------------------------
const vp = $('vp'), renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(devicePixelRatio);
vp.append(renderer.domElement);
const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(45, 1, 0.1, 2000);
cam.up.set(0, 0, 1); cam.position.set(70, -80, 55);
const controls = new OrbitControls(cam, renderer.domElement);
controls.target.set(0, 0, 4);
scene.add(new THREE.HemisphereLight('#ffffff', '#8a8f99', 1.6));
const sun = new THREE.DirectionalLight('#ffffff', 1.4); sun.position.set(30, -40, 60); scene.add(sun);
let grid;
const line = new THREE.LineBasicMaterial({ transparent: true, opacity: 0.5 });
const groups = Object.fromEntries(['structure', 'targets', 'cameras', 'object', 'motion'].map(k => { const g = new THREE.Group(); scene.add(g); return [k, g]; }));
const S = { stage: 'Acquire', layers: { structure: true, treatments: true }, bots: 'all' };

let queued = false;
function render() {
  if (queued) return;
  queued = true;
  requestAnimationFrame(() => { queued = false; motionLayer.tick(groups.motion); renderer.render(scene, cam); });
}
function resize() { const r = vp.getBoundingClientRect(); renderer.setSize(r.width, r.height); cam.aspect = r.width / Math.max(1, r.height); cam.updateProjectionMatrix(); render(); }
addEventListener('resize', resize);
controls.addEventListener('change', render);

// Fixed cameras of the submitted installation: product model and a short frustum.
function cameras() {
  for (const c of install.cameras) {
    const { x, y, z, p } = basis(c), model = sensor(c.product_id);
    model.applyMatrix4(new THREE.Matrix4().makeBasis(z, x.clone().negate(), y.clone().negate()));
    model.position.copy(p); groups.cameras.add(model);
    const k = corners(c, 6), pts = k.flatMap((q, i) => [p, q, q, k[(i + 1) % 4]]);
    groups.cameras.add(new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(pts), line));
  }
}

// The object, as the Judge's surface samples (evaluation side, shown after the run), by coverage.
async function object() {
  const r = await fetch(files('coverage-points.bin')).catch(() => null);
  if (!r?.ok) return null;
  const a = new Float32Array(await r.arrayBuffer()), n = a.length / 4, pos = new Float32Array(3 * n), col = new Float32Array(3 * n);
  const bins = new Uint8Array(n);
  for (let i = 0; i < n; i++) {
    pos.set(a.subarray(4 * i, 4 * i + 3), 3 * i);
    const d = a[4 * i + 3];
    bins[i] = d <= 3 ? 0 : d <= 100 ? 1 : 2;
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('color', new THREE.BufferAttribute(col, 3));
  g.userData.bins = bins;
  colorCoverage(g);
  groups.object.add(new THREE.Points(g, new THREE.PointsMaterial({ size: 3, sizeAttenuation: false, vertexColors: true })));
  g.computeBoundingSphere();
  return g.boundingSphere;
}

function colorCoverage(g) {
  const tone = ['--good', '--warn', '--bad'].map(k => new THREE.Color(css(k)));
  const colors = g.attributes.color;
  g.userData.bins.forEach((bin, i) => tone[bin].toArray(colors.array, 3 * i));
  colors.needsUpdate = true;
}

// Repaint baked vertex colours without refetching data or resetting the clock or orbit.
followTheme(() => {
  scene.background = new THREE.Color(css('--canvas'));
  if (grid) { scene.remove(grid); grid.dispose(); }
  grid = new THREE.GridHelper(80, 20, css('--faint'), css('--grid'));
  grid.rotation.x = Math.PI / 2;
  scene.add(grid);
  line.color.set(css('--violet'));
  for (const cloud of groups.object.children) colorCoverage(cloud.geometry);
  if (motion.data) {
    groups.motion.userData.m = null; // invalidate the motion layer's cached path colours
    motionLayer.update(groups.motion, S);
  }
  render();
});

// --- Controls ---------------------------------------------------------------------------------
function legend(m, hasObject) {
  const n = m.collisions.length, avoided = Array.isArray(m.avoided) ? m.avoided.length : null;
  $('legend').innerHTML = [
    '<span><i style="background:var(--ground)"></i>Ground robot · path, scan stances, scanner fan</span>',
    '<span><i style="background:var(--drone)"></i>Drone · path, captures, sensor frustum</span>',
    '<span><i style="background:var(--cam)"></i>Fixed cameras (find the object)</span>',
    '<span><i style="background:var(--ink)"></i>Surveyed wall targets (pose fixes)</span>',
    hasObject ? '<span><i style="background:var(--good)"></i>Object within 3 mm · <i style="background:var(--warn)"></i>3–100 mm · <i style="background:var(--bad)"></i>missed</span>' : '',
    `<span><i style="background:var(--bad)"></i>${m._detector ? `${n} contact${n === 1 ? '' : 's'}` : 'No contact detector in this run'}${avoided != null ? ` · ${avoided} avoidance stop${avoided === 1 ? '' : 's'}` : ''}</span>`,
    '<p>The simulator\'s record of where each vehicle went, not what the robots estimated.</p>',
  ].join('');
  const gap = m.ground_drone_min_m;
  $('facts').innerHTML = [`<b>${m.vehicles.length}</b> vehicles`, `<b>${clock(duration())}</b> simulated`, gap != null ? `closest ground–drone <b>${gap.toFixed(1)} m</b>` : ''].filter(Boolean).join(' · ');
}

function wire(m) {
  for (const v of m.vehicles) $('bots').insertAdjacentHTML('beforeend', `<option value="${esc(v.id)}">${esc(v.id)} only</option>`);
  $('bots').insertAdjacentHTML('beforeend', '<option value="none">No paths</option>');
  $('play').addEventListener('click', () => play());
  $('scrub').addEventListener('input', e => { play(false); seek(duration() * e.target.value / 1000); });
  $('speed').addEventListener('change', e => { motion.speed = +e.target.value; });
  $('bots').addEventListener('change', e => { S.bots = e.target.value; motionLayer.update(groups.motion, S); render(); });
  $("big").addEventListener("change", e => { motion.scale = e.target.checked ? 3 : 1; render(); });
  onMotion(() => {
    $('play').textContent = motion.playing ? '❚❚' : '▶';
    $('scrub').value = String(Math.round(1000 * motion.t / (duration() || 1)));
    $('clock').textContent = `${clock(motion.t)} / ${clock(duration())}`;
    render();
  });
}

// Open on the object (or, without it, every vehicle sample), seen from the south-east.
function frame(m, sphere) {
  const b = new THREE.Box3();
  for (const v of m.vehicles) for (const q of v.samples) b.expandByPoint(new THREE.Vector3(...q.p));
  if (sphere) b.expandByPoint(sphere.center);
  const c = sphere ? sphere.center.clone() : b.getCenter(new THREE.Vector3());
  const r = sphere ? Math.max(14, sphere.radius * 4) : Math.max(8, b.getSize(new THREE.Vector3()).length() / 2);
  controls.target.copy(c);
  cam.position.copy(c).add(new THREE.Vector3(0.8, -1.1, 0.75).normalize().multiplyScalar(r * 2.2));
  controls.update();
}

async function cloudView() {
  document.querySelector('.rp').classList.add('setup');
  document.querySelector('footer').hidden = true;
  $('mode').textContent = 'Measured cloud';
  $('legend').textContent = 'Simulated measurements in metres · Drag to orbit · Scroll to zoom';
  for (const box of document.querySelectorAll('[data-layer]')) {
    box.checked = false;
    groups[box.dataset.layer].visible = false;
  }
  resize();
  try {
    const response = await fetch(files('scan.ply'));
    if (!response.ok || !response.body) throw Error('Cloud unavailable.');
    let shown = -1;
    const { xyz, total } = await sampleCloud(response.body, fraction => {
      const percent = Math.floor(100 * fraction);
      if (shown !== percent) $('msg').textContent = `Loading cloud · ${percent}%`;
      shown = percent;
    });
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.BufferAttribute(xyz, 3));
    geometry.computeBoundingSphere();
    scene.add(new THREE.Points(geometry, new THREE.PointsMaterial({ size:2, sizeAttenuation:false, color:css('--blue') })));
    const { center, radius } = geometry.boundingSphere;
    controls.target.copy(center);
    cam.position.copy(center).add(new THREE.Vector3(1, -1, 0.7).normalize().multiplyScalar(Math.max(1, 3 * radius)));
    controls.update();
    $('facts').textContent = `${(xyz.length / 3).toLocaleString()} of ${total.toLocaleString()} points`;
    $('msg').remove();
    render();
  } catch (error) { $('msg').textContent = error.message; }
}

async function boot() {
  $('jobid').textContent = job; $('back').href = '../#' + encodeURIComponent(job);
  resize();
  structure.update(groups.structure, S, {}, render);
  treatments.update(groups.targets, S);
  cameras();
  if (window.parent !== window) {
    $('back').hidden = true;
    $('jobid').hidden = true;
  }
  for (const box of document.querySelectorAll('[data-layer]')) {
    box.onchange = () => { groups[box.dataset.layer].visible = box.checked; render(); };
  }
  const mode = new URLSearchParams(location.search).get('view');
  if (mode === 'cloud' && job) return cloudView();
  if (mode === 'setup') {
    document.querySelector('.rp').classList.add('setup');
    document.querySelector('footer').hidden = true;
    $('mode').textContent = 'Installation';
    $('msg').remove();
    $('facts').textContent = install.cameras.length + ' fixed cameras';
    $('legend').innerHTML = treatments.legend(S).join('') + '<p>Drag to orbit · scroll to zoom · right-drag to pan</p>';
    resize();
    return;
  }
  if (!job) { $('msg').textContent = 'No job named. Open the replay from a finished run.'; return; }
  const [m, sphere] = await Promise.all([fetch(files('motion.json')).then(r => (r.ok ? r.json() : null)).catch(() => null), object()]);
  if (!setMotion(m)) { $('msg').textContent = 'This run has no motion record.'; render(); return; }
  $('msg').remove();
  motionLayer.update(groups.motion, S);
  $('coverage').hidden = !sphere;
  legend(motion.data, !!sphere);
  wire(motion.data);
  frame(motion.data, sphere);
  motion.scale = 3;
  seek(0); play(true);
  window.__replay = { motion, scene };
}
boot();
