// Scan stage, native sections: depth sensors and platforms from the catalogue, the architecture as a
// BOM assembly, what the envelope hands each platform (scan_targets.json), and the fused cloud of the
// selected scan run (/api/scans/<id>/report.json). Truth-free except where marked.
import { D } from '../../data.js';
import { scan, caseNotice, envelopePair, cloudAvailable, archivedCloud, scanFiles } from '../../scan.js';
import { motion } from '../../motion.js';
import { hero, kv, bars, empty, note, esc, f0, f1, f2 } from './kit.js';
import { scanTiming } from './kit.js';
import { role } from './run.js';
import { activeBom } from '../bom.js';
import { drill } from './drill.js';
import { showcaseButton } from '../showcase/index.js';

const usdk = v => v == null ? '–' : '$' + f1(v / 1000) + 'k';
const noRun = () => empty(scan.message || 'Choose a saved run from Input.');

export function modes() {
  const r = scan.report;
  if (!r || caseNotice()) return '';
  if (r.summary.stage !== activeBom()?.assembly) return '';
  const by = new Map();
  for (const o of r.observations) {
    const k = o.product + ' · ' + (o.window?.setting ?? '–');
    const x = by.get(k) ?? { n: 0, pts: 0, s: o.point_sigma_m };
    x.n++; x.pts += o.count; by.set(k, x);
  }
  if (!by.size) return '';
  return kv([...by].map(([k, x]) => [k, f0(x.pts), 'pts', `${x.n} windows · range σ ${f1(1000 * x.s[0])} mm + ${f2(1e6 * x.s[1])} µm/m`]));
}

// Motion › Plan from envelope: what each planner gets, until planners publish a scan plan.
// Which envelope a scan section describes (UX-029): the scan's own planner input when it kept one,
// else the case's Envelope run, flagged when its volumes differ from the ones the scan recorded.
const vol = v => `${f0(v.unresolved)} m³ unresolved, ${f1(v.candidate)} m³ candidate`;
export function pairNote() {
  const p = envelopePair(D.targets), env = D.pose?.run_id ?? 'the Envelope run';
  if (!p) return '';
  if (p.unknown) return note(`Envelope pairing unknown: scan ${esc(scan.id)} recorded no envelope. Envelope figures are from run ${esc(env)} (${vol(p.cas)}).`);
  return p.same ? '' : note(`<b>Different envelope.</b> Scan ${esc(scan.id)} planned from ${vol(p.own)}. Envelope run ${esc(env)} shown for this case has ${vol(p.cas)}: its patches and gaps are not this scan's input.`);
}
const ownTargets = () => scan.targets && !caseNotice() ? scan.targets : null;
export function plan() {
  const own = ownTargets(), t = own ?? D.targets;
  if (!t || !motion.data) return '';
  const src = own ? '' : pairNote();
  // E-6 files give each patch a checked viewpoint for its assigned platform (`reach`); older files
  // only flag whether one fixed standoff point is free (`viewpoint_free`), a stricter, different test.
  const row = k => {
    const ps = t.patches.filter(p => role(p) === k), name = k === 'ground' ? 'Ground robot' : 'Drone';
    // Two short rows, not one long value: long values print over the label (UX-020).
    if (ps.some(p => p.reach)) return [[name, f0(ps.length), 'patches'], ['  with a viewpoint', f0(ps.filter(p => p.reach?.[k === 'ground' ? 'ground' : 'air']).length), '', 'A viewpoint within range and angle, clear of the hangar, with a sight line through known-empty space']];
    return [[name, f0(ps.length), 'patches'], ['  free at standoff', f0(ps.filter(p => p.viewpoint_free).length), '', `Older run: only one point ${t.params?.standoff_m ?? '–'} m straight out from each patch was tested. Rerun the case for searched viewpoints.`]];
  };
  return src + drill('motion.input', 'Targets and clearance', kv([...row('ground'), ...row('drone'), ['Keep-out', esc(t.keep_out.classes.join(' + ')) + ` +${f1(t.keep_out.margin_m)} m`, '']]));
}

// Cloud. Like Score, show only a run of the dock's object (UX-010): another object's cloud, or a run
// that does not name its object, is never offered as this case's result or download.
function noCloud() {
  const msg = caseNotice('pick it above');
  if (msg) return empty(msg);
  return scan.report ? null : noRun();
}
export function summary() {
  const r = scan.report;
  const no = noCloud(); if (no) return no;
  const s = r.summary, t = s.scan_time_s ?? {};
  return hero([
      { v: f0(s.points), u: 'pts', l: 'fused cloud' },
      { v: f1((t.total ?? 0) / 60), u: 'min', l: 'scan time', hint: esc(t.note ?? '') },
      { v: f0(s.collisions?.length ?? 0), u: '', l: 'collisions', tone: s.collisions?.length ? 'bad' : 'good' },
    ])
    + drill('scan.timing', 'Timing details', scanTiming(r)
    + note(`${esc(scan.id)} · ${esc(s.stage)} · instrument time, stations in parallel; ${t.upper_bound == null ? 'no upper bound reported' : `upper bound ${f1(t.upper_bound / 60)} min`}.`));
}


