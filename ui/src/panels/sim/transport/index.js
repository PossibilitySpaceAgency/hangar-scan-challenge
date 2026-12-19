import { mountTimeline } from "./timeline.js";
import { cameraName } from '../../../format.js';
import { state, on, set } from '../../../state.js';
import { D } from '../../../data.js';
import { tip } from '../../../chrome/tip.js';

// Transport for pass 1: steps the selected camera through the installation (play/pause, step, scrub, speed).
// It replays what exists. Run (wired in mountRun) starts a new case run on the server.
export function mountTransport(tr) {
  tr.innerHTML = `<button class="vb flat" id="t-first">|&lt;</button><button class="vb flat" id="t-prev">&lt;</button><button class="vb flat" id="t-play">Play</button><button class="vb flat" id="t-next">&gt;</button><button class="vb flat" id="t-last">&gt;|</button>
    <input type="range" id="t-scrub" min="0" max="1" step="1" value="0" aria-label="Scrub">
    <select id="t-speed" aria-label="Speed"><option value="2000">0.5x</option><option value="1000" selected>1x</option><option value="250">4x</option></select>
    <span class="tm" id="t-time"></span>`;
  const $ = s => tr.querySelector(s);
  const n = () => D.layout?.inst?.cameras.length ?? 0;
  tip($('#t-first'), 'Go to the first camera.', 'top'); tip($('#t-prev'), 'Step to the previous camera.', 'top');
  tip($('#t-play'), 'Play: step through the cameras one by one, showing each frustum. Pass 1 has no time axis; the transport walks the installation.', 'top');
  tip($('#t-next'), 'Step to the next camera.', 'top'); tip($('#t-last'), 'Go to the last camera.', 'top');
  tip($('#t-scrub'), 'Scrub through the cameras of the active layout.', 'top'); tip($('#t-speed'), 'Playback speed: time spent on each camera.', 'top');
  let timer = null;
  const go = i => { const k = n(); if (!k) return; set({ selCam: ((i % k) + k) % k, selCell: null }, 'select', 'view'); };
  const stop = () => { clearInterval(timer); timer = null; $('#t-play').textContent = 'Play'; };
  const sync = () => {
    const k = n(), i = state.selCam;
    $('#t-scrub').max = Math.max(0, k - 1); $('#t-scrub').value = i ?? 0;
    $('#t-time').textContent = i == null ? `${k} cameras` : `${cameraName(D.layout.inst.cameras[i])}  ${i + 1} / ${k}`;
  };
  $('#t-first').onclick = () => go(0); $('#t-last').onclick = () => go(n() - 1);
  $('#t-prev').onclick = () => go((state.selCam ?? 0) - 1); $('#t-next').onclick = () => go((state.selCam ?? -1) + 1);
  $('#t-scrub').oninput = e => go(+e.target.value);
  $('#t-play').onclick = () => {
    if (timer) return stop();
    $('#t-play').textContent = 'Pause';
    timer = setInterval(() => go((state.selCam ?? -1) + 1), +$('#t-speed').value);
  };
  $('#t-speed').onchange = () => { if (timer) { stop(); $('#t-play').click(); } };
  ['select', 'data'].forEach(t => on(t, sync)); sync();
  on("stage",stop); mountTimeline(tr);
}
