// Envelope › Sensors, native additions: modality filter and optics fit of the installed cameras.
import { state, set } from '../../state.js';
import { D } from '../../data.js';
import { installedCamera, hfov, vfov, gsdAt } from '../../format.js';
import { seg, kv, bars, empty, esc, f1 } from './kit.js';
import { drill } from './drill.js';
import { showcaseButton } from '../showcase/index.js';

const SENSING = ['area-camera', 'photogrammetry-camera', 'stereo-depth', 'tracking-camera'];
export function modality() {
  const subs = [...new Set((D.catalog?.products ?? []).filter(p => p.kind === 'sensor' && SENSING.includes(p.subtype)).map(p => p.subtype))];
  if (!subs.length) return empty('No camera modalities in the catalogue.');
  return seg('mod', subs.map(s => [s, { 'area-camera': 'Area', 'photogrammetry-camera': 'Photogrammetry', 'stereo-depth': 'Stereo', 'tracking-camera': 'Tracking' }[s] ?? s]), state.modality).replace('<div class="seg"', '<div class="seg" data-hint="Filters the shortlist to one sensing method"');
}
modality.wire = el => el.addEventListener('click', e => { const b = e.target.closest('[data-v]'); if (b) set({ modality: b.dataset.v, selProduct: null, selCam: null }, 'data', 'select'); });

// GSD at the hangar's working ranges and field of view, per installed camera.
export function fit() {
  const cams = D.layout?.inst?.cameras ?? [];
  if (!cams.length) return empty('No installation for this layout.');
  const c = cams[state.selCam] ?? cams[0], i = c.intrinsics;
  const { key, name, mount } = installedCamera(c, D.catalog);
  const ranges = [10, 25, 50, 80];
  return showcaseButton('cameras') + kv([['Camera', esc(mount), '', 'Selected camera (click a frustum), else the first'], ['Product', c.product_id ? `<span data-card="product:${esc(key)}">${esc(name)}</span>` : '–', ''], ['At 25 m', f1(gsdAt(i, 25)), 'mm/px'], ['Field of view', `${f1(hfov(i))} × ${f1(vfov(i))}`, '°', 'Horizontal × vertical angle the lens sees']])
    + drill('camera.range', 'Resolution by distance', bars(ranges.map(r => ({ l: r + ' m', v: gsdAt(i, r), max: gsdAt(i, ranges.at(-1)), txt: f1(gsdAt(i, r)), hint: 'Ground sample distance: object size of one pixel at this range' })), { unit: 'mm/px', head: ['Range', 'GSD'] }));
}
