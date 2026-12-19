// A running scan job, as it lands (project lead 12/18: "each runstep … some kind of activity/draw in the
// view"). Polls /api/jobs/<id>/live (src/hangar/lab/live.py) and loads each file once it appears:
// planner input, Spot's stations, the drone legs, capture counts, the fused cloud. Emits 'live'.
import { getFresh, getArray } from './api.js';
import { emit } from './state.js';

export const live = { job: null, files: [], obs: { drone: {}, ground: 0 }, cloud: false, data: {}, points: null };
let timer = 0;
const JSON_FILES = ['scan_targets.json', 'ground-plan.json', 'drone-plan.json', 'registration.json', 'fuse.json'];

async function poll(id) {
  const s = await getFresh(`/api/jobs/${id}/live`).catch(() => null);
  if (live.job !== id) return;
  if (s) {
    Object.assign(live, { files: s.files, obs: s.obs ?? live.obs });
    // The drone plan grows by round: reload it when the round changes (its file name stays).
    for (const f of JSON_FILES.filter(f => s.files.includes(f) && (!live.data[f] || f === 'drone-plan.json'))) {
      const d = await getFresh(`/api/jobs/${id}/live/${f}`).catch(() => null);
      if (d && live.job === id) live.data[f] = d;
    }
    if (s.cloud && !live.points) {
      const p = await getArray(`/api/jobs/${id}/live/points.bin`).catch(() => null);
      if (p && live.job === id) { live.points = p.data; live.cloud = true; }
    }
    emit('live');
  }
  timer = setTimeout(() => poll(id), 2000);
}

export function startLive(id) {
  clearTimeout(timer);
  Object.assign(live, { job: id, files: [], obs: { drone: {}, ground: 0 }, cloud: false, data: {}, points: null });
  emit('live');
  poll(id);
}
// Stop polling; `clear` also drops the drawing (once the finished run's own layers take over).
export function stopLive(clear = false) {
  clearTimeout(timer);
  live.job = null;
  if (clear) Object.assign(live, { files: [], data: {}, points: null, cloud: false, obs: { drone: {}, ground: 0 } });
  emit('live');
}
export const captures = () => Object.values(live.obs.drone ?? {}).reduce((a, b) => a + b, 0);
