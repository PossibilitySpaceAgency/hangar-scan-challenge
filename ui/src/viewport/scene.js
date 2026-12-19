import { mountFraming } from './framing.js';
import * as study from './layers/study.js';
import * as exposure from './layers/exposure.js';
import * as targets from './layers/targets.js';
import * as motionLayer from './layers/motion.js';
import * as treatments from './layers/treatments.js';
import * as heatmap from './layers/heatmap.js';
import * as liveLayer from './layers/live.js';
import { onMotion, motion as motionState, at as motionAt } from '../motion.js';
import { mountDepth } from './layers/depth.js';
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { ViewHelper } from 'three/examples/jsm/helpers/ViewHelper.js';
import { state, set, on } from '../state.js';
import { D } from '../data.js';
import * as structure from './layers/structure.js';
import * as volume from './layers/volume.js';
import * as frusta from './layers/frusta.js';
import * as coverage from './layers/coverage.js';
import * as maskRays from './layers/maskRays.js';
import * as envelope from './layers/envelope.js';
import { highlight } from './layers/regions.js';
import * as ghost from './layers/ghost.js';
import { cellCentre } from './layers/cells.js';
import { VIEW_COLORS, VIEW_LABELS, rampCss } from './colors.js';
import { ENV_COLORS } from './layers/envelope.js';
import { scanEnv } from '../scan.js';

export const PRESETS = {
  iso: { pos: [95, -105, 70], tgt: [0, 0, 8] },
  top: { pos: [0, -0.01, 150], tgt: [0, 0, 0] },
  front: { pos: [0, -140, 14], tgt: [0, 0, 12] },
  side: { pos: [140, 0, 14], tgt: [0, 0, 12] },
};
export let view = { setPreset: () => {} };

