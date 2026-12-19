// Shot direction: what each stage shows when it opens, and the run timeline that strings them
// together. Every stage and substage opens on its directed shot (layers, filters, camera). A layer
// the user toggles holds until they change stage; "Restore stage defaults" re-applies the shot.
import { D } from '../data.js';
import { motion, duration } from '../motion.js';

const OFF = { structure: false, volume: false, fov: false, coverage: false, envelope: false, ghost: false, treatments: false };
const NO_SPACE = { candidate: false, unresolved: false, ruled_out: false };

// frame: 'hangar' (whole site), 'object' (fit the object, pad = distance factor), 'heatmap' (Score samples).
export const SHOTS = {
  // Setup: what is deployed before the scan. The object as delivered, hangar, control targets, fixed cameras.
  SCENE: { layers: { structure: true, treatments: true, fov: true, ghost: true }, frame: 'hangar', preset: 'iso' },
  // Placement: where the fixed cameras sit and what each one covers, from above.
  'ENV.PLC': { layers: { structure: true, fov: true, coverage: true }, frame: 'hangar', preset: 'top' },
  // Camera views: per-cell visibility of the search volume; playback steps through each camera.
  'ENV.COV': { layers: { fov: true, coverage: true }, frame: 'hangar', preset: 'iso' },
  // Envelope: where the object could be. The whole hangar, so every camera's silhouette projection on
  // the walls and floor is in view while playback flashes them, then the candidate envelope.
  'ENV.RUN': { layers: { structure: true, envelope: true }, env: { candidate: true, unresolved: true }, envView: 'classes', frame: 'hangar', preset: 'iso' },
  // Hardware: the fleet at home with the wall targets it localises against.
  // Fleet: from the object, looking at the robots and their sensors at home (project lead 12/18 14:50 PT).
  'SCAN.PLT': { layers: { structure: true, treatments: true }, frame: 'fleet', preset: 'iso' },
  // Motion: robots, paths and sensor frusta around the object, wide enough to see both vehicles.
  'SCAN.MOT': { layers: { structure: true, ghost: true }, frame: 'object', preset: 'iso', pad: 2.6 },
  // Cloud: the end of the mission over the object it scanned.
  'SCAN.CLD': { layers: { structure: true, ghost: true }, frame: 'object', preset: 'iso', pad: 1.3 },
  // Score: the Judge heatmap (within 3 mm / 3–100 mm / missed) on the object.
  SCORE: { layers: { structure: true }, frame: 'heatmap', preset: 'iso' },
  SUBMIT: { layers: { structure: true }, frame: 'hangar', preset: 'iso' },
};

// Setup walks the deployment playbook (agents/plan/deployment-playbook.md): one shot per step.
// sim says what the simulator models of that step today; the rest is field procedure.
export const SETUP_STEPS = [
  { id: 'map', label: 'Site map', q: 'Does the supplied map match the as-built hangar?', sim: 'Map STL is exact truth', tone: 'good',
    shot: { layers: { structure: true, volume: true }, frame: 'hangar', preset: 'iso' } },
  { id: 'ctrl', label: 'Control network', q: 'Coded wall targets surveyed into the map frame, about 10 % held back as checks.', sim: 'Surveyed at 0.5 mm, all used', tone: 'warn',
    shot: { layers: { structure: true, treatments: true }, frame: 'hangar', preset: 'front' } },
  { id: 'cams', label: 'Fixed cameras', q: 'Install, survey and calibrate each camera; quarantine one that drifts.', sim: 'Nominal poses assumed', tone: 'warn',
    shot: { layers: { structure: true, fov: true }, frame: 'hangar', preset: 'top' } },
  { id: 'robots', label: 'Robot commissioning', q: 'Home and chargers in the SE corner, geofence, 2 m drone separation, avoidance test.', sim: 'Home, separation and avoidance modelled', tone: 'good',
    shot: { layers: { structure: true, treatments: true }, focus: [36, -32, 1], span: 9 } },
  { id: 'object', label: 'Object in place', q: 'The object to scan is parked; nothing tells the system where.', sim: 'STL placed at the case pose', tone: 'good',
    shot: { layers: { structure: true, ghost: true }, frame: 'object', preset: 'iso', pad: 2.2 } },
  { id: 'safety', label: 'Safety and network', q: 'Closed scan zone, one stop chain for Spot and the drones, defined behaviour on link loss.', sim: 'Collision log only', tone: 'bad' },
  { id: 'base', label: 'Acceptance baseline', q: 'Empty hangar shows no candidate space; a known test article passes.', sim: 'Empty-hangar envelope: 0 false positives', tone: 'good' },
];
export const setupStep = id => SETUP_STEPS.find(s => s.id === id);

export function shot(id, supId, override) {
  const s = override ?? SHOTS[id] ?? SHOTS[supId] ?? SHOTS.SCENE;
  return { ...s, layers: { ...OFF, ...s.layers }, env: { ...NO_SPACE, ...(s.env ?? {}) } };
}

// The run timeline. Widths are display weights, not seconds: motion gets most of the bar because
// it is the only segment with real time in it. Speed is a multiple of recorded time: at 1× the
// mission takes as long as the recorded run, at the default 10× a tenth of it. The views before
// the mission are short beats of wall time. Widths are playback time at DEFAULT_SPEED, so at the
// default the playhead moves at one steady rate.
export const SPEEDS = [1, 2, 5, 10, 20, 50];
export const DEFAULT_SPEED = 10;
const BEAT = 2.5, FLASH = 0.7;
export function program() {
  const n = D.layout?.inst?.cameras?.length ?? 0, T = duration();
  // Setup, Cloud and Score are single views: open them from the topbar (project lead 12/18 13:51 PT).
  const segs = [
    // Envelope is one bar: each camera's silhouette flashes in turn, then it stops on the envelope
    // (project lead 12/18 14:49 PT). Cameras and Coverage stay one click away in the topbar.
    { sup: 'ENV', sub: 'ENV.RUN', label: 'Envelope', kind: n ? 'cams' : 'beat', n, secs: n ? FLASH * n + BEAT : BEAT },
    { sup: 'SCAN', sub: 'SCAN.PLT', label: 'Fleet', kind: 'beat' },
    { sup: 'SCAN', sub: 'SCAN.MOT', label: 'Mission', kind: motion.data ? 'motion' : 'beat', T },
  ];
  for (const s of segs) s.secs ??= BEAT;
  const width = s => (s.kind === 'motion' ? s.T / DEFAULT_SPEED : s.secs);
  const W = segs.reduce((a, s) => a + width(s), 0);
  let x = 0;
  for (const s of segs) { s.u0 = x / W; x += width(s); s.u1 = x / W; }
  return segs;
}

export const segAt = (segs, u) => segs.find(s => u < s.u1) ?? segs.at(-1);
