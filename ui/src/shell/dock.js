// Run timeline: one playbar for the whole run. Setup, Envelope, Scan and Score are segments with a
// breakpoint at each stage boundary; playing walks every stage in order and each stage opens on its
// directed shot (shell/direction.js). Envelope steps through the cameras' change masks, the Scan
// mission plays the recorded motion (motion.json) in simulated time, and the rest are short beats.
// Clicking a stage in the topbar moves the playhead to that stage. Playback only reads saved files.
import { state, set, on } from '../state.js';
import { D } from '../data.js';
import { cameraName } from '../format.js';
import { esc } from './plan.js';
import { ic } from './icons.js';
import { view } from '../viewport/scene.js';
import { floatHint, hideHint } from './hint.js';
import { motion, duration, seek, onMotion, at, PHASES } from '../motion.js';
import { program, segAt, SPEEDS, DEFAULT_SPEED } from './direction.js';
import { active, go, goStep, onNav } from './nav.js';
import { missionHtml, layout, clock, keyEvents, allHome, vehicleName } from './dockMotion.js';

const P = { u: 0, playing: false, applying: false, mult: DEFAULT_SPEED, stopAt: null, loop: false };
let segs = [], raf = 0, last = 0;
const clamp = u => Math.max(0, Math.min(1, u));
const pc = u => (100 * u).toFixed(3) + '%';
const frac = (s, u) => (u - s.u0) / (s.u1 - s.u0 || 1);
const mission = () => segs.find(s => s.kind === 'motion');
// Envelope: cameras flash for FLASH-long slots, then the envelope holds for the rest.
const flashEnd = s => (s.secs - 2.5) / s.secs; // fraction of the segment spent on silhouettes
// A marker round-trip through timeline coordinates can fall just below its slot.
function camAt(s, f) {
  const k = Math.floor(f / flashEnd(s) * s.n + 1e-9);
  return k < s.n ? k : null;
}
const camU = (s, k) => tOf(s, k / s.n * flashEnd(s));
const tOf = (s, u) => s.u0 + (s.u1 - s.u0) * u;

function motionTime(s, f) {
  const m = mission();
  if (!m) return null;
  if (s === m) return f * m.T;
  return s.u0 >= m.u1 ? duration() : 0;
}

// A camera's silhouette alone, or (c null) the envelope. Camera steps emit only 'select': 'view'
// rebuilds every layer (~140 ms). The envelope layer toggles twice per pass.
function flash(c) {
  if (state.selCam !== c) set({ selCam: c, selCell: null, selFrom: 'timeline' }, 'select');
  const env = c == null;
  if (!!state.layers.envelope === env) return;
  set({ layers: { ...state.layers, envelope: env } }, 'view');
  // Silhouettes on the whole hangar; the envelope itself fitted and centred (project lead 14:55 PT).
  view.glide(() => (env ? view.setPreset('iso', 1.2) : view.fitHangar('iso')));
}

// Move the playhead and make the app show that moment.
function apply(u) {
  P.u = clamp(u);
  const s = segAt(segs, P.u), f = frac(s, P.u), { sup, sub } = active();
  if (sup.id !== s.sup || (s.sub && sub.id !== s.sub)) {
    P.applying = true;
    try { go(s.sup, s.sub ?? undefined); } finally { P.applying = false; }
  }
  if (s.kind === 'steps') {
    const step = s.steps[Math.min(s.steps.length - 1, Math.floor(f * s.steps.length))];
    if (state.setupStep !== step.id) { P.applying = true; try { goStep(step.id); } finally { P.applying = false; } }
  }
  if (s.kind === 'cams') flash(camAt(s, f));
  const t = motionTime(s, f);
  if (t != null && Math.abs(t - motion.t) > 1e-3) seek(t); else paint();
}

// Every place prev/next can land: stage boundaries, each camera, mission key events.
function steps() {
  const out = [];
  for (const s of segs) {
    out.push(s.u0);
    if (s.kind === 'steps') for (let k = 1; k < s.steps.length; k++) out.push(tOf(s, k / s.steps.length));
    if (s.kind === 'cams') for (let k = 1; k <= s.n; k++) out.push(k < s.n ? camU(s, k) : tOf(s, flashEnd(s)));
    if (s.kind === 'motion') for (const e of keyEvents()) out.push(tOf(s, e.t / (s.T || 1)));
  }
  return [...new Set(out)].sort((a, b) => a - b);
}
function jump(dir) {
  stop();
  // Opening Result shows the envelope at time zero. Reveal camera 1 before advancing.
  const first = segs[0];
  if (dir > 0 && P.u === 0 && first?.kind === 'cams' && state.layers.envelope) return apply(0);
  const xs = steps(), eps = 1e-6;
  const u = dir > 0 ? xs.find(x => x > P.u + eps) ?? 1 - eps : xs.reverse().find(x => x < P.u - eps) ?? 0;
  apply(u);
}

