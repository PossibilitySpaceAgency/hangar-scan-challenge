// Scan › Motion sections from the selected run's motion.json (hsc.motion/1): executed trajectories,
// time to full scan and the collision log. Sim truth (D25): what happened, not what System planned.
import { motion, duration, seek, at, PHASES } from '../../motion.js';
import { scan, caseNotice } from '../../scan.js';
import { hero, kv, stack, empty, note, esc, f0, f1, seg, wire } from './kit.js';
import { state, set } from '../../state.js';

const SHADE = { scan: null, transit: 'var(--faint)', survey: 'var(--faint)', rth: 'var(--warn)', takeoff: 'var(--good)', land: 'var(--good)', dock: 'var(--line)', swap: 'var(--line)', walk: 'var(--faint)', stance: null };
const LANE = { ground: 'var(--ground)', drone: 'var(--drone)' };
const none = () => { const msg = caseNotice(); return msg ? empty(msg) : empty(scan.id ? 'This run has no recorded motion.' : 'Choose a run in Cloud to see its motion.'); };
const mins = s => f1(s / 60);

function phaseTimes(v) {
  const out = {};
  v.samples.slice(0, -1).forEach((s, i) => { out[s.phase] = (out[s.phase] ?? 0) + v.samples[i + 1].t - s.t; });
  return out;
}
// A sortie is each grounded → airborne transition, not a 'takeoff' label: some runs go straight from
// a docked sample to transit (UX-031). Airborne = off the ground (z above 0.3 m) and not docked.
const GROUNDED = new Set(['dock', 'swap']);
const airborne = s => !GROUNDED.has(s.phase) && s.p[2] > 0.3;
const sorties = v => v.samples.reduce((n, s, i) => n + (airborne(s) && !(i && airborne(v.samples[i - 1])) ? 1 : 0), 0);
const dist = v => v._cum.at(-1) ?? 0;

function vehicle(v) {
  const p = phaseTimes(v), lane = LANE[v.kind] ?? 'var(--ink)';
  if (!v.captures.length && !dist(v)) return note(esc(v.id) + ' · idle');
  const parts = Object.entries(p).filter(([, s]) => s > 0).map(([k, s]) => ({ v: s, l: PHASES[k] ?? k, c: SHADE[k] ?? lane }));
  return `<h4 class="sub"><i class="dot" style="background:${lane}"></i>${esc(v.id)}</h4>`
    + kv([['Distance', f0(dist(v)), 'm'], ['Active', mins(v.samples.at(-1).t - v.samples[0].t), 'min'], ...(v.kind === 'drone' ? [['Sorties', f0(sorties(v)), '']] : []), ['Captures', f0(v.captures.length), '']])
    + stack(parts, { unit: 's', fmt: f0 });
}

// Left (SCAN.MOT.view): whose paths to draw, and a camera that follows one vehicle (project lead 12/18:
// controls left, data right).
export function view() {
  if (!motion.data) return none();
  const ids = motion.data.vehicles.map(v => [v.id, v.id]);
  return seg('bots', [['all', 'All paths'], ...ids, ['none', 'None']], state.bots ?? 'all')
    + seg('follow', [['', 'Free camera'], ...ids.map(([id]) => [id, 'Follow ' + id])], state.follow ?? '');
}
view.wire = el => wire(el, { bots: v => set({ bots: v }, 'view'), follow: v => set({ follow: v || null }, 'view') });
export function paths() {
  if (!motion.data) return none();
  return `${motion.data.demo ? note('<b>Demo motion</b> (scripts/motion-demo.cjs) until the joint run writes motion.json.') : ''}${motion.data.vehicles.map(vehicle).join('')}`;
}

export function summary() {
  if (!motion.data) return none();
  const vs = motion.data.vehicles, caps = vs.reduce((s, v) => s + v.captures.length, 0);
  const swaps = vs.reduce((s, v) => s + v.samples.filter(x => x.phase === 'swap').length, 0), hits = motion.data.collisions.length;
  return hero([{ v: mins(duration()), u: 'min', l: 'time to full scan', hint: 'Last vehicle back home (Sim clock)' },
    { v: f0(caps), l: 'captures' }, ...(swaps ? [{ v: f0(swaps), l: 'battery swaps' }] : []),
    { v: motion.data._detector ? f0(hits) : '–', l: 'collisions', tone: motion.data._detector ? (hits ? 'bad' : 'good') : '', hint: motion.data._detector ? '' : 'No collision detector reported for this run. Missing never means zero.' }]);
}

export function checks() {
  if (!motion.data) return none();
  if (!motion.data._detector) return empty('This run reports no collision detector. Missing never means zero contacts.');
  if (!motion.data.collisions.length) return noContacts();
  const by = {};
  for (const c of motion.data.collisions) by[c.with ?? 'unknown'] = (by[c.with ?? 'unknown'] ?? 0) + 1;
  return kv([['Object contacts', f0(by.object ?? 0), '', 'Any object contact is penalised (R11)', by.object ? 'bad' : 'good'],
    ...Object.entries(by).filter(([k]) => k !== 'object').map(([k, n]) => [`With ${k}`, f0(n), '', '', 'warn'])]);
}

// Zero contacts: one quiet line (the summary hero already says 0); the sidebar folds repeats.
const noContacts = () => '<div class="empty" data-nd="0 contacts">No contacts in this run.</div>';
const clock = s => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}`;
export function log() {
  if (!motion.data) return none();
  if (!motion.data._detector) return empty('No collision detector reported. Missing never means zero contacts.');
  const cs = motion.data.collisions;
  if (!cs.length) return noContacts();
  return `<div class="bars">${cs.map(c => `<button class="br" data-seek="${c.t}" data-hint="Seek to this contact"><span class="bl">${clock(c.t)} ${esc(c.vehicle ?? '')}</span><span class="bt"></span><span class="bv">${esc(c.with ?? '')}</span><span class="u"></span></button>`).join('')}</div>`;
}
log.wire = el => el.addEventListener('click', e => { const b = e.target.closest('[data-seek]'); if (b) seek(+b.dataset.seek); });
export const now = () => (motion.data ? motion.data.vehicles.map(v => `${v.id}: ${PHASES[at(v, motion.t).phase] ?? ''}`).join(' · ') : '');
