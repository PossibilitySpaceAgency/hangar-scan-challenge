import * as THREE from 'three';

function clear(group) {
  for (const child of group.children) {
    child.geometry?.dispose();
    child.material?.dispose();
  }
  group.clear();
}

function activeReport(state, D) {
  if (state.stage === 'Envelope') return state.envView === 'truth' ? D.exposure : null;
  if (!state.layers.coverage || state.stage !== 'Coverage') return null;
  return ['model', 'modelCamera', 'hidden'].includes(state.study?.mode) ? D.exposure : null;
}

function colorIndex(i, report, state) {
  if (state.stage === 'Envelope') return envClass(i, report);
  const mode = state.study?.mode;
  const camera = state.selCam ?? 0;
  if (mode === 'modelCamera') {
    return report.mask && camera < 32 && ((report.mask[i] >>> camera) & 1) ? 2 : 4;
  }
  if (mode === 'hidden') return report.mask_without_hangar?.[i] && !report.views[i] ? 0 : 4;
  return Math.min(3, report.views[i]);
}

const palette = ['--bad', '--warn', '--good', '--blue', '--faint', '--env-cand', '--env-unres'];

// Envelope vs truth: the envelope class of the cell each true-surface sample falls in.
// Candidate and unresolved keep the surface for the scan stage; ruled out or excluded loses it.
let envRef = null;
function envClass(i, report) {
  const env = envRef;
  if (!env?.arrays.cls) return 4;
  const g = env.meta.grid, [nx, ny, nz] = g.shape, p = report.points;
  const c = [0, 1, 2].map(a => Math.floor((p[3 * i + a] - g.origin_m[a]) / g.pitch_m + 0.5));
  if (c[0] < 0 || c[1] < 0 || c[2] < 0 || c[0] >= nx || c[1] >= ny || c[2] >= nz) return 4;
  return { 2: 5, 3: 6 }[env.arrays.cls[(c[0] * ny + c[1]) * nz + c[2]]] ?? 0;
}

export function legend(state, D) {
  if (!activeReport(state, D)) return [];
  const key = (i, name) => `<span><i style="background:var(${palette[i]})"></i>${name}</span>`;
  const truth = '<span class="badge state warn">Truth · Evaluation only</span>';
  const other = key(4, 'Other samples');
  if (state.stage === 'Envelope') return [truth, key(5, 'In candidate'), key(6, 'In unresolved'), key(0, 'Ruled out: lost'), key(4, 'Outside grid')];
  if (state.study.mode === 'hidden') return [truth, key(0, 'Hidden by hangar'), other];
  if (state.study.mode === 'modelCamera') return [truth, key(2, 'Seen by selected camera'), other];
  return [truth, key(0, '0 views'), key(1, '1 view'), key(2, '2 views'), key(3, '3+ views')];
}

function addPoints(group, report, state) {
  const { points, views } = report;
  const count = Math.min(Math.floor(points.length / 3), views.length);
  const css = getComputedStyle(document.documentElement);
  const colors = palette.map(k => new THREE.Color(css.getPropertyValue(k).trim()));
  const rgb = new Float32Array(count * 3);
  for (let i = 0; i < count; i++) colors[colorIndex(i, report, state)].toArray(rgb, i * 3);
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(points.subarray(0, count * 3), 3));
  geometry.setAttribute('color', new THREE.BufferAttribute(rgb, 3));
  const material = new THREE.PointsMaterial({ size: 0.22, vertexColors: true, sizeAttenuation: true });
  group.add(new THREE.Points(geometry, material));
}

export function update(group, state, D) {
  const report = activeReport(state, D);
  group.visible = !!(report?.points && report?.views);
  const theme = document.documentElement.dataset.theme;
  envRef = D.env;
  const key = state.stage + ':' + state.study?.mode + ':' + state.selCam + ':' + state.envView + ':' + (D.env?.meta.installation ?? '');
  if (group.userData.report === report && group.userData.theme === theme && group.userData.key === key) return;
  clear(group);
  Object.assign(group.userData, { report, theme, key });
  if (group.visible) addPoints(group, report, state);
}