function tick(now) {
  const dt = Math.max(0, Math.min(1, (now - last) / 1000)); // throttled background frames still advance
  last = now;
  // Beats play in wall time; the mission plays its recorded time at the speed multiple (1× = real time).
  const s = segAt(segs, P.u);
  const secs = s.kind === 'motion' ? s.T / P.mult : s.secs;
  const u = P.u + dt * (s.u1 - s.u0) / (secs || 1);
  if (P.stopAt != null && u >= P.stopAt) { apply(P.stopAt); stop(); return; }
  if (u >= 1) { if (P.loop) { apply(0); raf = requestAnimationFrame(tick); return; } apply(1 - 1e-6); stop(); return; }
  raf = requestAnimationFrame(tick); // before apply: a failing listener must not stall playback
  apply(u);
}
// Views: every segment start, and the moment the last vehicle is home. The mission plays
// through without stopping at landings (project lead 12/18 14:37 PT).
function breaks() {
  const m = mission(), out = segs.map(s => s.u0).concat(1);
  if (m) {
    const T = m.T || 1, at = t => tOf(m, Math.min(1, t / T));
    const h = allHome(); if (h != null) out.push(at(h));
  }
  return [...new Set(out.map(x => +x.toFixed(6)))].sort((a, b) => a - b);
}
// Play on to the next view and stop there. The primary control: one press, one view.
function playToNext() {
  if (P.playing === 'next') return stop();
  stop();
  if (P.u >= 1 - 1e-3) apply(0);
  P.stopAt = breaks().find(x => x > P.u + 1e-4) ?? 1;
  if (P.stopAt >= 1) P.stopAt = 1 - 1e-6;
  start('next');
}
function prevBreak() {
  stop();
  const s = segAt(segs, P.u);
  apply(P.u > s.u0 + 1e-3 ? s.u0 : [...breaks()].reverse().find(x => x < P.u - 1e-6) ?? 0);
}
function play() {
  if (P.playing === 'all') return stop();
  stop();
  if (P.u >= 1 - 1e-3) apply(0);
  P.stopAt = null;
  start('all');
}
function start(mode) {
  P.playing = mode; last = performance.now();
  raf = requestAnimationFrame(tick);
  paint();
}
function stop() {
  cancelAnimationFrame(raf);
  P.stopAt = null;
  if (!P.playing) return;
  P.playing = false; paint();
}

function marks(s) {
  if (s.kind === 'motion' && motion.data) {
    const px = (el?.querySelector('.tl.run')?.clientWidth || 800) * (s.u1 - s.u0);
    return missionHtml(state.follow, f => tOf(s, f), px);
  }
  if (s.kind === 'steps') return s.steps.map((x, k) => (k ? `<button class="mk cap" style="left:${pc(k / s.steps.length)}" data-u="${tOf(s, k / s.steps.length)}" aria-label="${esc(x.label)}" data-hint="Setup · ${esc(x.label)}"></button>` : '')).join('');
  if (s.kind !== 'cams') return '';
  return (D.layout?.inst?.cameras ?? []).map((c, k) => (k ? `<button class="mk cap" style="left:${pc(k / s.n * flashEnd(s))}" data-u="${camU(s, k)}" aria-label="Camera ${k + 1}" data-hint="Camera ${k + 1} silhouette · ${esc(cameraName(c))}"></button>` : '')).join('')
    + `<button class="mk cap" style="left:${pc(flashEnd(s))}" data-u="${tOf(s, flashEnd(s))}" aria-label="Envelope" data-hint="The envelope: where the object can be"></button>`;
}
function partHtml(s, i) {
  const first = i > 0 && segs[i - 1].sup !== s.sup;
  return `<div class="part ${s.kind}${first ? ' first' : ''}" data-part="${s.sub ?? s.sup}" style="left:${pc(s.u0)};width:${pc(s.u1 - s.u0)}">
    <span class="bar"></span>${marks(s)}<span class="rest"></span></div>`;
}

