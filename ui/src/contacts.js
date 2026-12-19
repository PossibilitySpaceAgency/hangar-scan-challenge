// One list of contacts for the selected run (R11, R17). The report repeats the same events in
// summary.collisions and rounds[].collisions, and motion.json carries them again with other keys
// (t/p/with vs t_s/at/hit|against): normalise and keep one per time, place and pair (UX-024).
import { scan } from './scan.js';
import { motion } from './motion.js';

const norm = c => typeof c === 'string' ? { t: null, p: null, vehicle: '', with: c } :
  { t: c.t ?? c.t_s ?? null, p: c.p ?? c.at ?? null, vehicle: c.vehicle ?? '', with: c.with ?? c.hit ?? c.against ?? c.part ?? 'unknown' };
// Same place (10 cm) and same thing hit = same event; report rows lack time and vehicle, so those
// can't be in the key. Keep the richest row (one with a time).
const key = c => [(c.p ?? []).map(v => Math.round(v * 10)).join(','), c.with, c.p ? '' : c.t].join('|');

export function contacts() {
  const r = scan.report;
  if (!r) return [];
  const all = [...(r.summary?.collisions ?? []), ...(r.rounds ?? []).flatMap(x => x.collisions ?? []), ...(motion.run === scan.id ? motion.data?.collisions ?? [] : [])].map(norm);
  const seen = new Map();
  for (const c of all) { const k = key(c), old = seen.get(k); if (!old || (old.t == null && c.t != null)) seen.set(k, c); }
  return [...seen.values()].sort((a, b) => (a.t ?? 0) - (b.t ?? 0));
}
export const objectHits = () => contacts().filter(c => c.with === 'object');
export const clock = s => s == null ? '–' : `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}`;
export const where = p => p ? `(${p.map(v => v.toFixed(1)).join(', ')}) m` : '';
