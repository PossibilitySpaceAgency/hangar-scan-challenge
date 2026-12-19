import { facts } from '../../../inspector/index.js';
import { scan, sourceColor, scanFiles, cloudAvailable } from '../../../scan.js';
import { table, note, n0, esc } from '../../../format.js';

const displayed = () => scan.message || n0(scan.points?.shape[0] ?? 0);

export default {
  results(el,{tip}) {
    const r=scan.report;
    if (!r) return el.insertAdjacentHTML('beforeend',note(scan.message || 'Start a depth scan with Run or load a completed scan.'));
    const rows = r.observations.map(o => {
      const color=sourceColor(r.fuse.sensors?.indexOf(o.sensor_id),o.scan);
      return ['<span style="color:'+color+'">●</span> '+esc(o.sensor_id),o.scan,n0(o.count)];
    });
    const estimate=r.coverage?.coverage_pct ?? r.fuse.coverage_pct;
    el.insertAdjacentHTML('beforeend',note('Final cloud · '+esc(scan.id))+
      facts([['Fused points',n0(r.summary.points)],['Displayed',displayed()]])+
      (scan.message && cloudAvailable() ? note('Use Load latest to reload the newest scan.') : '')+
      note('System coverage estimate · '+(estimate == null ? 'Not reported' : estimate+'%'))+
      '<div class="downloads"></div>'+table(['Source','Scan','Rays'],rows));
    const base = scan.id.includes('/') ? '/api/scans/'+scan.id+'/' : '/api/jobs/'+scan.id+'/files/';
    for (const file of scanFiles()) {
      const link=document.createElement('a');
      link.href=base+file; link.download=file; link.textContent='Download '+file;
      tip(link,file==='scan.ply'?'All fused points in metres with source indices.':'Public acquisition telemetry and fusion metadata.', 'left');
      el.querySelector('.downloads').append(link);
    }
  },
}