// Mission clock only; the stage is already lit in the topbar.
const readout = () => (motion.data ? `<b>${clock(motion.t)}</b><span>/ ${clock(duration())}</span>` : '');

const speedHint = () => { const m = mission(); return `Speed · 1× is recorded time${m ? ` · the ${clock(m.T)} mission plays in ${clock(m.T / P.mult)} at ${P.mult}×` : ''} · click for faster, shift-click for slower`; };
function cycleSpeed(dir) {
  P.mult = SPEEDS[(SPEEDS.indexOf(P.mult) + dir + SPEEDS.length) % SPEEDS.length];
  const b = el.querySelector('#d-speed');
  b.textContent = `${P.mult}×`; b.setAttribute('aria-label', `Playback speed ${P.mult}×`); b.dataset.hint = speedHint();
}
function html() {
  return `
    <button class="sq speed" id="d-speed" aria-label="Playback speed ${P.mult}×" data-hint="${speedHint()}">${P.mult}×</button>
    <div class="sqs" data-plan-id="SHELL.dock.transport" aria-label="Playback">
      <button class="sq" id="d-prev" aria-label="Previous view" data-hint="Back to the previous view">${ic('prev')}</button>
      <button class="sq play" id="d-next" aria-label="Next view" data-hint="Play to the next view and stop (space)">${ic('next')}</button>
      <button class="sq" id="d-play" aria-label="Play all" data-hint="Play everything to the end (shift+space)">${ic('play')}</button>
      <button class="sq" id="d-loop" aria-pressed="${P.loop}" aria-label="Loop" data-hint="Loop: start again at the end">${ic('loop')}</button>
    </div>
    <div class="tl run">
      ${segs.map(partHtml).join('')}
      <div class="head" style="left:${pc(P.u)}"></div>
      <input type="range" id="d-scrub" min="0" max="1" step="0.0005" value="${P.u}" aria-label="Run timeline">
    </div>
    <div class="time" data-hint="Mission clock · playhead time / recorded mission length">${readout()}</div>
`;
}

let el;
// The bar grows to fit the mission's band rows and vehicle lanes; without a mission it stays 48 px.
function size() {
  const L = motion.data ? layout() : null, root = document.documentElement.style;
  root.setProperty('--footer-height', L ? `${L.height + 20}px` : '48px');
  root.setProperty('--track-mid', L ? `${L.lanesTop + L.lanesH / 2}px` : '50%');
}
function draw() { segs = program(); size(); el.innerHTML = html(); paint(); }
function paint() {
  if (!el?.querySelector('.tl.run')) return;
  el.querySelector('.tl.run .head').style.left = pc(P.u);
  const cur = segAt(segs, P.u);
  for (const n of el.querySelectorAll('.tl.run .part')) {
    const s = segs.find(x => (x.sub ?? x.sup) === n.dataset.part);
    const f = s ? Math.max(0, Math.min(1, frac(s, P.u))) : 0;
    n.style.setProperty('--fill', pc(f)); n.style.setProperty('--fill-n', f);
    n.classList.toggle('on', s === cur);
    n.classList.toggle('sup-on', s?.sup === cur.sup);
  }
  el.querySelector('.time').innerHTML = readout();
  const scrub = el.querySelector('#d-scrub');
  if (document.activeElement !== scrub) scrub.value = P.u;
  for (const [id, mode, label, icon] of [['#d-next', 'next', 'Next view', 'next'], ['#d-play', 'all', 'Play all', 'play']]) {
    const b = el.querySelector(id), on = P.playing === mode, want = on ? 'Pause' : label;
    if (b.getAttribute('aria-label') !== want) { b.setAttribute('aria-label', want); b.innerHTML = ic(on ? 'pause' : icon); }
  }
}

// Vehicle id under a click on the mission lanes, or null.
function laneAt(x, y) {
  const lane = el.querySelector('.part.motion .lanes'); if (!lane || !motion.data) return null;
  const r = lane.getBoundingClientRect();
  if (x < r.left || x > r.right || y < r.top || y > r.bottom) return null;
  const vs = motion.data.vehicles;
  return vs[Math.min(vs.length - 1, Math.floor((y - r.top) / r.height * vs.length))].id;
}

