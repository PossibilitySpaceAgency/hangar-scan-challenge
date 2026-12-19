// Mission segment of the run timeline (Rule 16), all in recorded time:
//   lanes         one per vehicle: its colour while working, faint in transit, warn on return home;
//                 capture ticks on the lane; event icons (take-off, landing, return home, swap, contact)
//   ruler         mm:ss ticks, and an "All home" marker where the last vehicle is back.
// Positions are fractions of the mission (0..1); dock.js places the segment on the run timeline.
import { motion, duration, events, PHASES } from '../motion.js';
import { esc } from './plan.js';

export const KEY = new Set(['takeoff', 'land', 'rth', 'swap', 'collision']);
const LANE = { ground: 'var(--ground)', drone: 'var(--drone)' };
const FILL = { transit: 'var(--faint)', walk: 'var(--faint)', rth: 'var(--warn)', takeoff: 'var(--good)', land: 'var(--good)', dock: 'none', swap: 'var(--line)' };
const GLYPH = { takeoff: '▲', land: '▼', rth: '↩', swap: '⚡', collision: '●' };
export const LANE_H = 12, LANE_GAP = 4, RULER_H = 14;
export const clock = s => { s = Math.max(0, Math.round(s)); const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, x = String(s % 60).padStart(2, '0'); return h ? `${h}:${String(m).padStart(2, '0')}:${x}` : `${m}:${x}`; };
export const vehicleName = v => (v.id === 'ground-1' ? 'Spot' : v.id.replace(/^drone-(\d+)$/, 'Drone $1'));
const nameOf = id => vehicleName({ id });
const pc = f => (100 * f).toFixed(3) + '%';

// Time the last vehicle is back home (its final dock), or null.
export function allHome() {
  const vs = motion.data?.vehicles ?? [];
  if (!vs.length) return null;
  return Math.max(...vs.map(v => { const ss = v.samples, k = ss.findLastIndex(s => s.phase !== 'dock'); return ss[k + 1]?.t ?? ss.at(-1)?.t ?? 0; }));
}

export function layout() {
  const n = motion.data?.vehicles?.length ?? 0, lanesH = n * LANE_H + Math.max(0, n - 1) * LANE_GAP;
  return { lanesTop: 2, lanesH, rulerTop: lanesH + 5, height: lanesH + 5 + RULER_H };
}

// followed: the vehicle the camera follows; its lane gets a highlight band.
function lanesSvg(followed, L) {
  const vs = motion.data.vehicles, T = duration() || 1;
  const y = k => k * (LANE_H + LANE_GAP);
  const band = vs.findIndex(v => v.id === followed);
  const hi = band < 0 ? '' : `<rect x="0" y="${y(band) - 2}" width="100" height="${LANE_H + 4}" fill="var(--hover)"/>`;
  const rects = vs.flatMap((v, k) => [`<rect x="0" y="${y(k)}" width="100" height="${LANE_H}" fill="var(--raise)"/>`].concat(v.samples.slice(0, -1).map((s, i) => {
    const fill = FILL[s.phase] ?? LANE[v.kind] ?? 'var(--ink)', w = v.samples[i + 1].t - s.t;
    return fill === 'none' || w <= 0 ? '' : `<rect x="${100 * s.t / T}" y="${y(k)}" width="${100 * w / T}" height="${LANE_H}" fill="${fill}"/>`;
  })));
  const caps = vs.flatMap((v, k) => v.captures.map(c => `<path d="M${(100 * c.t / T).toFixed(3)} ${y(k) + 2}v${LANE_H - 4}"/>`));
  return `<svg class="lanes" style="top:${L.lanesTop}px;height:${L.lanesH}px" viewBox="0 0 100 ${L.lanesH}" preserveAspectRatio="none" aria-hidden="true">${hi}${rects.join('')}<g class="caps" stroke="var(--panel)" stroke-width="1" opacity=".55">${caps.join('')}</g></svg>`;
}

export const keyEvents = () => events().filter(e => KEY.has(e.kind));
export const eventLabel = e => `${esc(nameOf(e.vehicle ?? ''))} · ${esc(PHASES[e.kind] ?? 'Contact' + (e.with ? ' with ' + e.with : ''))} · ${clock(e.t)}`;

// Everything inside the mission segment. tOf maps a mission fraction to the run timeline's u.
export function missionHtml(followed, tOf, widthPx) {
  const T = duration() || 1, L = layout(), vs = motion.data.vehicles;
  const row = id => Math.max(0, vs.findIndex(v => v.id === id));
  const evs = keyEvents().map(e => `<button class="ev ${e.kind}" style="left:${pc(e.t / T)};top:${L.lanesTop + row(e.vehicle) * (LANE_H + LANE_GAP) + LANE_H / 2}px" data-u="${tOf(e.t / T)}" aria-label="${eventLabel(e)}" data-hint="${eventLabel(e)}">${GLYPH[e.kind] ?? ''}</button>`).join('');
  const step = [5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600].find(x => widthPx * x / T >= 80) ?? 3600;
  const home = allHome();
  let ruler = '';
  for (let t = step; t < T - step * 0.4; t += step) if (home == null || Math.abs(t - home) / T * widthPx > 44) ruler += `<span class="tt" style="left:${pc(t / T)}">${clock(t)}</span>`;
  const homeLine = home == null ? '' : `<span class="home" style="left:${pc(home / T)};top:${L.lanesTop - 2}px;height:${L.rulerTop - L.lanesTop + 2}px"></span>`;
  const homeTag = home == null ? '' : `<button class="tt home-t" style="left:${pc(home / T)}" data-u="${tOf(home / T)}" data-hint="Last vehicle home · scan time ${clock(home)}">All home ${clock(home)}</button>`;
  return `${lanesSvg(followed, L)}${homeLine}${evs}<div class="ruler" style="top:${L.rulerTop}px">${ruler}${homeTag}</div>`;
}
