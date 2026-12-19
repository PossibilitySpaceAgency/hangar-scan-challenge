// Placement A reruns at aa64f33 (agents/research/joint-runs/README.md).
// Only these exact older recordings predate the one-drone minimum.
const corrected = new Map([
  ['6c18a78529b0eeb66949', '64.6'],
  ['5bf0bb5603c92c872703', '63.1'],
  ['3c9122c05adbcf74941e', '77.7'],
]);

export function replayLabel(run) {
  const pct = corrected.get(run);
  return pct ? `Benchmark with 1 drone · ${pct}% at 3 mm. Earlier ground-only replay` : '';
}
