import * as THREE from 'three';
import { motion } from '../motion.js';
// Where the user is: active superstage, its sub-stage, panel folds. Persisted per browser.
// The legacy viewport and panels key on state.stage, so each sheet node maps to one legacy stage.
import { set, state } from '../state.js';
import { by, kids, superstages } from './plan.js';
import { shot, setupStep } from './direction.js';
import { view } from '../viewport/scene.js';

const KEY = 'hsc-shell-v1';
export const nav = (() => { try { return { sup: null, sub: {}, fold: { left: false, right: false }, ...JSON.parse(localStorage.getItem(KEY) || '{}') }; } catch { return { sup: null, sub: {}, fold: { left: false, right: false } }; } })();
const subs = new Set();
export const onNav = fn => subs.add(fn);
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(nav)); } catch { /* private mode */ } };

const LEGACY = { SCENE: 'Scene', 'ENV.SEN': 'Sensors', 'ENV.PLC': 'Placement', 'ENV.COV': 'Coverage', 'ENV.RUN': 'Envelope', 'SCAN.SEN': 'Acquire', 'SCAN.PLT': 'Acquire', 'SCAN.MOT': 'Acquire', 'SCAN.CLD': 'Cloud', SCORE: 'Score' };
export const legacyStage = id => LEGACY[id] ?? 'Scene';

// Where a superstage opens before the user picks a tab: Envelope lands on Run, the object and its
// envelope, not on hardware selection (UX-033).
const LANDING = { ENV: 'ENV.RUN' };
export const workflowTabs = id => kids(id, 'left-tab')
    .filter(t => !['ENV.SEN', 'SCAN.SEN'].includes(t.id))
    .map(t => t.id === 'SCAN.PLT' ? { ...t, name: 'Fleet', purpose: 'The robots, their sensors and cost.' } : t);
export function active() {
  const sups = superstages();
  const sup = by[nav.sup] && sups.includes(by[nav.sup]) ? by[nav.sup] : (by.ENV ?? sups[0]);
  const tabs = workflowTabs(sup.id);
  const sub = tabs.length ? (tabs.find(t => t.id === (nav.sub[sup.id] ?? LANDING[sup.id])) ?? tabs[0]) : sup;
  return { sup, sub, tabs };
}

export function go(supId, subId) {
  nav.sup = supId ?? active().sup.id;
  if (subId) { nav.sub[nav.sup] = subId; nav.fold.left = false; }
  save();
  const { sup, sub } = active(), stage = legacyStage(sub.id);
  // Each stage opens on its directed shot; layer choices made on the previous stage do not carry over.
  const s = shot(sub.id, sup.id);
  set({ stage, setupStep: null, layers: s.layers, env: s.env, pins: {}, ...(s.envView ? { envView: s.envView } : {}), depthScore: false, selProduct: null, back: null, selCam: null, selCell: null, region: null, mask: null }, 'stage', 'select', 'view');
  subs.forEach(fn => fn());
  frame(s);
}
// Camera for a shot. Later data (a heatmap, a mesh) reframes through the viewport's own listeners.
// Look from the object at the fleet's home positions; false when there is no recorded fleet.
function fleetFrame() {
  const homes = (motion.data?.vehicles ?? []).map(v => v.home).filter(Boolean);
  if (!homes.length || !view.fitFrom) return false;
  view.glide(() => view.fitFrom(homes.map(p => new THREE.Vector3(p[0], p[1], (p[2] ?? 0) + 0.5))));
  return true;
}
// Every directed shot flies from the current view instead of cutting (smooth playback and video).
export function frame(s) {
  if (!view.fitObject) return;
  if (s.frame === 'fleet' && fleetFrame()) return;
  if (s.focus) { view.focus(s.focus, s.span ?? 10); return; }
  if (s.frame === 'heatmap' && view.fitHeatmap?.()) return;
  const hangar = s.frame === 'hangar' || s.frame === 'fleet';
  view.glide(() => (hangar ? view.fitHangar(s.preset) : view.setPreset(s.preset ?? 'iso', s.pad)));
}
export const currentShot = () => { const { sup, sub } = active(), step = setupStep(state.setupStep); return step?.shot && sup.id === 'SCENE' ? shot('SCENE', 'SCENE', step.shot) : shot(sub.id, sup.id); };
// One step of the Setup playbook: its own layers and camera, still on the Setup stage.
export function goStep(id) {
  const step = setupStep(id);
  if (active().sup.id !== 'SCENE') go('SCENE');
  if (!step?.shot) { set({ setupStep: id ?? null }, 'view'); return; }
  const s = shot('SCENE', 'SCENE', step.shot);
  set({ setupStep: id, layers: s.layers, env: s.env, pins: {} }, 'view');
  frame(s);
}
export function fold(side, value = !nav.fold[side]) { nav.fold[side] = value; save(); subs.forEach(fn => fn()); }
