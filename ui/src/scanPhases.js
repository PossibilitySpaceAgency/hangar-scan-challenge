// Progress uses a zero-based index per platform. Completed logs interleave
// platforms and may contain only the ground route or only the aerial phases.
export const groundScan = 'Ground Scan';
export const aerial = ['Aerial Survey', 'Aerial Scan'];
const fixed = ['Target Survey', 'Station Scan'];

export function phaseName(platform, index) {
  if (platform === 'ground') return groundScan;
  if (platform === 'drone') return aerial[index] ?? 'Aerial planning';
  if (platform === 'fixed-tls') return fixed[index] ?? 'Station planning';
  return 'Scan';
}

export function scanPhase(rows, i, stage) {
  const row = rows?.[i];
  const platform = row?.platform ?? row?.acquisition;
  if (platform === 'drone') {
    const prior = rows.slice(0, i).filter(r => (r.platform ?? r.acquisition) === 'drone');
    return phaseName(platform, prior.length);
  }
  if (platform) return phaseName(platform, i);
  if (stage === 'ground-drone') return i === 0 ? groundScan : phaseName('drone', i - 1);
  return phaseName(stage, i);
}

export function progressLabel(line) {
  const match = line?.match(/^([\w-]+) round (\d+) (\w+)$/);
  if (!match) return line;
  const [, platform, index, action] = match;
  // The planner makes one final call to check whether more work is needed.
  if (action === 'plan' && +index >= (platform === 'ground' ? 1 : 2)) return 'Checking for additional scans';
  const verb = { plan: 'planning', scan: 'scanning', fly: 'flying', localize: 'estimating poses' };
  return phaseName(platform, +index) + ' · ' + (verb[action] ?? action);
}
