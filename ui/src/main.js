// GMR-HSC-UI entry: the fresh shell (agents/research/ui-fresh/) around the three.js viewport.
// The tree comes from the workflow sheet; sections with a working panel module render it (shell/legacy.js).
import './static.js'; // first: in the hosted read-only build it answers lab requests from a snapshot
import '@fontsource/inter/latin-400.css';
import '@fontsource/inter/latin-500.css';
import '@fontsource/inter/latin-600.css';
import '@fontsource/source-serif-4/latin-400.css';
import './style.css';
import './shell/shell.css';
import './shell/secondary.css';
import { loadSuite, firstRunnable } from './panels/sim/suite.js';
import * as data from './data.js';
import { D } from './data.js';
import { mountRules } from './chrome/rules.js';
import { mountBom } from './chrome/bom/index.js';
import { initCoverageMap } from './coverageMap.js';
import { createViewport } from './viewport/scene.js';
import { loadPlan } from './shell/plan.js';
import { go, active, workflowTabs } from './shell/nav.js';
import { ROWS, superstages } from './shell/plan.js';
import { mountHints } from './shell/hint.js';
import { mountTheme } from './shell/theme.js';
import { mountInput } from './shell/input.js';
import { mountTopbar } from './shell/topbar.js';
import { mountSides } from './shell/sides.js';
import { mountDock } from './shell/dock.js';
import { stageButton } from './shell/stages.js';
import { mountShowcase } from './shell/showcase/index.js';
import { mountTrade } from './shell/trade/index.js';
import { mountReport } from './shell/report/index.js';
import { mountHovercards } from './shell/hovercard.js';
import { mountToolbar } from './shell/toolbar.js';
import { mountStudies } from './studies.js';
import { loadTargets } from './shell/sec/run.js';
import { loadJudge } from './shell/sec/score.js';
import { initScans, scan } from './scan.js';
import { initMotion } from './motion.js';
import { getJSON } from './api.js';
import { on, emit, state } from './state.js';

// Scan targets of the selected case (envelope → scan planning). Reload when the case changes.
function mountTargets() {
  let key = null;
  const load = async () => {
    const k = [state.caseName, state.placement, D.runVersion].join('/');
    if (k === key) return;
    key = k; await loadTargets(); emit('data');
  };
  on('data', load); load();
}

async function boot() {
  mountHints();
  mountShowcase();
  mountTrade();
  mountReport();
  mountHovercards();
  mountTheme(document.getElementById('theme'));
  mountRules();
  const [planned] = await Promise.all([loadPlan(), loadSuite()]);
  await data.init(firstRunnable);
  if (!planned || D.error) {
    document.getElementById('left').innerHTML = `<div class="pbody"><p class="note fail">${D.error ?? 'Plan rows missing: run python tools/system_map.py'}</p></div>`;
    return;
  }
  mountBom();
  createViewport(document.querySelector('.vp'));
  mountStudies();
  mountTargets();
  let judged = null;
  on('scan', () => { if (scan.id !== judged) { judged = scan.id; loadJudge().then(() => emit('scan')); } });
  await initScans();
  initMotion();
  initCoverageMap();
  getJSON('/api/jobs').then(j => { D.jobs = j; emit('data'); });
  mountTopbar();
  mountSides();
  mountToolbar(document.getElementById('tools'));
  mountDock();
  go();
  mountInput();
  // Test hooks (scripts/check.cjs): plan rows, where we are, every stage to visit.
  window.__shell = { go, active, selected: () => ({ scan: scan.id, camera: D.pose?.run_id, cameras: D.layout?.inst?.cameras }), rows: () => ROWS, stageButton,
    stages: () => superstages().flatMap(s => { const t = workflowTabs(s.id); return t.length ? t.map(x => [s.id, x.id]) : [[s.id, null]]; }) };
}
boot();
