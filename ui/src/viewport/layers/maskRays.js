// S1 hangar frame in metres, shared dimensions with structure.frameBox.
// Render the measured mask at full resolution across wall seams and the floor.
import * as THREE from 'three';
import { loadMask } from '../../api.js';
import { basis } from './frusta.js';

const color = '#16b8df';
const X = 40, Y = 36, ridge = 31, rise = 7;

function silhouette(cam, mask, step) {
  const { x, y, z, p } = basis(cam), k = cam.intrinsics;
  const [height, width] = mask.shape;
  const texture = new THREE.DataTexture(mask.data, width, height, THREE.RedFormat);
  texture.needsUpdate = true;
  const geometry = new THREE.BoxGeometry(2 * X, 2 * Y, ridge).translate(0, 0, ridge / 2);
  const material = new THREE.ShaderMaterial({
    side: THREE.DoubleSide, transparent: true, depthWrite: false, forceSinglePass: true,
    uniforms: {
      maskTex: { value: texture }, origin: { value: p }, tint: { value: new THREE.Color(color) },
      axes: { value: new THREE.Matrix3().set(...x, ...y, ...z) },
      focal: { value: k.focal_m / k.pixel_pitch_m },
      principal: { value: new THREE.Vector2(k.cx_px ?? k.width_px / 2, k.cy_px ?? k.height_px / 2) },
      extent: { value: new THREE.Vector2(width * step, height * step) },
      roof: { value: new THREE.Vector2(ridge, rise / Y) },
    },
    vertexShader: `
      varying vec3 world;
      void main() {
        world = position;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
      }`,
    fragmentShader: `
      varying vec3 world;
      uniform sampler2D maskTex;
      uniform vec3 origin, tint;
      uniform mat3 axes;
      uniform vec2 principal, extent, roof;
      uniform float focal;
      void main() {
        if (world.z >= roof.x - abs(world.y) * roof.y) discard;
        vec3 ray = axes * (world - origin);
        if (ray.z <= 0.) discard;
        vec2 pixel = (principal + focal * ray.xy / ray.z) / extent;
        if (any(lessThan(pixel, vec2(0.))) || any(greaterThanEqual(pixel, vec2(1.)))) discard;
        // Only 1 means changed. Zero is background and 255 means no reading.
        if (abs(texture2D(maskTex, pixel).r * 255. - 1.) > .5) discard;
        gl_FragColor = vec4(tint, .94);
        #include <colorspace_fragment>
      }`,
  });
  const mesh = new THREE.Mesh(geometry, material);
  mesh.renderOrder = 3;
  return mesh;
}

function rays(cam, mask, step, count) {
  const { x, y, z, p } = basis(cam), k = cam.intrinsics;
  const scale = k.pixel_pitch_m / k.focal_m;
  const cx = k.cx_px ?? k.width_px / 2, cy = k.cy_px ?? k.height_px / 2;
  const box = new THREE.Box3(new THREE.Vector3(-X, -Y, 0), new THREE.Vector3(X, Y, ridge));
  const points = [], stride = Math.ceil(count / 48);
  let seen = 0;
  mask.data.forEach((value, i) => {
    if (value !== 1 || seen++ % stride) return;
    const u = (i % mask.shape[1] + 0.5) * step;
    const v = (Math.floor(i / mask.shape[1]) + 0.5) * step;
    const dir = z.clone().addScaledVector(x, (u - cx) * scale).addScaledVector(y, (v - cy) * scale).normalize();
    const end = new THREE.Ray(p, dir).intersectBox(box, new THREE.Vector3());
    if (end && end.z < ridge - Math.abs(end.y) * rise / Y) points.push(p, end);
  });
  return new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(points),
    new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.13, depthWrite: false }));
}

export function legend(group) {
  return group.visible ? [`<span><i style="background:${color}"></i>Camera ${group.userData.number} · ${group.userData.label}</span>`] : [];
}

// Built mask meshes per camera, kept while the envelope stays the same, so stepping cameras on the
// run timeline swaps meshes instead of refetching and rebuilding them (that was a ~110 ms hitch).
const cache = { env: null, key: '', byCam: new Map() };
function dispose(o) { o.geometry.dispose(); o.material.uniforms?.maskTex.value.dispose(); o.material.dispose(); }
function reset(S, D) {
  const key = [S.caseName, S.placement, D.pose?.run_id].join('/');
  if (cache.env === D.env && cache.key === key) return;
  for (const p of cache.byCam.values()) p.then(r => r.objs.forEach(dispose));
  cache.byCam.clear(); cache.env = D.env; cache.key = key;
}
function build(camera, S, D) {
  if (!cache.byCam.has(camera.id)) cache.byCam.set(camera.id, (async () => {
    if (!D.env || !D.meas?.cameras.includes(camera.id)) return { objs: [], label: 'mask unavailable' };
    const mask = await loadMask(S.caseName, S.placement, encodeURIComponent(camera.id), D.pose?.run_id);
    if (!mask) return { objs: [], label: 'mask unavailable' };
    const count = mask.data.reduce((n, value) => n + (value === 1), 0);
    const objs = count ? [rays(camera, mask, D.meas.downsample, count), silhouette(camera, mask, D.meas.downsample)] : [];
    return { objs, label: count.toLocaleString('en-US') + ' changed pixels' + (count ? ' · wall and floor projection' : '') };
  })());
  return cache.byCam.get(camera.id);
}

function markerAt(camera) {
  const marker = new THREE.Mesh(new THREE.SphereGeometry(0.65), new THREE.MeshBasicMaterial({ color, depthTest: false }));
  marker.position.set(...camera.pose.position);
  marker.renderOrder = 10; marker.userData.marker = true;
  return marker;
}
const warm = async (S, D) => { for (const c of D.layout?.inst?.cameras ?? []) await build(c, S, D); };

export async function update(group, S, D, repaint) {
  const camera = S.stage === 'Envelope' && S.selCam != null ? D.layout?.inst?.cameras[S.selCam] : null;
  if (group.userData.camera === camera && group.userData.env === D.env) return;
  reset(S, D);
  for (const child of [...group.children]) { group.remove(child); if (child.userData.marker) dispose(child); }
  const frame = group.userData = { camera, env: D.env, number: S.selCam + 1, label: 'loading mask…' };
  group.visible = !!camera;
  if (!camera) return;
  group.add(markerAt(camera));
  const r = await build(camera, S, D);
  if (frame !== group.userData) return;
  frame.label = r.label;
  if (r.objs.length) group.add(...r.objs);
  repaint();
  warm(S, D); // the other cameras, so the timeline's next steps are instant
}