export function pose() {
  const r = scan.report;
  const no = noCloud(); if (no) return no;
  const nums = k => r.poses.map(p => p.quality?.[k]).filter(v => v != null);
  const q = nums('fit_rms_mm').sort((a, b) => a - b), chk = nums('check_max_mm');
  if (!q.length) return poseJoint(r); // joint runs: ground resection in σ, drone ICP in mm (Codex review)
  const max = Math.max(...q, 1), shown = r.poses.filter(p => p.quality?.fit_rms_mm != null);
  return hero([{ v: f1(q[q.length >> 1]), u: 'mm', l: 'median fit RMS' }, { v: chk.length ? f1(Math.max(...chk)) : '–', u: 'mm', l: 'worst check', hint: chk.length ? '' : 'Not reported by this run' }])
    + bars(shown.map(p => ({ l: p.sensor_id, v: p.quality.fit_rms_mm, max, txt: f1(p.quality.fit_rms_mm), hint: `${esc(p.method)} · ${f0(p.quality?.targets)} targets · check max ${f1(p.quality?.check_max_mm)} mm` })), { unit: 'mm', head: ['Station', 'Fit RMS'] })
    + posesBy(r);
}
const median = a => { const s = [...a].sort((x, y) => x - y); return s.length ? s[s.length >> 1] : null; };
// Ground stations resect on surveyed wall targets: fit and hold-out check in units of the expected
// target noise (about 1 is consistent). Drone captures chain by ICP: the last iteration's largest
// pose step says how far registration still moved when it stopped.
function poseJoint(r) {
  const g = (r.platform_poses?.ground ?? []).map(p => p.quality ?? {}), reg = r.registration ?? {};
  const iters = Object.keys(reg).filter(k => /^iter\d+$/.test(k)).sort((a, b) => +a.slice(4) - +b.slice(4)), last = reg[iters.at(-1)];
  const fit = median(g.map(x => x.fit_rms_sigma).filter(v => v != null)), chk = g.map(x => x.check_max_sigma).filter(v => v != null);
  return hero([
    { v: fit == null ? '–' : f2(fit), u: 'σ', l: 'ground fit (median)', hint: 'Wall-target resection residual in units of expected target noise; about 1 is consistent' },
    { v: last ? f1(last.step_mm_max) : '–', u: 'mm', l: 'drone ICP last step', hint: 'Largest pose change in the final ICP iteration: small means registration had converged' },
  ])
    + kv([
      ...(g.length ? [['Ground worst check', chk.length ? f2(Math.max(...chk)) : '–', 'σ', 'Hold-out targets, worst station'], ['Ground targets per station', f0(median(g.map(x => x.targets).filter(v => v != null))), '', 'Median']] : []),
      ...(reg.captures ? [['Drone captures fixed', `${f0(reg.fixed)} / ${f0(reg.captures)}`, ''], ['Drone overlap pairs', f0(reg.pairs), '']] : []),
    ])
    + posesBy(r);
}
// Each platform localises its own way (UX-036): joint runs keep the ground robot's poses in
// public/ground/poses.json and the drone's at the top level.
const methods = ps => esc([...new Set(ps.map(p => p.method))].join(', ') || '–');
function posesBy(r) {
  const own = Object.entries(r.platform_poses ?? {});
  const top = own.length ? (r.summary.stage === 'ground-drone' ? 'Drone' : 'Other') : 'All';
  const rows = [...own.map(([k, ps]) => [k[0].toUpperCase() + k.slice(1), f0(ps.length) + ' · ' + methods(ps), 'poses']), [top, f0(r.poses.length) + ' · ' + methods(r.poses), 'poses']];
  return kv(rows.filter(x => !x[1].startsWith('0 ')));
}

