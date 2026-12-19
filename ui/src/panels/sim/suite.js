import { getJSON } from '../../api.js';

export let suite;
export async function loadSuite() {
  suite = await getJSON('/api/cases');
}

// Keep saved runs addressable by ID, but only offer current cases and explicit demo fixtures.
// Same labels as README § Results and the Blueprint table: weak objects are named, not hidden.
const CAVEAT = { b787: 'stress case', 'process-vessel': 'known limit', 'patrol-vessel': 'known limit',
  'shuttle-orbiter': 'known limit', 'crawler-transporter': 'known limit', 'truss-bridge': 'known limit' };
export const caseCaveat = id => CAVEAT[id] ?? '';
// An uploaded STL has no catalogue name: the shell names it after the file (shell/input.js).
let uploadName = null;
export const setUploadName = name => { uploadName = name || null; };
export const caseLabel = id => id === 'upload' ? uploadName ?? 'Uploaded scan' : suite?.case.find(c => c.id === id)?.name ?? id?.replaceAll('-', ' ') ?? '';
export const selectable = id => !suite?.case.length || id.startsWith('demo-') || suite.case.some(c => c.id === id);
export function caseOptions(saved) {
  const options = new Map((suite?.case ?? []).map(c => [c.id, caseLabel(c.id) + (c.mesh_present ? '' : ' (no mesh)')]));
  for (const { case: id } of saved ?? []) {
    if (!id.startsWith('fault-') && selectable(id) && !options.has(id)) options.set(id, caseLabel(id));
  }
  return options;
}

// D36: benchmark on ground-friendly real objects; the 787 is a stress case, never the default.
export const DEFAULT_CASE = 'concave-machine';
export function firstRunnable() {
  const ok = x => x.mesh_present && x.placements.some(q => !q.held_out);
  const first = suite?.case.find(x => x.id === DEFAULT_CASE && ok(x)) ?? suite?.case.find(x => ok(x) && x.id !== 'b787') ?? suite?.case.find(ok);
  return [first?.id ?? null, first?.placements.find(q => !q.held_out)?.name ?? null];
}
