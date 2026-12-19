import { depth } from '../scan.js';
import { state, set, on } from '../state.js';
import { view, PRESETS } from '../viewport/scene.js';
import { dropdown } from './menu.js';
import { tip } from './tip.js';

const LAYERS = {
  structure: ['Structure', 'The hangar map: walls, roof, decks, crane. Display only; hiding it changes no observation or output (S3).'],
  volume: ['Search volume', 'Outline of the search-volume grid.'],
  fov: ['Camera FOVs', 'Camera frusta from installation intrinsics and pose. Click a camera for its long frustum.'],
  coverage: ['Coverage cells', 'Raycast coverage of the empty search volume, from Placement.'],
  envelope: ['Envelope cells', 'Candidate, unresolved and ruled-out cells from the last run.'],
  ghost: ['Ghost object', 'The Sim object, drawn faintly and labelled. Offline truth in Score only.'],
};

export function mountToolbar(el) {
  const v = dropdown('View', 'Camera presets for the 3D view. The gizmo at the bottom right also snaps to axes.');
  const PTIP = { iso: 'Oblique view from the south-east corner.', top: 'Plan view, looking down +Z.', front: 'Elevation from the south (−Y), looking north.', side: 'Elevation from the east (+X), looking west.' };
  Object.keys(PRESETS).forEach(k => { const b = document.createElement('button'); b.textContent = k; b.onclick = () => { view.setPreset(k); v.close(); }; tip(b, PTIP[k] ?? `Camera preset ${k}.`, 'right'); v.menu.append(b); });
  const l = dropdown('Layers', 'Which layers the viewport draws. Stage changes set sensible defaults; toggles here override them.');
  let experimental;
  const drawLayers = () => {
    l.menu.innerHTML = '';
    for (const [k, [name, t]] of Object.entries(LAYERS)) {
      if (depth() && k !== 'structure') continue;
      if (k === 'ghost' && state.stage !== 'Score') continue;
      const b = document.createElement('button'); b.textContent = name; b.className = state.layers[k] ? 'on' : '';
      b.onclick = e => { e.stopPropagation(); set({ layers: { ...state.layers, [k]: !state.layers[k] } }, 'view'); };
      tip(b, t, 'right'); l.menu.append(b);
    }
    if (experimental) l.menu.append(experimental);
  };
  drawLayers(); on('view', drawLayers);
  const x = document.createElement('button'); x.className = 'vb flat' + (state.exp ? ' on' : ''); x.textContent = 'Exp';
  tip(x, 'Show experimental controls. They are marked (exp) and may be unwired.', 'bottom');
  x.onclick = () => { x.classList.toggle('on'); set({ exp: !state.exp }, 'stage'); };
  experimental=x; l.menu.append(x);
  el.append(v.mb,l.mb);
}