export function reg() {
  const r = scan.report;
  const no = noCloud(); if (no) return no;
  const ps = Object.entries(r.fuse.per_sensor ?? {});
  if (!ps.length) return regPlatforms(r);
  const max = Math.max(...ps.map(([, v]) => v.points), 1);
  return kv([['Rays', f0(r.summary.rays), ''], ['Returns kept', f0(ps.reduce((a, [, v]) => a + v.returns, 0)), ''], ['Fused points', f0(r.fuse.points), ''], ['Status', esc(r.fuse.status), '']])
    + bars(ps.map(([k, v]) => ({ l: k, v: v.points, max, hint: `${f0(v.rays)} rays · ${f0(v.returns)} returns` })), { unit: 'pts', head: ['Station', 'Points kept'] });
}
// Joint runs report per platform (before the merge) and the merged split instead (UX-015).
function regPlatforms(r) {
  const f = r.fuse, pp = f.per_platform ?? {}, m = f.merged ?? {};
  if (!Object.keys(pp).length) return kv([['Fused points', f0(f.points), ''], ['Status', esc(f.status), '']]) + note('Per-sensor counts not reported by this run.');
  const max = Math.max(...Object.values(pp), 1);
  return kv([['Fused points', f0(f.points), ''], ['Both contributed', f0(m.both_contributed), 'voxels', 'Merged voxels with points from both platforms'], ['Merge voxel', f.voxel_m == null ? '–' : f1(f.voxel_m * 1000), 'mm'], ['Status', esc(f.status), '']])
    + bars(Object.entries(pp).map(([k, v]) => ({ l: k, v, max, txt: f0(v), hint: `${f0(m[k])} kept after the merge` })), { unit: 'pts', head: ['Platform', 'Points before merge'] })
    + note(`Registration: ${esc((Array.isArray(f.registration) ? f.registration : Object.keys(f.registration ?? {})).join(', ') || '–')}.`);
}

const PARAM = { floor_m: ['Floor cut', 'm'], near_candidate_m: ['Keep within', 'm', 'Distance from the envelope candidate space'], crop_dilate: ['Crop dilate', 'cells'], gate_sigmas: ['Gate', 'σ'], band_sigmas: ['Band', 'σ'], voxel_m: ['Voxel', 'm'] };
export function crop() {
  const r = scan.report;
  const no = noCloud(); if (no) return no;
  const p = r.fuse.params ?? {};
  return kv(Object.entries(PARAM).filter(([k]) => p[k] != null).map(([k, [l, u, h]]) => [l, String(p[k]), u, h]))
    + (r.fuse.skipped?.length ? note('Skipped: ' + esc(r.fuse.skipped.join(', '))) : '');
}

export function download() {
  const no = noCloud(); if (no) return no;
  const base = scan.id.includes('/') || scan.ids.includes(scan.id) ? '/api/scans/' + scan.id + '/' : '/api/jobs/' + scan.id + '/files/';
  const hints = { 'scan.ply': 'Fused cloud, metres, with source indices', 'report.json': 'Public acquisition telemetry and fusion metadata' };
  return (cloudAvailable() ? '' : note(archivedCloud))
    + `<div class="dl">${scanFiles().map(f => `<a href="${base}${f}" download="${f}" data-hint="${hints[f]}">${f}</a>`).join('')}</div>`;
}

export function prov() {
  const r = scan.report;
  const no = noCloud(); if (no) return no;
  return kv([['Frame', esc(r.fuse.frame), ''], ['Schema', esc(r.observations[0]?.schema ?? '–'), ''], ['Sensor models', f0(r.sensors.length), '', esc(r.sensors.map(x => x.id ?? x).join(', '))], ['Poses', f0(r.poses.length), '', 'Estimated sensor poses: one per station or capture'], ...(motion.run === scan.id && motion.data ? [['Vehicles', f0(motion.data.vehicles.length), '']] : []), ['Pose method', esc([...new Set(r.poses.map(p => p.method))].join(', ')), '']]);
}

// Keep the BOM group and line index so inspection opens the exact installed item.
export function fleet() {
  const b = activeBom();
  if (!b) return empty('No assembly available.');
  const groups = b.groups.map(g => {
    const rows = g.lines.map((l, i) => {
      if (!['sensor', 'platform'].includes(l.catalog_kind)) return '';
      const key = esc(g.id + ':' + i);
      const name = [l.make, l.model?.split(' (')[0]].filter(Boolean).join(' ') || l.item;
      return `<button class="br usage" data-line="${key}" data-assembly="${esc(b.assembly)}" data-card="bom:${key}"><span class="bl">${esc(name)}</span><span class="bv">× ${f0(l.qty)}</span></button>`;
    }).join('');
    if (!rows) return '';
    const role = b.assembly === 'ground-drone' && {
      ground: ['ground', 'Undersides and low surfaces'], air: ['drone', 'Tops and high surfaces'],
    }[g.id];
    const list = '<div class="bars">' + rows + '</div>';
    if (!role) return drill('equipment.' + g.id, g.title.split(' (')[0], list);
    return '<h4 class="sub">' + role[1] + '</h4>' + list + showcaseButton(role[0]);
  });
  const n = b.sensor_count;
  return hero([{ v: f0(n.yes), u: '/ 20', l: 'perception sensors', tone: n.yes > 20 ? 'bad' : '' },
    { v: usdk(b.total_usd.point), l: 'estimated cost' }])
    + (n.unclear ? note(f0(n.unclear) + ' sensors pending classification') : '')
    + groups.join('') + '<button class="lnk" data-bom-open>View BOM</button>';
}
fleet.wire = el => el.addEventListener('click', e => {
  if (e.target.closest('[data-bom-open]')) document.getElementById('bom-tab').click();
});
