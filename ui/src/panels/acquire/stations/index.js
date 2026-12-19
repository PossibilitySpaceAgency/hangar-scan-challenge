import { scanPhase } from '../../../scanPhases.js';
import { facts } from '../../../inspector/index.js';
import { scan, duration } from '../../../scan.js';
import { table, note, n1, esc } from '../../../format.js';

function stationRows(r) {
  const battery=Object.values(r.sensors).some(s=>s.battery_pct!=null || s.battery_wh!=null);
  const rows = Object.entries(r.sensors).map(([id,s]) => [
    esc(id), s.targets ?? '–', s.scans ?? '–', n1(s.instrument_s), s.battery_pct != null ? n1(s.battery_pct)+'%' : s.battery_wh != null ? n1(s.battery_wh)+' Wh' : '–'
  ]);
  const names=['Station','Targets','Scans','Seconds','Battery'];
  return battery ? table(names,rows) : table(names.slice(0,-1),rows.map(row=>row.slice(0,-1)));
}

export default {
  results(el) {
    const r = scan.report;
    if (!r) return el.insertAdjacentHTML('beforeend',note(scan.message || 'Open a completed scan from Input. Replay becomes available when the scan finishes.'));
    const collisions = r.summary.collisions ?? r.rounds.flatMap(x => x.collisions ?? []);
    const times = r.summary.scan_time_s;
    el.insertAdjacentHTML('beforeend', note(esc(scan.id)+' · '+esc(r.summary.stage)) +
      facts([['Instrument time',n1(duration()),'s'],['Estimated poses',r.poses.length]]) +
      note('Station markers use System estimates. Lines show angular windows at illustrative range. Playback follows phase durations. A dash means no reading.') +
      facts([['Collisions',collisions.length],['Camera time',n1(times?.cameras),'s']]) +
      collisions.map(c => note(esc(JSON.stringify(c)))).join('') +
      r.rounds.map((x,i) => '<h3>'+scanPhase(r.rounds, i, r.summary.stage)+' · '+n1(times?.rounds[i])+' s</h3>'+stationRows(x)).join(''));
  },
}
