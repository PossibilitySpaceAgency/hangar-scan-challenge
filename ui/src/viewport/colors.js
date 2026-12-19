// Colour scales for coverage cells. Categories are distinguishable without hue alone (lightness steps).
export const VIEW_COLORS = ['#e5484d', '#d9a441', '#3fa7a0', '#6cb4ff'];
export const VIEW_LABELS = ['0 views (blind)', '1 view', '2 views', '3+ views'];

// Dark-to-light ramp for GSD (finer is darker blue-green, coarser is yellow).
const RAMP = [[0.0, [38, 70, 120]], [0.5, [47, 150, 160]], [1.0, [235, 215, 120]]];
export function ramp(t) {
  t = Math.min(1, Math.max(0, t));
  for (let i = 1; i < RAMP.length; i++) {
    if (t <= RAMP[i][0]) {
      const [t0, c0] = RAMP[i - 1], [t1, c1] = RAMP[i], u = (t - t0) / (t1 - t0);
      return c0.map((v, k) => (v + (c1[k] - v) * u) / 255);
    }
  }
  return RAMP[RAMP.length - 1][1].map(v => v / 255);
}
export const rampCss = () => `linear-gradient(90deg,${[0, 0.5, 1].map(t => '#' + ramp(t).map(v => Math.round(v * 255).toString(16).padStart(2, '0')).join('')).join(',')})`;
export const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255);
