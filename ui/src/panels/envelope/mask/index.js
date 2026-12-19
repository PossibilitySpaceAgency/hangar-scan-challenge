import { loadMask } from '../../../api.js';
import { note, n0, esc } from '../../../format.js';

async function preview(el, c, p, camera) {
  const mask = await loadMask(c, p, encodeURIComponent(camera));
  if (!el.isConnected) return;
  if (!mask) return el.insertAdjacentHTML('beforeend', note('Mask unavailable.'));
  const canvas = document.createElement('canvas');
  [canvas.height, canvas.width] = mask.shape;
  canvas.style.width = '100%';
  const ctx = canvas.getContext('2d');
  const image = ctx.createImageData(canvas.width, canvas.height);
  let changed = 0, missing = 0;
  mask.data.forEach((value, i) => {
    if (value === 1) changed++;
    if (value === 255) missing++;
    image.data.set(value === 1 ? [198,120,221,255] : value === 255 ? [128,136,150,255] : [14,16,20,255], i * 4);
  });
  ctx.putImageData(image, 0, 0);
  el.append(canvas);
  el.insertAdjacentHTML('beforeend', note(esc(camera) + ' · ' + n0(changed) + ' changed / ' + n0(mask.data.length) + ' px · ' + n0(missing) + ' missing'));
}

export default {
  results(el, { state, D }) {
    const cams = D.meas?.cameras ?? [];
    if (!cams.length) return el.insertAdjacentHTML('beforeend', note('Select a saved run from Input.'));
    preview(el, state.caseName, state.placement, cams.includes(state.mask) ? state.mask : cams[0]);
  },
};
