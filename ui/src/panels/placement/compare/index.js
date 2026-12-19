import { explain } from '../../../chrome/tip.js';
import { D, bundle } from '../../../data.js';
import { getJSON } from '../../../api.js';
import { recount } from '../coverage-stats/index.js';
import { n0, pct, esc, note } from '../../../format.js';

async function pricedLayout(name) {
  const layout = await bundle(name);
  if (!layout.inst?.cameras || !layout.cov?.grid) return {name};
  const counts = recount(layout);
  const id = layout.inst.assembly_id ?? layout.inst.assembly;
  const bom = D.index.assemblies?.includes(id) ? await getJSON('/api/bom/'+id+'/bom.json') : null;
  const cost = bom && bom.assembly === id && bom.total_usd ? bom : null;
  return { ...layout, counts, cost, issue:id ? 'BOM unavailable' : 'No assembly linked' };
}

function costRows(row, layouts) {
  const tiers = new Set(layouts.flatMap(b => Object.keys(b.cost?.confidence_usd ?? {})));
  const dollars = value => value == null ? '–' : value.toLocaleString('en-US',{style:'currency',currency:'USD'});
  const totals = [['Low','low'],['Base','point'],['High','high']];
  if (!layouts.some(b => b.cost)) return row('Cost', b => b.issue);
  return row('Cost',b => b.cost ? 'Priced lines' : b.issue) + totals.map(([label,key]) => row(label+' USD',b => dollars(b.cost?.total_usd?.[key]))).join('') +
    row('Unpriced lines',b => n0(b.cost?.unpriced_lines?.length)) +
    [...tiers].filter(t => t !== 'unpriced_lines' && layouts.some(b => b.cost?.confidence_usd?.[t]))
      .map(t => row(esc(t)+' USD',b => dollars(b.cost?.confidence_usd?.[t]))).join('');
}

export default {
  results(el, { state }) {
    const names = state.compare;
    if (!names.length) { el.insertAdjacentHTML('beforeend', note('Choose layouts under Layout > Compare.')); return; }
    Promise.all(names.map(pricedLayout)).then(bs => {
      if (!el.isConnected) return;
      const ok = bs.filter(b => b.counts);
      for (const b of bs.filter(b => !b.counts)) {
        el.insertAdjacentHTML('beforeend', note(esc(b.name)+' · installation or coverage unavailable, or no included cells.'));
      }
      if (!ok.length) return;
      // A row with the same value for every layout says nothing about the choice: it goes to one
      // "Same for all" line under the table (sidebar audit 12/18). Cost rows always show.
      const constant = [];
      const row = (name, f, cls = '', keep = false) => {
        const vals = ok.map(b => String(f(b, b.counts)));
        if (!keep && ok.length > 1 && vals.every(v => v === vals[0])) { constant.push(`${name} ${vals[0]}`); return ''; }
        return `<tr class="${cls}"><td>${name}</td>${vals.map(v => `<td>${v}</td>`).join('')}</tr>`;
      };
      const costRow = (name, f, cls = '') => row(name, f, cls, true);
      const gsd = b => b.cov.stats?.gsd_p95_mm;
      const same = ok.every(b => b.cov.grid.pitch_m === ok[0].cov.grid.pitch_m && b.cov.denominator_cells === ok[0].cov.denominator_cells);
      el.insertAdjacentHTML('beforeend', `<table><tr><th></th>${ok.map(b => `<th class="${b.name === state.layout ? 'sel' : ''}">${esc(b.name.replace(/_/g, ' '))}</th>`).join('')}</tr>
        ${row('Cameras', b => b.inst.cameras.length)}
        ${row('Required views', b => b.cov.min_views_required)}
        ${row('≥ required', (b, r) => pct(100 * r.gr / r.den))}
        ${row('≥ 1 view', (b, r) => pct(100 * r.g1 / r.den))}
        ${row('Blind cells', (b, r) => n0(r.blind))}
        ${row('Views ≥ 60°', (b, r) => pct(100 * r.sep / r.den))}
        ${row('GSD p95', b => (gsd(b) != null ? gsd(b).toFixed(1) + ' mm' : '–'))}
        ${row('Denominator', b => n0(b.cov.denominator_cells))}
        ${row('Crane x', b => (b.cov.crane_x_m ?? '–') + ' m')}
        ${costRows(costRow,ok)}</table>`);
      explainShares(el);
      if (ok.some(b => b.cost)) el.insertAdjacentHTML('beforeend', note('Totals exclude unpriced lines. Confidence tiers split the base price.'));
      if (constant.length) el.insertAdjacentHTML('beforeend', note(`Same for all: ${esc(constant.join(' · '))}.`));
      if (ok.length>1) el.insertAdjacentHTML('beforeend', note(same ? 'Same grid pitch and denominator across layouts.' : '<span class="warn">Layouts differ in pitch or denominator: compare with care.</span>'));
    });
  },
};

function explainShares(el) {
  const formulas = new Map([
    ['≥ required','cells meeting the minimum view count'],
    ['≥ 1 view','cells seen at least once'],
    ['Views ≥ 60°','cells with a pair of views at least 60° apart'],
  ]);
  for (const cell of el.querySelectorAll('td:first-child')) {
    const numerator=formulas.get(cell.textContent);
    if (numerator) explain(cell,'Display recount · 100 × '+numerator+' ÷ included grid cells.');
  }
}