export function createViewport(host) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(devicePixelRatio);
  renderer.autoClear = false;
  host.append(renderer.domElement);
  const cam = new THREE.PerspectiveCamera(40, 1, 0.025, 1000);
  cam.up.set(0, 0, 1);
  const ctl = new OrbitControls(cam, renderer.domElement);
  const scene = new THREE.Scene();
  scene.background = new THREE.Color();
  const sun = new THREE.DirectionalLight(0xffffff, 1.5); sun.position.set(40, -60, 90);
  scene.add(new THREE.AmbientLight(0xffffff, 1.2), sun);
  const grid = new THREE.GridHelper(120, 24);
  grid.rotation.x = Math.PI / 2;
  scene.add(grid);
  function theme() {
    const css = getComputedStyle(document.documentElement);
    const color = key => css.getPropertyValue(key).trim();
    scene.background.set(color('--canvas'));
    grid.material.vertexColors = false;
    grid.material.color.set(color('--grid'));
    requestRender();
  }
  window.addEventListener('themechange', theme);
  const G = Object.fromEntries(['structure', 'volume', 'frusta', 'coverage', 'envelope', 'maskRays', 'ghost', 'region', 'study', 'exposure', 'targets', 'motion', 'treatments', 'heatmap', 'live'].map(n => [n, new THREE.Group()]));
  scene.add(...Object.values(G));
  // ViewHelper uses this rectangle for both rendering and pointer coordinates.
  const inset = document.createElement('div');
  inset.className = 'gizmo-bounds';
  host.append(inset);
  const vh = new ViewHelper(cam, inset);
  vh.center = ctl.target;
  vh.setLabelStyle('600 23px Inter, sans-serif', '#101518', 21);
  vh.setLabels('E', 'N', 'Up');
  // ViewHelper shares one material for all negative axes. Give W and S their own labels.
  for (const sprite of vh.children) {
    const label = { negX: 'W', negY: 'S' }[sprite.userData.type];
    if (!label) continue;
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 64;
    const pen = canvas.getContext('2d');
    pen.fillStyle = '#bcc8d1';
    pen.beginPath();
    pen.arc(32, 32, 21, 0, Math.PI * 2);
    pen.fill();
    pen.font = '600 23px Inter, sans-serif';
    pen.textAlign = 'center';
    pen.fillStyle = '#101518';
    pen.fillText(label, 32, 41);
    const map = new THREE.CanvasTexture(canvas);
    map.colorSpace = THREE.SRGBColorSpace;
    sprite.material = new THREE.SpriteMaterial({ map, toneMapped: false });
  }
  const legend = document.createElement('div'); legend.className = 'legend';
  const ghostLab = document.createElement('div'); ghostLab.className = 'ghostlab';
  host.append(legend, ghostLab);

  let dirty = true;
  const requestRender = () => { dirty = true; };
  ctl.addEventListener('change', requestRender);
  const setPreset = name => {
    const p = PRESETS[name]; if (!p) return;
    cam.position.set(...p.pos); ctl.target.set(...p.tgt); ctl.update(); requestRender();
  };
  let flight;
  mountFraming(view, host, cam, ctl, setPreset, () => {
    cancelAnimationFrame(flight); view.flying = false;
    vh.animating = false;
  }, requestRender);
  view.focus = (centre, span) => {
    view.stopCamera();
    cam.clearViewOffset();
    const from = cam.position.clone(), target = ctl.target.clone();
    const to = new THREE.Vector3(...centre);
    const end = from.clone().sub(target).setLength(Math.max(span * 1.8, 2)).add(to);
    const start = performance.now();
    function step(now) {
      const t = Math.min(1, Math.max(0, (now - start) / 550));
      const f = t*t*(3-2*t);
      cam.position.lerpVectors(from, end, f);
      ctl.target.lerpVectors(target, to, f);
      ctl.update();
      if (t < 1) flight = requestAnimationFrame(step); else view.flying = false;
    }
    view.flying = true;
    flight = requestAnimationFrame(step);
  };
  // Run a framing call, then fly there from where the camera was instead of cutting.
  view.glide = async (fit, ms = 900) => {
    const from = cam.position.clone(), target = ctl.target.clone();
    await fit();
    const end = cam.position.clone(), to = ctl.target.clone();
    cam.position.copy(from); ctl.target.copy(target); ctl.update();
    const start = performance.now();
    function step(now) {
      const t = Math.min(1, Math.max(0, (now - start) / ms)), f = t * t * (3 - 2 * t);
      cam.position.lerpVectors(from, end, f); ctl.target.lerpVectors(target, to, f); ctl.update();
      if (t < 1) flight = requestAnimationFrame(step); else view.flying = false;
    }
    cancelAnimationFrame(flight);
    view.flying = true;
    flight = requestAnimationFrame(step);
  };
  // Score opens on the Judge samples, framed on the object. False when no heatmap is loaded yet.
  view.fitHeatmap = () => {
    const b = heatmap.sphere(G.heatmap);
    if (!b) return false;
    view.stopCamera(); setPreset('iso'); view.focus(b.center.toArray(), b.radius * 1.6);
    return true;
  };
  theme();
  setPreset('iso');

  const updateMask = () => maskRays.update(G.maskRays, state, D, () => { paintLabels(); requestRender(); });
  const refresh = (...layers) => {
    const all = !layers.length, want = n => all || layers.includes(n);
    updateMask();
    study.update(G.study,state,D);
    exposure.update(G.exposure,state,D);
    targets.update(G.targets,state,D);
    motionLayer.update(G.motion,state,D);
    treatments.update(G.treatments, state);
    heatmap.update(G.heatmap, state);
    if (want('structure')) structure.update(G.structure, state, D, requestRender);
    if (want('volume')) volume.update(G.volume, state, D);
    if (want('frusta')) frusta.update(G.frusta, state, D);
    if (want('coverage')) coverage.update(G.coverage, state, D);
    if (want('envelope')) envelope.update(G.envelope, state, D);
    highlight(G.region, D.env, state.layers.envelope && state.env.candidate && !scanEnv(state) ? state.region : null);
    if (want('ghost')) ghost.update(G.ghost, state, D).then(() => {
      paintLabels(); requestRender();
    });
    paintLabels();
    requestRender();
  };

  function studyLabels(parts) {
    parts.push(...exposure.legend(state, D), ...targets.legend(state, D), ...motionLayer.legend(state), ...treatments.legend(state), ...heatmap.legend(state));
    if (state.layers.coverage && state.stage==='Coverage' && D.study?.multiview) parts.push(study.legend(state.study.mode,state.study.up));
  }

  function paintLabels() {
    const L = coverage.info.legend, parts = [];
    if (state.layers.coverage && L && D.layout?.arrays) {
      if (L.mode === 'views') VIEW_LABELS.forEach((t, i) => parts.push(`<span><i style="background:${VIEW_COLORS[i]}"></i>${t}</span>`));
      else if (L.mode === 'gsd') parts.push(`<span>GSD 0</span><span class="ramp" style="background:${rampCss()}"></span><span>${L.gmax.toFixed(1)} mm (p95)</span>`);
      else parts.push(`<span><i style="background:${VIEW_COLORS[3]}"></i>views ≥ 60° apart</span><span><i style="background:${VIEW_COLORS[1]}"></i>seen, narrow baseline</span><span><i style="background:${VIEW_COLORS[0]}"></i>blind</span>`);
      parts.push(`<span>${coverage.info.shown.toLocaleString('en-US')} of ${coverage.info.total.toLocaleString('en-US')} cells shown</span>`);
    }
    if (state.layers.envelope && (scanEnv(state) ?? D.env)) {
      parts.push(...[['candidate', 2], ['unresolved', 3], ['ruled out', 1]].filter(([n]) => state.env[n.replace(' ', '_')]).map(([n, k]) => `<span><i style="background:${ENV_COLORS[k]}"></i>${n}</span>`));
    }
    parts.push(...maskRays.legend(G.maskRays));
    studyLabels(parts);
    legend.innerHTML = parts.join('');
    legend.style.display = parts.length ? 'flex' : 'none';
    ghostLab.textContent = ghost.info.label;
    ghostLab.style.display = ghost.info.label ? 'block' : 'none';
  }

  function selectCamera(i) {
    const selCam=state.selCam===i ? null : i;
    const coverage=state.stage==='Coverage';
    const model=['model','modelCamera','hidden'].includes(state.study.mode);
    const modes=model?['model','modelCamera']:['painted','camera'];
    const study=coverage ? {...state.study,mode:modes[selCam==null?0:1]} : state.study;
    set({selCam,selCell:null,study},'select','view',...(coverage?['stage']:[]));
  }

  // picking: cameras first, then coverage cells
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
  let down = null;
  renderer.domElement.addEventListener('pointerdown', e => { down = [e.clientX, e.clientY]; });
  renderer.domElement.addEventListener('pointerup', e => {
    if (vh.handleClick(e)) return;
    if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4) return;
    const r = renderer.domElement.getBoundingClientRect();
    ndc.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ndc, cam);
    const cams = G.frusta.visible && ray.intersectObjects(G.frusta.children.filter(o => o.userData.cam != null))[0];
    const cell = G.coverage.children[0] && ray.intersectObject(G.coverage.children[0])[0];
    if (cams && (!cell || cams.distance < cell.distance)) selectCamera(cams.object.userData.cam);
    else if (cell) set({ selCell: G.coverage.children[0].userData.cells[cell.instanceId], selCam: null }, 'select', 'view');
    else if (state.layers.coverage && state.stage==='Coverage') selectCamera(null);
    else set({ selCam: null, selCell: null }, 'select', 'view');
  });

  // highlight the selected cell with a wire box
  const mark = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(1, 1, 1)), new THREE.LineBasicMaterial({ color: '#ffffff' }));
  mark.visible = false; scene.add(mark);
  // A Judge part's box (Score › worst parts, UX-016): world-frame bbox_m [[min], [max]], null clears.
  const part = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(1, 1, 1)), new THREE.LineBasicMaterial({ color: '#ff5a5a', depthTest: false }));
  part.visible = false; part.renderOrder = 10; scene.add(part);
  view.markPart = bbox => {
    part.visible = !!bbox;
    part.userData.case = state.caseName;
    if (bbox) {
      const [lo, hi] = bbox.map(v => new THREE.Vector3(...v));
      part.position.copy(lo.clone().add(hi).multiplyScalar(0.5));
      part.scale.copy(hi.clone().sub(lo).max(new THREE.Vector3(0.05, 0.05, 0.05)));
      view.focus(part.position.toArray(), lo.distanceTo(hi));
    }
    requestRender();
  };
  on('scan', () => { if (part.visible) view.markPart(null); });
  // A new object: drop the old part's box and framing, frame the new object (UX-035).
  on('data', () => { if (part.visible && part.userData.case !== state.caseName) { view.markPart(null); view.fitObject(); } });
  on('stage', () => { if (part.visible && state.stage !== 'Score') view.markPart(null); });
  const paintSel = () => {
    const g = D.layout?.cov?.grid;
    mark.visible = state.selCell != null && !!g;
    if (mark.visible) { mark.position.set(...cellCentre(g, state.selCell)); mark.scale.setScalar(g.pitch_m * 1.15); }
    requestRender();
  };

  const ro = new ResizeObserver(() => {
    const w = host.clientWidth, h = host.clientHeight; if (!w || !h) return;
    renderer.setSize(w, h); cam.aspect = w / h; cam.updateProjectionMatrix(); requestRender();
  });
  ro.observe(host);
  const clock = new THREE.Clock();
  renderer.setAnimationLoop(() => {
    const d = clock.getDelta();
    if (ctl.autoRotate) ctl.update(Math.min(d, .05));
    if (vh.animating) {
      vh.update(d);
      if (!vh.animating) view.snap();
      dirty = true;
    }
    if (!dirty) return;
    dirty = false;
    renderer.clear(); renderer.render(scene, cam); vh.render(renderer);
  });

  window.addEventListener('themechange',()=>{ G.motion.userData.m = null; refresh(); });
  // Playback: repose the models each clock tick; a new run (or none) rebuilds the layer.
  // Follow camera (Scan › Motion): keep the chosen vehicle at the orbit target as it moves.
  let followed = null;
  // Scan with no vehicle followed: keep the whole fleet and the object in frame.
  const fleet = () => {
    if (state.follow || !G.motion.visible || state.stage !== 'Acquire' || !motionState.data) return;
    // Robots parked at home (docked or swapping batteries) don't pull the camera back (project lead 14:51 PT).
    const away = motionState.data.vehicles.filter(v => !['dock', 'swap'].includes(motionAt(v, motionState.t).phase));
    view.keepInFrame(away.map(v => motionLayer.rigAt(G.motion, v.id)).filter(Boolean));
  };
  const follow = () => {
    const p = state.follow && G.motion.visible ? motionLayer.rigAt(G.motion, state.follow) : null;
    if (state.follow !== followed) { followed = state.follow; if (p) return view.focus(p.toArray(), 6); } // fly in close once
    if (!p) return fleet();
    const d = p.clone().sub(ctl.target);
    ctl.target.add(d); cam.position.add(d); ctl.update();
  };
  onMotion(() => { const fresh = G.motion.userData.m !== motionState.data; motionLayer.update(G.motion, state, D); follow(); if (fresh) paintLabels(); requestRender(); });
  on('view', () => { motionLayer.update(G.motion, state, D); follow(); requestRender(); });
  on('stage', () => { updateMask(); motionLayer.update(G.motion, state, D); envelope.update(G.envelope, state, D); paintLabels(); requestRender(); });
  on('scan', () => { envelope.update(G.envelope, state, D); paintLabels(); requestRender(); });
  on('data', () => refresh());
  on('live', () => { liveLayer.update(G.live); const f = liveLayer.frame(G.live); if (f) view.focus(...f); requestRender(); });
  // A new coverage map: draw it and frame it (Score opens on the object, not the whole hangar).
  on('cmap', () => { heatmap.update(G.heatmap, state); const b = heatmap.sphere(G.heatmap); if (b && G.heatmap.visible) view.focus(b.center.toArray(), b.radius * 1.6); paintLabels(); requestRender(); });
  on('view', () => { refresh('frusta', 'volume', 'coverage', 'envelope', 'ghost', 'structure'); paintSel(); });
  on('select', () => { updateMask(); paintLabels(); frusta.update(G.frusta, state, D); paintSel(); requestRender(); });
  refresh();
  mountDepth(scene,view,requestRender,grid);
  window.__hsc = { cam, ctl, renderer, G, refresh };
  return { refresh };
}
