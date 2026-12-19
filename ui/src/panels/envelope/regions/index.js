import { facts, marker, calc } from '../../../inspector/index.js';
import { view } from '../../../viewport/scene.js';
import { note, esc, table, n0, n1, n2, pct } from '../../../format.js';
import { envelopeStale } from '../../../data.js';

const size = r => r.bbox_max_m.map((v,i) => v - r.bbox_min_m[i]);
const share = v => v == null ? 'Not reported' : pct(v * 100, 2);
const truth = () => marker('Offline truth · Judge score.json · sampled object surface', 'measured');
const handoff = () => marker('System handoff · envelope.json', 'derived');

function metrics(s, m) {
  let html = '';
  if (s?.surface_retained != null) {
    html += '<div class="badges"><span class="badge state warn">Offline truth</span></div>';
    html += facts([
      ['Surface retained', share(s.surface_retained), '', truth()],
      ['Candidate ÷ true cells', n2(s.candidate_to_surface_cells ?? s.candidate_to_true_volume), '×', calc('Candidate cells ÷ distinct sampled object-surface cells inside the grid. Judge score.json')],
    ]);
    html += note('Retained = candidate or unresolved samples ÷ sampled surface above the floor. True cells are distinct grid cells touched by surface samples.');
  } else if (s?.false_positive_m3 != null) {
    html += '<div class="badges"><span class="badge state warn">Offline truth</span></div>';
    html += facts([['False positives', n2(s.false_positive_m3), 'm³', marker('Offline truth · Judge score.json · empty scene', 'measured')]]);
  } else {
    html += note('Offline truth score unavailable for this run.');
  }
  html += facts([['Unresolved', n2(m.volumes_m3.unresolved), 'm³', handoff()]]);
  return html;
}

export default {
  results(el, { D, state, set, tip }) {
    const m = D.env?.meta;
    if (!m) { el.insertAdjacentHTML('beforeend', note('No envelope available. Run a case or load a saved run in Sim.')); return; }
    let html = note(esc(state.caseName + '/' + state.placement + ' · ' + m.installation) +
      ' · ' + esc(m.grid.pitch_m) + ' m pitch');
    if (envelopeStale()) html += '<div class="banner warn">Stale layout · results belong to the saved installation. Rerun for the active layout.</div>';
    if (D.exposureError) html += note(esc(D.exposureError));
    html += metrics(D.score, m);
    if (m.recovery_reason) html += note(esc(m.recovery_reason));
    html += '<h3>Candidate regions · ' + n0(m.regions.length) + '</h3>';
    if (D.score?.regions_touching_object != null) {
      html += note('Offline truth · ' + n0(D.score.regions_touching_object) + ' of ' + n0(m.regions.length) + ' regions touch sampled object surface.');
    }
    if (state.region) {
      const r = state.region;
      html += facts([['Centroid XYZ', r.centroid_m.map(n2).join(', '), 'm'],
        ['Size XYZ', size(r).map(n2).join(' × '), 'm']]);
    }
    html += table(['Region','Cells','m³','Support'], m.regions.map(r => ['<button class="region">' + n0(r.id) + '</button>', n0(r.cells), n2(r.volume_m3), n1(r.mean_support)]));
    el.insertAdjacentHTML('beforeend', html);
    el.querySelectorAll('.region').forEach((btn,i) => {
      const r = m.regions[i], row = btn.closest('tr');
      row.className = r === state.region ? 'click sel' : 'click';
      tip(btn, 'Focus region ' + r.id + ' and inspect its dimensions.', 'left');
      row.onclick = () => {
        state.env.candidate = true;
        set({ region: r, layers: { ...state.layers, envelope: true } }, 'data', 'view');
        view.focus(r.centroid_m, Math.hypot(...size(r)));
      };
    });
  },
};
