import { depth } from '../scan.js';

// Panels are discovered from their manifests: ui/src/panels/<stage>/<panel>/{panel.json,index.js}.
const manifests = import.meta.glob('./*/*/panel.json', { eager: true, import: 'default' });
const mods = import.meta.glob('./*/*/index.js', { eager: true });

export const panels = Object.entries(manifests)
  .map(([k, m]) => ({ ...m, key: k, impl: mods[k.replace('panel.json', 'index.js')]?.default }))
  .filter(p => p.impl)
  .sort((a, b) => (a.order ?? 0) - (b.order ?? 0));

// slot: controls (left), results (right), sim (dock). stage 'all' shows in every stage.
export const forStage = (stage, slot) =>
  panels.filter(p => visible(p) && p.slot === slot && (p.stage === stage || p.stage === 'all'));
export const forSlot = slot => panels.filter(p => p.slot === slot);

function visible(p) {
  if (p.id === 'shared.selection') return !depth();
  if (p.id === 'shared.scans') return depth();
  if (p.stage === 'Score') return (p.id === 'score.cloud') === depth();
  return true;
}
