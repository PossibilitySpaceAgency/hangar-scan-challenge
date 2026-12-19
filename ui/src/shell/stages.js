import { D, hasScore } from '../data.js';
import { scan, caseNotice } from '../scan.js';
import { motion } from '../motion.js';
import { gateCounts } from './sec/submit.js';

const LOCAL = {
  SCENE: () => (D.site ? 'done' : 'todo'),
  ENV: () => (D.env ? 'done' : 'todo'),
  SCAN: () => (scan.report ? 'done' : 'todo'),
  SCORE: () => (hasScore() || D.judge ? 'done' : 'todo'),
};
// The selected run of another object or installation is not this setup's result (UX-039).
export const mismatch = id => (id === 'SCAN' || id === 'SCORE' || id === 'SUBMIT') && !!scan.report && !!caseNotice();
export function stageState(id) {
  return mismatch(id) ? 'todo' : LOCAL[id]?.() ?? 'todo';
}

const pct = x => (x == null ? null : (100 * x).toFixed(x > 0.995 && x < 1 ? 1 : 0));
const mins = s => (s == null ? null : s < 90 ? s.toFixed(0) : (s / 60).toFixed(s < 600 ? 1 : 0));

const contacts = () => (motion.data?._detector ? motion.data.collisions.length : null);
const contactLabel = n => (n == null ? 'scan time' : n ? `${n} contact${n > 1 ? 's' : ''}` : '0 contacts');

// One headline per superstage: { v, u, l, tone, hint } or null when there is nothing to show yet.
const HEAD = {
  SCENE: () => {
    const n = D.layout?.inst?.cameras?.length;
    return n == null ? null : { v: String(n), u: 'cams', l: D.layout.inst?.name ?? D.layout.name ?? 'installation', hint: `${n} fixed cameras in the active installation` };
  },
  ENV: () => {
    const s = D.score;
    if (s?.surface_retained != null) {
      const ok = s.checks?.E3_surface_retained;
      return { v: pct(s.surface_retained), u: '%', l: 'surface kept', tone: ok == null ? '' : ok ? 'good' : 'bad', hint: 'Share of the true surface the envelope kept (evaluation only). Anything ruled out is lost to the scan.' };
    }
    const v = D.env?.meta?.volumes_m3;
    return v ? { v: v.candidate.toFixed(0), u: 'm³', l: 'candidate', hint: 'Candidate volume the cameras bound (no truth score for this case)' } : null;
  },
  SCAN: () => {
    const r = scan.report;
    if (!r || caseNotice()) return null;
    const t = r.summary?.scan_time_s?.total, hits = contacts();
    return { v: mins(t), u: t != null && t >= 90 ? 'min' : 's', l: contactLabel(hits), tone: hits ? 'bad' : '',
      hint: `Simulated scan time with vehicles in parallel · ${(r.summary?.points ?? 0).toLocaleString()} points${hits == null ? ' · no contact log' : ''}` };
  },
  SCORE: () => {
    const s = D.judge?.score;
    if (!s || caseNotice()) return null;
    return { v: pct(s.coverage_3mm), u: '%', l: 'within 3 mm', tone: s.coverage_3mm >= 0.9 ? 'good' : s.coverage_3mm >= 0.6 ? 'warn' : 'bad', hint: `Judge: ${pct(s.coverage_3mm)} % within 3 mm, ${pct(s.coverage_100mm)} % within 100 mm, RMS ${s.rms_mm?.toFixed(2) ?? '–'} mm` };
  },
  SUBMIT: () => {
    const g = gateCounts();
    if (!g.total) return null;
    const left = g.total - g.pass;
    return { v: `${g.pass}/${g.total}`, u: '', l: 'gates pass', tone: g.fail ? 'bad' : left ? 'warn' : 'good', hint: `${g.pass} pass · ${g.built} built, unchecked · ${g.warn + g.fail} warn or fail · ${g.open} open` };
  },
};

export function stageButton(id) {
  let head = null;
  try { head = mismatch(id) ? null : HEAD[id]?.() ?? null; } catch { head = null; }
  return { id, state: stageState(id), head };
}
