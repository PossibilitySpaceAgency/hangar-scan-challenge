import { facts } from '../../../inspector/index.js';
import { note, esc, table, n2, pct, label } from '../../../format.js';
import { envelopeStale } from '../../../data.js';

const share = v => v == null ? '—' : pct(v * 100, 2);
const outcome = v => v === true ? 'pass' : v === false ? 'fail' : String(v);
const failures = s => Object.values(s.checks ?? {}).filter(v => outcome(v) === 'fail').length;

export default {
  results(el, { D, state }) {
    const s = D.score;
    if (!s) return el.insertAdjacentHTML('beforeend', note('No scored run.'));
    let html = note((s.synthetic ? 'Synthetic fixture · ' : '') + esc(state.caseName + '/' + state.placement) +
      (envelopeStale() ? ' · stale layout' : ''));
    html += table(['Check', 'Result'], Object.entries(s.checks ?? {}).map(([k,v]) => [esc(label(k)), v === true ? '<span class="pass">Pass</span>' : v === false ? '<span class="fail">Fail</span>' : esc(outcome(v))]));
    html += facts( [
      ['Surface retained', share(s.surface_retained)], ['Candidate precision', share(s.candidate_precision)],
      ['Open / search volume', share(s.open_fraction)], ['Candidate ÷ surface cells', n2(s.candidate_to_true_volume)],
      ['Candidate', n2(s.volumes_m3?.candidate ?? s.candidate_volume_m3), 'm³'],
      [`Envelope grid (${D.env?.meta.grid.pitch_m ?? '?'} m) · search m³`, n2(s.search_volume_m3)],
    ]);
    if (s.recovery_reason) html += note(esc(s.recovery_reason));
    const runs = Object.entries(D.index.cases_summary ?? {}).filter(([,r]) => r?.checks);
    runs.sort(([,a],[,b]) => failures(b) - failures(a) || (a.surface_retained ?? 1) - (b.surface_retained ?? 1));
    if (runs.length) html += table(['Suite case','Failed','Retained'], runs.map(([id,r]) => [esc(id), failures(r), share(r.surface_retained)]));
    html += note('Pass 1 only · 3 mm and 100 mm cloud coverage unavailable.');
    el.insertAdjacentHTML('beforeend', html);
  },
};
