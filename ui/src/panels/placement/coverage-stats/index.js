import { facts, calc } from '../../../inspector/index.js';
import { D } from '../../../data.js';
import { state } from '../../../state.js';
import { fmtStat, esc, label, table, note, n0, pct } from '../../../format.js';
import { drill } from '../../../shell/sec/drill.js';

function complete(a) {
  return a?.status?.length && a.views?.length === a.status.length && a.sep60?.length === a.status.length;
}

export function recount(b) {
  const A = b.arrays;
  if (!complete(A)) return null;
  let den = 0, g1 = 0, g2 = 0, g3 = 0, gr = 0, sep = 0;
  const need = b.cov.min_views_required;
  for (let f = 0; f < A.status.length; f++) {
    if (A.status[f] !== 0) continue;
    den++; const v = A.views[f];
    if (v >= 1) g1++; if (v >= 2) g2++; if (v >= 3) g3++; if (v >= need) gr++; if (A.sep60[f]) sep++;
  }
  if (!den) return null;
  return { den, g1, g2, g3, gr, sep, blind: den - g1 };
}

const requiredShare = r => r ? pct(100 * r.gr / r.den) : '–';
// Sidebar audit 12/18: method and the stated table are a drilldown; a recount mismatch stays in view.
function method(cov, r) {
  const g = cov.grid, need = cov.min_views_required, mism = r.den !== cov.denominator_cells;
  const warn = mism ? note(`<span class="fail">Recount ${n0(r.den)} differs from the stated denominator ${n0(cov.denominator_cells)}.</span>`) : '';
  const methodNote = note(`Denominator ${n0(cov.denominator_cells)} in-volume cells${mism ? ` <span class="fail">(recount ${n0(r.den)} differs)</span>` : ' (recount agrees)'}, pitch ${g.pitch_m} m, grid ${g.shape.join(' × ')}, crane bridge x ${cov.crane_x_m ?? 'not modelled'} m, minimum ${need} views per cell. Overlapping views count once. Figures recounted here from the cell arrays; stated values below come from coverage.json.`);
  const rows = Object.entries(cov.stats ?? {}).filter(([, v]) => ['number', 'string', 'boolean'].includes(typeof v)).map(([k, v]) => [esc(label(k)), fmtStat(k, v)]);
  return warn + drill('plc.sum.stated', 'Method and stated values', methodNote + table(['Stated', 'Value'], rows));
}

// From the left Layout table (project lead 12/18: data goes right): the active layout's design figures.
function design() {
  const s = D.index?.design_summary?.[state.layout];
  if (!s) return '';
  const blocker = s.blockers_top3?.[0]?.part;
  return facts([['GSD p95', s.gsd_p95_mm == null ? '–' : s.gsd_p95_mm.toFixed(1), 'mm', ''], ['Worst blocker', blocker ? esc(blocker.replace(/_/g, ' ')) : '–', '', '']]);
}

export default {
  results(el) {
    const b = D.layout, cov = b?.cov;
    if (!cov) { el.insertAdjacentHTML('beforeend', note('No coverage.json for this layout yet.')); return; }
    const r = recount(b), need = cov.min_views_required;
    if (!r) return el.insertAdjacentHTML('beforeend', note('Cell arrays unavailable or no included cells. Recount unavailable.'));
    el.insertAdjacentHTML('beforeend', facts([
      [`≥ ${need} views (required)`, requiredShare(r), '', calc('Cells meeting required views ÷ included cells × 100')],
      ['≥ 1 view', r ? pct(100 * r.g1 / r.den) : '–', '', calc('Cells with at least one view ÷ included cells × 100')],
      ['Blind cells', r ? n0(r.blind) : '–', r ? `of ${n0(r.den)}` : '', calc('Included cells minus cells with at least one view')],

    ]));
    el.insertAdjacentHTML('beforeend', method(cov, r) + drill('placement.angle', 'Angular separation', facts([['Views ≥ 60° apart', r ? pct(100 * r.sep / r.den) : '–', '', calc('Cells with separated views ÷ included cells × 100')]])));
    el.insertAdjacentHTML('beforeend', design());
  },
};
