import { field } from './fields.js';
export const n0 = v => v == null ? '–' : Math.round(v).toLocaleString('en-US');
export const n1 = v => v == null ? '–' : (+v).toFixed(1);
export const n2 = v => v == null ? '–' : (+v).toFixed(2);
export const pct = (v, d = 1) => v == null ? '–' : (+v).toFixed(d) + ' %';
export const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);

// Generic scalar formatting for a stats key, using unit suffixes in the key name.
const isFraction = (key, v) => /frac|fraction|ratio/.test(key) && v <= 1;
export function fmtStat(key, v) {
  if (typeof v === 'boolean') return v ? 'yes' : 'no';
  if (typeof v === 'string') return esc(v);
  if (typeof v !== 'number') return '–';
  if (/_pct$|percent/.test(key)) return pct(v, 2);
  if (isFraction(key, v)) return pct(v * 100, 2);
  if (/_mm$/.test(key)) return n2(v) + ' mm';
  if (/_m3$/.test(key)) return n0(v) + ' m³';
  if (/_m2$/.test(key)) return n1(v) + ' m²';
  if (/_m$/.test(key)) return n2(v) + ' m';
  return Number.isInteger(v) ? n0(v) : n2(v);
}
export const label = key => field(key).label;

export function hfov(intr) { // degrees, from pinhole intrinsics
  const p = intr.pixel_pitch_m, f = intr.focal_m;
  const l = Math.atan((intr.cx_px ?? intr.width_px / 2) * p / f), r = Math.atan((intr.width_px - (intr.cx_px ?? intr.width_px / 2)) * p / f);
  return (l + r) * 180 / Math.PI;
}
export function vfov(intr) {
  const p = intr.pixel_pitch_m, f = intr.focal_m;
  const t = Math.atan((intr.cy_px ?? intr.height_px / 2) * p / f), b = Math.atan((intr.height_px - (intr.cy_px ?? intr.height_px / 2)) * p / f);
  return (t + b) * 180 / Math.PI;
}
export const gsdAt = (intr, range) => range * intr.pixel_pitch_m / intr.focal_m * 1000; // mm per pixel at range m

export const table = (head, rows, { cls = [] } = {}) =>
  `<table>${head ? `<tr>${head.map(h => `<th>${h}</th>`).join('')}</tr>` : ''}${rows.map((r, i) => `<tr class="${cls[i] ?? ''}">${r.map(c => `<td>${c}</td>`).join('')}</tr>`).join('')}</table>`;
export const note = t => `<p class="note">${t}</p>`;

// Local compass only. Keep the artifact id because several cameras can share a quadrant.
export function cameraName(camera) {
  const [x, y] = camera.pose.position;
  const quadrant = (y > 0 ? 'N' : y < 0 ? 'S' : '') + (x > 0 ? 'E' : x < 0 ? 'W' : '');
  return (quadrant || 'Centre') + ' Cam · ' + camera.id;
}

// Installation IDs distinguish lens variants from the base catalogue model.
export function installedCamera(camera, catalog) {
  const id = camera.product_id;
  const key = catalog?.optics?.optics?.find(mode => mode.id === id)?.product ?? id;
  const product = catalog?.products?.find(p => p.id === key);
  const name = product?.model?.split(' (')[0] ?? id ?? 'Camera';
  const mount = cameraName(camera).replace(/ Cam · (low|roof)[+-]{2}$/, ' $1');
  return { key, name, mount };
}
