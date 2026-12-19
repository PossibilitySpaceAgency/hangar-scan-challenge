// Score heatmap: every Judge surface sample of the selected run, coloured by distance to the
// nearest scan point: within 3 mm (scored), 3 to 100 mm (seen but not to spec), beyond 100 mm or
// never seen. Evaluation truth (D25). state.heatmapSource 'ground' colours the same samples by the
// ground robot's points alone (the director's cut before/after), when the map has them.
import * as THREE from 'three';
import { cmap } from '../../coverageMap.js';

const css = k => new THREE.Color(getComputedStyle(document.documentElement).getPropertyValue(k).trim() || '#888');
export const BANDS = [['--good', 'within 3 mm'], ['--warn', '3 to 100 mm'], ['--bad', 'missed (over 100 mm)']];
const band = d => (d <= 3 ? 0 : d <= 100 ? 1 : 2);

export function update(group, S) {
  group.visible = S.stage === 'Score' && !!cmap.xyz && S.heatmap !== false;
  const dist = S.heatmapSource === 'ground' && cmap.distGround ? cmap.distGround : cmap.dist;
  if (group.userData.src === cmap.xyz && group.userData.dist === dist) return;
  if (group.userData.src === cmap.xyz && cmap.xyz) { paint(group.children[0].geometry, dist); group.userData.dist = dist; return; }
  group.traverse(o => { o.geometry?.dispose(); o.material?.dispose(); });
  group.clear();
  Object.assign(group.userData, { src: cmap.xyz, dist });
  if (!cmap.xyz) return;
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(cmap.xyz, 3));
  paint(g, dist);
  g.computeBoundingSphere();
  group.add(new THREE.Points(g, new THREE.PointsMaterial({ vertexColors: true, size: 3, sizeAttenuation: false })));
}
function paint(g, dist) {
  const cols = BANDS.map(([k]) => css(k)), col = new Float32Array(dist.length * 3);
  dist.forEach((d, i) => { const c = cols[band(d)]; col[3 * i] = c.r; col[3 * i + 1] = c.g; col[3 * i + 2] = c.b; });
  g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
}
export const sphere = group => group.children[0]?.geometry.boundingSphere ?? null;
export const legend = S => (S.stage === 'Score' && cmap.xyz && S.heatmap !== false ? BANDS.map(([k, l]) => `<span><i style="background:var(${k})"></i>${l}</span>`) : []);
