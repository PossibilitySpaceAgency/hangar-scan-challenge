// Single shared UI state and a tiny topic bus. Panels read state and call the server; no geometry here.
const KEY = 'hsc-ui-state-v1';
const saved = (() => { try { return JSON.parse(localStorage.getItem(KEY) || '{}'); } catch { return {}; } })();

export const STAGES = ['Scene','Sensors','Placement','Coverage','Envelope','Acquire','Cloud','Score'];

export const state = {
  stage: 'Scene',
  study:{mode:'painted',up:false,slice:'worst',part:null,compare:null},
  layout: null,          // active layout name
  sweep: null,           // crane-sweep subfolder of the layout (e.g. crane+12); null = crane parked
  compare: [],           // layout names shown side by side in Placement results
  caseName: null,        // Sim case (object) name
  placement: null,
  selProduct:null, selBomLine:null, back:null,
  chosen:{}, shortlists:{}, modes:{}, range:50, modality:'area-camera',
  weights:{Price:2,Sampling:4,Time:1,Field:1}, groups:{}, assembly:null,
  selCam: null,          // index into installation.cameras
  selCell: null,         // flat cell index in the active coverage grid
  exp: false,
  layers: { structure: true, volume: true, fov: false, coverage: false, envelope: false, ghost: false },
  cov: { mode: 'views', min: 1, deficient: false, opacity: 0.55, scale: 0.9, x: null, y: null, z: null },
  env: { candidate: true, unresolved: true, ruled_out: false },
  pins: {},
  ...saved,
};
if (!STAGES.includes(state.stage)) { state.stage='Scene'; saved.layers=null; state.layers={structure:true,volume:true}; }
state.depthScore=false;
state.layers = { ...state.layers, ...(saved.layers || {}) };
state.cov = { ...state.cov, ...(saved.cov || {}) };

const subs = new Map();
export function on(topic, fn) {
  if (!subs.has(topic)) subs.set(topic, new Set());
  subs.get(topic).add(fn);
  return () => subs.get(topic).delete(fn);
}
// topics: stage, data (layout/case/envelope loaded), view (layers, clip, colour), select (camera/cell)
export function set(patch, ...topics) {
  if ('selCam' in patch && !('back' in patch)) state.back=null;
  if ('selCam' in patch && !('selFrom' in patch)) state.selFrom=null; // timeline steps set 'timeline'
  Object.assign(state, patch);
  persist();
  for (const t of topics) for (const fn of subs.get(t) ?? []) fn(state);
}
export function emit(...topics) { set({}, ...topics); }
function persist() {
  const { stage, depthScore, layout, sweep, caseName, placement, exp, pins, layers, cov, env, compare, chosen, shortlists, modes, range, modality, weights, groups, assembly } = state;
  try { localStorage.setItem(KEY, JSON.stringify({ stage, depthScore, layout, sweep, caseName, placement, exp, pins, layers, cov, env, compare, chosen, shortlists, modes, range, modality, weights, groups, assembly })); } catch { /* ignore */ }
}

export function chooseLayer(key, value) {
  const pins = { ...state.pins, [key]: value };
  if (Object.hasOwn(state.env, key)) {
    set({ pins, env: { ...state.env, [key]: value }, layers: { ...state.layers, envelope: true } }, 'view');
  } else set({ pins, layers: { ...state.layers, [key]: value } }, 'view');
}
