// Joint-run playback (Rule 16): the selected scan run's motion.json (hsc.motion/1, Sim truth
// trajectory, evaluation side per D25). Owns the playback clock; the viewport and dock read it.
// A sample's phase holds from that sample until the next; positions ease between samples.
import { groundScan, aerial } from './scanPhases.js';
import { getFresh } from './api.js';
import { on, emit, state } from './state.js';
import { scan, caseNotice } from './scan.js';

export const motion = { data: null, id: null, t: 0, playing: false, speed: 60, scale: 1 };
export const PHASES = { dock: 'Waiting', takeoff: 'Take-off', transit: 'Transit', survey: aerial[0], scan: aerial[1], land: 'Landing', rth: 'Return home', swap: 'Battery swap', walk: 'Walking', stance: groundScan };

// Own listeners, not state.set: the clock ticks every frame and must not persist each tick.
const subs = new Set();
export const onMotion = fn => { subs.add(fn); return () => subs.delete(fn); };
const emitMotion = () => subs.forEach(fn => fn(motion));

const ease = u => u * u * (3 - 2 * u);
export const duration = () => motion.data?.t_end_s ?? 0;

// Index of the last sample at or before t (binary search).
function seg(samples, t) {
  let lo = 0, hi = samples.length - 1;
  if (t <= samples[0].t) return 0;
  if (t >= samples[hi].t) return hi;
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (samples[m].t <= t) lo = m; else hi = m; }
  return lo;
}
const lerpYaw = (a, b, f) => { let d = (b - a) % (2 * Math.PI); if (d > Math.PI) d -= 2 * Math.PI; if (d < -Math.PI) d += 2 * Math.PI; return a + d * f; };

// Position, yaw, phase and distance travelled of one vehicle at time t.
export function at(v, t) {
  const S = v.samples, i = seg(S, t), a = S[i], b = S[Math.min(i + 1, S.length - 1)];
  const span = b.t - a.t, f = span > 0 ? ease(Math.min(1, Math.max(0, (t - a.t) / span))) : 0;
  const p = a.p.map((x, k) => x + (b.p[k] - x) * f);
  const yaw = a.yaw != null && b.yaw != null ? lerpYaw(a.yaw, b.yaw, f) : null;
  const dist = (v._cum?.[i] ?? 0) + Math.hypot(b.p[0] - a.p[0], b.p[1] - a.p[1]) * f;
  return { p, yaw, phase: t < S[0].t ? S[0].phase : a.phase, dist, moving: span > 0 && f > 0 && f < 1 && (b.p[0] !== a.p[0] || b.p[1] !== a.p[1] || b.p[2] !== a.p[2]), roll: a.roll, pitch: a.pitch };
}

function prepare(m) {
  for (const v of m.vehicles ?? []) {
    v.samples = [...(v.samples ?? [])].sort((x, y) => x.t - y.t);
    let c = 0;
    v._cum = v.samples.map((s, k) => (k ? (c += Math.hypot(s.p[0] - v.samples[k - 1].p[0], s.p[1] - v.samples[k - 1].p[1])) : 0));
    v.captures = [...(v.captures ?? [])].sort((x, y) => x.t - y.t);
  }
  m.t_end_s ??= Math.max(0, ...(m.vehicles ?? []).map(v => v.samples.at(-1)?.t ?? 0));
  m._detector = Array.isArray(m.collisions); // absent: no detector ran, which never means zero
  m.collisions ??= [];
  return m;
}

// Timeline events: phase changes per vehicle, and collisions (captures are drawn as ticks).
export function events() {
  const out = [];
  for (const v of motion.data?.vehicles ?? []) {
    let last = null;
    for (const s of v.samples) { if (s.phase !== last) out.push({ t: s.t, kind: s.phase, vehicle: v.id }); last = s.phase; }
  }
  for (const c of motion.data?.collisions ?? []) out.push({ t: c.t, kind: 'collision', vehicle: c.vehicle, with: c.with });
  return out.sort((a, b) => a.t - b.t);
}

export function seek(t) { motion.t = Math.max(0, Math.min(duration(), t)); emitMotion(); }
let raf = 0, prev = 0;
function step(now) {
  seek(motion.t + (now - prev) / 1000 * motion.speed);
  prev = now;
  if (motion.t >= duration()) { motion.playing = false; emitMotion(); return; }
  raf = requestAnimationFrame(step);
}
export function play(on_ = !motion.playing) {
  cancelAnimationFrame(raf);
  motion.playing = on_ && duration() > 0;
  if (motion.playing) { if (motion.t >= duration()) motion.t = 0; prev = performance.now(); raf = requestAnimationFrame(step); }
  emitMotion();
}

// Motion belongs to the selected run and only counts for the dock's object (UX-013): another object's
// run, or one that does not name its object, shows no paths, timing or contact verdict.
// Keyed on run identity and any running job: a running scan drops the previous run's motion, so its
// contact log is never read as the new run's (UX-037); another installation drops it too (UX-039).
const key = () => [scan.id, state.caseName, !!scan.report, state.layout, scan.running?.id ?? ''].join('|');
async function load() {
  const k = key();
  if (k === motion.id) return;
  play(false);
  motion.id = k;
  // A fixed-station scan has no trajectory file. Clear the previous replay when selected.
  const mine = scan.report && scan.report.summary?.stage !== 'fixed-tls' && !caseNotice();
  const m = mine ? await getFresh('/api/scans/' + scan.id + '/motion.json').catch(() => null) : null;
  if (motion.id !== k) return;
  motion.data = m?.schema === 'hsc.motion/1' && m.vehicles?.length ? prepare(m) : null;
  motion.run = motion.data ? scan.id : null;
  motion.t = 0;
  emitMotion();
  emit('scan'); // re-render native sections that read motion
}
// A motion record from elsewhere (the hosted replay reads a job's motion.json directly).
export function setMotion(m) { play(false); motion.data = m?.schema === 'hsc.motion/1' && m.vehicles?.length ? prepare(m) : null; motion.t = 0; emitMotion(); return motion.data; }
export function initMotion() { on('scan', load); on('data', load); on('view', load); load(); }
