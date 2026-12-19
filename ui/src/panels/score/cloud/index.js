import { facts, calc } from '../../../inspector/index.js';
import { explain } from '../../../chrome/tip.js';
import { scan } from '../../../scan.js';
import { table, note, pct, n2, esc } from '../../../format.js';

const share = x => x == null ? '–' : pct(x*100,2).replace(' ', '\u00a0');
const worst = rows => [...rows].sort((a,b) => (a.coverage_3mm ?? 2)-(b.coverage_3mm ?? 2));
const metrics = x => [share(x.coverage_3mm),share(x.coverage_100mm),n2(x.rms_mm)];
export default {
  results(el) {
    if (!scan.truth) return el.insertAdjacentHTML('beforeend',note(scan.message || 'Offline results unavailable.'));
    const {score:s,suite}=scan.truth;
    const c=s.components;
    if (!Object.keys(s).length) return el.insertAdjacentHTML('beforeend',note('No Judge score for this run. Select another saved run.'));
    const area = value => value > 0 && value < .01 ? value.toPrecision(3) : n2(value);
    el.insertAdjacentHTML('beforeend',note(esc(scan.id)+' · Orange markers show true station poses when enabled.')+
      facts([['Within 3 mm',share(s.coverage_3mm),'',calc('Sampled surface points within 3 mm of cloud ÷ sampled points')],['Within 100 mm',share(s.coverage_100mm),'',calc('Sampled surface points within 100 mm of cloud ÷ sampled points')],['Surface RMS',n2(s.rms_mm),'mm',calc('Root mean square surface distance for cloud points within 100 mm')]])+
      '<h3>Suite · all saved runs</h3>'+table(['Run','3 mm','100 mm','RMS (mm)'],worst(suite).map(x => ['<span class="run-id">'+esc(x.run)+'</span>',...metrics(x)]))+
      note(c ? 'Reported components · '+c.reported+' of '+c.count+' · worst 3 mm coverage first' : 'No component report.')+
      table(['ID','Area (m²)','3 mm','100 mm'],worst(c?.largest ?? []).map(x => [x.component,area(x.area_m2),...metrics(x).slice(0,2)])));
    el.querySelectorAll('.run-id').forEach(id => explain(id,id.textContent));
    el.querySelectorAll('th').forEach(header => {
      const name=header.textContent;
      if (name.endsWith(' mm')) explain(header,'Share of sampled surface points within '+name+' of the cloud.');
      if (name==='RMS (mm)') explain(header,'Root mean square surface distance of cloud points within 100 mm of the surface.');
    });
  },
};
