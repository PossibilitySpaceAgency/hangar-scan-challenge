import { cameraName } from '../../../format.js';
import { D } from '../../../data.js';
import { set } from '../../../state.js';
import { n0, pct, esc } from '../../../format.js';

export default {
  results(el, { state }) {
    const cov = D.layout?.cov, cams = D.layout?.inst?.cameras;
    if (!cov?.per_camera?.length) { el.insertAdjacentHTML('beforeend', '<p class="note">No per-camera figures.</p>'); return; }
    const den = cov.denominator_cells;
    const t = document.createElement('table');
    t.innerHTML = '<tr><th>Camera</th><th>Cells seen</th><th>of search volume</th></tr>' + cov.per_camera.map(c => {
      const idx = cams?.findIndex(x => x.id === c.id) ?? -1, w = 100 * c.cells_seen / den;
      return `<tr class="click ${idx === state.selCam ? 'sel' : ''}" data-i="${idx}"><td>${esc(idx >= 0 ? cameraName(cams[idx]) : c.id)}</td><td class="bar-cell"><i style="width:${w}%"></i>${n0(c.cells_seen)}</td><td>${pct(w)}</td></tr>`;
    }).join('');
    t.querySelectorAll('tr.click').forEach(r => r.onclick = () => { const i = +r.dataset.i; set({ selCam: i < 0 || i === state.selCam ? null : i, selCell: null }, 'select', 'view'); });
    el.append(t);
  },
};