// Hover text for the point under the pointer: the view there, or on the mission the vehicle and
// what it is doing at that time.
const SUP = { ENV: 'Envelope', SCAN: 'Scan' };
function describe(x, y) {
  const tl = el.querySelector('.tl.run'), r = tl.getBoundingClientRect(), u = clamp((x - r.left) / r.width);
  const s = segAt(segs, u), f = frac(s, u), where = `${SUP[s.sup] ?? s.sup} › ${s.label}`;
  if (s.kind === 'cams') { const c = camAt(s, f); return `<b>${c == null ? 'Envelope' : `Camera ${c + 1} silhouette`}</b><br>Click to jump here`; }
  if (s.kind !== 'motion') return `<b>${where}</b><br>Click to jump here`;
  const t = f * (s.T || 0), v = laneAt(x, y) && motion.data.vehicles.find(q => q.id === laneAt(x, y));
  if (!v) return `<b>Mission ${clock(t)}</b> of ${clock(s.T)}<br>Click to jump here · click a robot's lane to follow it`;
  const ph = at(v, t).phase, following = state.follow === v.id;
  return `<b>${vehicleName(v)}</b> · ${PHASES[ph] ?? ph} · ${clock(t)}<br>Click to ${following ? 'stop following' : 'follow with the camera'}`;
}

// The playhead follows stage navigation from the topbar.
function follow() {
  if (P.applying || !segs.length) return;
  const { sup, sub } = active();
  const s = segs.find(x => x.sup === sup.id && (!x.sub || x.sub === sub.id));
  stop();
  if (s) { if (segAt(segs, P.u) !== s) apply(s.u0); return; }
  // Views outside the timeline: Setup sits before it, Cloud and Score after it.
  P.u = sup.id === 'SCENE' ? 0 : 1;
  if (motion.data) seek(P.u ? duration() : 0); else paint();
}

export function mountDock() {
  el = document.getElementById('dock-controls');
  el.addEventListener('click', e => {
    const b = e.target.closest('button'); if (!b) return;
    if (b.dataset.u != null) { stop(); apply(+b.dataset.u); }
    else if (b.id === 'd-prev') prevBreak();
    else if (b.id === 'd-next') playToNext();
    else if (b.id === 'd-play') play();
    else if (b.id === 'd-speed') cycleSpeed(e.shiftKey ? -1 : 1);
    else if (b.id === 'd-loop') { P.loop = !P.loop; b.setAttribute('aria-pressed', P.loop); }
  });
  let down = null;
  el.addEventListener('pointerdown', e => { if (e.target.id === 'd-scrub') down = [e.clientX, e.clientY]; });
  el.addEventListener('pointermove', e => { if (e.target.id === 'd-scrub') floatHint(e.target, describe(e.clientX, e.clientY), e.clientX); });
  el.addEventListener('pointerout', e => { if (e.target.id === 'd-scrub') hideHint(); });
  el.addEventListener('pointerup', e => {
    if (e.target.id !== 'd-scrub' || !down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4) return;
    const v = laneAt(e.clientX, e.clientY);
    if (v) set({ follow: state.follow === v ? null : v }, 'view');
  });
  el.addEventListener('input', e => { if (e.target.id === 'd-scrub') { stop(); apply(+e.target.value); } });
  // Keys work everywhere except text fields and buttons outside the bar (space on a bar button plays).
  const ignore = e => e.target.closest?.('input:not(#d-scrub),select,textarea,dialog') || (e.target.closest?.('button') && !e.target.closest('#dock-controls')) || e.metaKey || e.ctrlKey || e.altKey;
  const KEYS = { ',': () => jump(-1), '.': () => jump(1), ' ': e => { e.preventDefault(); (e.shiftKey ? play : playToNext)(); } };
  document.addEventListener('keydown', e => { if (!ignore(e)) KEYS[e.key]?.(e); });
  onNav(follow);
  // Camera count and mission length come with the run; redraw the bar when either changes.
  let shape = '';
  const reshape = () => {
    const k = [D.layout?.inst?.cameras?.length ?? 0, motion.data ? duration() : 0, motion.data?.vehicles?.length ?? 0].join('/');
    if (k === shape) return paint();
    shape = k; draw(); follow();
  };
  ['data', 'scan'].forEach(t => on(t, reshape));
  let followed = state.follow;
  on('view', () => { if (state.follow !== followed) { followed = state.follow; draw(); } });
  onMotion(reshape);
  // Time ticks are spaced in pixels: redraw when the bar changes width.
  let w = 0;
  new ResizeObserver(([e]) => { const x = Math.round(e.contentRect.width); if (Math.abs(x - w) > 40) { w = x; draw(); } }).observe(el.closest('.dock') ?? document.body);
  draw(); follow();
}
