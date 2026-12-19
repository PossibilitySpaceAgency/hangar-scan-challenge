import { facts } from '../../../inspector/index.js';
import { table, note, n0, n2, pct } from '../../../format.js';

export default {
  results(el, { D, state }) {
    const bounds = D.site?.map_bounds_m;
    const c = D.layout?.cov;
    const site = state.sweep ? null : D.site?.search_volume?.[state.layout];
    let html = bounds ? table(['Map', 'Min (m)', 'Max (m)'], ['X','Y','Z'].map((axis, i) =>
      [axis, n2(bounds.min[i]), n2(bounds.max[i])])) + note(n0(D.site.triangles) + ' triangles · part labels unavailable') : note('Map unavailable · reference frame only');
    if (c) {
      html += volume(c, site);
    } else html += note('No coverage study loaded.');
    html += note('Floor Z = 0 m · <a href="https://github.com/PossibilitySpaceAgency/GMR/blob/main/docs/design.md#test-suite" target="_blank" rel="noopener">Test suite</a>');
    el.insertAdjacentHTML('beforeend', html);
  },
};

function volume(c, site) {
  let html = note('Design grid · ' + c.grid.pitch_m + ' m pitch');
  const n = c.denominator_cells ?? site?.denominator_cells;
  const roof = c.stats?.cells_roof_cavity ?? site?.cells_roof_cavity;
  const v = c.grid.pitch_m ** 3;
  if (c.synthetic) html += note('Synthetic grid fixture');
  html += facts([['Search volume', n0(n * v), 'm³'], ['Included cells', n0(n)]]);
  if (roof != null) html += facts( [['Roof cavity', n0(roof * v), 'm³'], ['Share of search cells', pct(100 * roof / n)]]);
  if (c.stats?.structure_margin_m != null) html += note('Structure margin · ' + c.stats.structure_margin_m + ' m');
  return html;
}
