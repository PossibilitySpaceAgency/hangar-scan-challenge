// The running scan, drawn as it lands (src/live.js): scan targets by platform, Spot's planned
// stations (filled once scanned), each drone's legs (bright once flown, by capture count) and the
// fused cloud once written. System-side files only; cleared when the finished run takes over.
import * as THREE from 'three';
import { live } from '../../live.js';
import { role } from '../../shell/sec/run.js';

const css = k => new THREE.Color(getComputedStyle(document.documentElement).getPropertyValue(k).trim() || '#888');
const points = (xyz, color, size, opacity = 1) => {
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(xyz, 3));
  return new THREE.Points(g, new THREE.PointsMaterial({ color, size, sizeAttenuation: false, transparent: opacity < 1, opacity, depthWrite: opacity === 1 }));
};
const lines = (segs, color, opacity) => {
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(segs, 3));
  return new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color, transparent: true, opacity, depthWrite: false }));
};

function targets(t) {
  const by = { ground: [], drone: [], explore: [] };
  for (const p of t.patches ?? []) (by[role(p)] ?? by.explore).push(...p.centroid_m);
  const col = { ground: css('--ground'), drone: css('--drone'), explore: css('--warn') };
  return Object.entries(by).filter(([, v]) => v.length).map(([k, v]) => points(v, col[k], 5, 0.8));
}

function stations(plan, scanned) {
  const st = plan.meta?.stations ?? [], c = css('--ground'), out = [];
  if (!st.length) return out;
  const route = st.flatMap((s, i) => (i ? [...st[i - 1].xyz, ...s.xyz] : []));
  out.push(lines(route, c, 0.5));
  out.push(points(st.slice(0, scanned).flatMap(s => s.xyz), c, 11));
  out.push(points(st.slice(scanned).flatMap(s => s.xyz), c, 8, 0.35));
  return out;
}

function legs(plan, caps) {
  const fleet = plan.meta?.fleet ?? [], c = css('--drone'), out = [];
  fleet.forEach((list, i) => {
    let n = caps[`drone-${i}`] ?? 0;
    const done = [], todo = [], heads = [];
    for (const leg of list) {
      const seg = (leg.path ?? []).flatMap((p, k, a) => (k ? [...a[k - 1], ...p] : []));
      const flown = n > 0;
      (flown ? done : todo).push(...seg);
      if (leg.action === 'scan' && flown) { n--; heads.push(...leg.path.at(-1)); }
    }
    out.push(lines(todo, c, 0.12), lines(done, c, 0.7), points(heads, c, 5));
  });
  return out;
}

function cloud(p) {
  const n = p.length / 5, xyz = new Float32Array(3 * n);
  for (let i = 0; i < n; i++) xyz.set(p.subarray(5 * i, 5 * i + 3), 3 * i);
  return [points(xyz, css('--ink'), 2, 0.85)];
}

export function update(group) {
  group.traverse(o => { o.geometry?.dispose(); o.material?.dispose?.(); });
  group.clear();
  const d = live.data;
  group.visible = !!(live.job || live.points);
  if (!group.visible) return;
  if (d['scan_targets.json'] && !live.points) group.add(...targets(d['scan_targets.json']));
  if (d['ground-plan.json']) group.add(...stations(d['ground-plan.json'], live.obs.ground ?? 0));
  if (d['drone-plan.json']) group.add(...legs(d['drone-plan.json'], live.obs.drone ?? {}));
  if (live.points) group.add(...cloud(live.points));
}

// Frame the scan area once per job as targets, then Spot's stations land (drone legs climb high
// and would pull the view away). Returns [centre, span] when the view should move, else null.
let framed = '';
export function frame(group) {
  const d = live.data, key = `${live.job}:${!!d['scan_targets.json']}:${!!d['ground-plan.json']}`;
  if (!live.job || !group.children.length || key === framed) return null;
  framed = key;
  const s = new THREE.Box3().setFromObject(group).getBoundingSphere(new THREE.Sphere());
  return [s.center.toArray(), s.radius * 1.4];
}
