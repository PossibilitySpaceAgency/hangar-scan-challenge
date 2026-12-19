// One-command visual check of the fresh shell: serve the built UI, visit every superstage and
// sub-stage from the plan rows, screenshot it in light and dark, fail on problems.
//   npm run check --prefix ui                 build, start a --demo server, check, stop it
//   npm run check --prefix ui -- --real       same against real runs/ data (jobs off)
//   npm run check --prefix ui -- --url http://localhost:5173/   check a server you already run
// Fails (exit 1) on: console errors or warnings, page errors, 5xx /api responses, a sheet row
// placed in the topbar, left tabs, left sections, right panel or dock that has no data-plan-id
// element on its stage, panels off their anchors, a fold that doesn't collapse, a broken theme selector.
// Screenshots: runs/ui-shots/<stage>-<theme>.png. Python: $HSC_PY (default "uv run --locked python").
const { spawn, execSync } = require('child_process');
const path = require('path');
const fs = require('fs');
require('./design.cjs').checkStyles();

const ROOT = path.resolve(__dirname, '../..');
const args = process.argv.slice(2);
const opt = k => { const i = args.indexOf(k); return i < 0 ? null : args[i + 1] ?? true; };
const NOISE = [/GL Driver Message/, /GPU stall due to ReadPixels/, /Automatic fallback to software WebGL/];

function playwright() {
  try { return require('playwright'); } catch { /* fall through */ }
  try { return require(path.join(execSync('npm root -g').toString().trim(), 'playwright')); } catch { /* fall through */ }
  console.error('Playwright not found. Install it once: npm i -g playwright && npx playwright install chromium');
  process.exit(2);
}

function startServer() {
  const py = (process.env.HSC_PY || 'uv run --locked python').split(' ');
  const extra = opt('--real') ? ['--no-jobs'] : ['--demo'];
  const p = spawn(py[0], [...py.slice(1), '-m', 'hangar.lab.server', '--port', '0', ...extra], { cwd: ROOT, stdio: ['ignore', 'pipe', 'pipe'] });
  return new Promise((ok, bad) => {
    let out = '';
    const t = setTimeout(() => bad(new Error('server did not start in 60 s:\n' + out)), 60000);
    const read = d => { out += d; const m = out.match(/on (http:\/\/127\.0\.0\.1:\d+)/); if (m) { clearTimeout(t); ok({ url: m[1] + '/', proc: p }); } };
    p.stdout.on('data', read); p.stderr.on('data', read);
    p.on('exit', c => { clearTimeout(t); bad(new Error(`server exited ${c}:\n${out}`)); });
  });
}

// Assert the user workflow independently of backlog and design-study rows.
function missingRows() {
  const { sup, sub } = window.__shell.active();
  const tabs = { ENV: ['ENV.PLC','ENV.COV','ENV.RUN'], SCAN: ['SCAN.PLT','SCAN.MOT','SCAN.CLD'] };
  const primary = { SCENE: 'SCENE.out', 'ENV.PLC': 'ENV.PLC.mount', 'ENV.COV': 'ENV.COV.paint',
    'ENV.RUN': 'ENV.RUN.sum', 'SCAN.PLT': 'SCAN.PLT.fleet', 'SCAN.MOT': 'SCAN.MOT.sum',
    'SCAN.CLD': 'SCAN.CLD.sum', SCORE: 'SCORE.cov', SUBMIT: 'SUBMIT.bom' };
  const want = window.__shell.rows().filter(r => r.ui === 'topbar' || (r.parent === 'SHELL' && r.ui === 'bottom-dock')).map(r => r.id);
  want.push(...(tabs[sup.id] ?? []), primary[sub.id]);
  const errors = want.filter(id => !document.querySelector(`[data-plan-id="${CSS.escape(id)}"]`));
  if (document.querySelector('[data-sub="ENV.SEN"],[data-sub="SCAN.SEN"],.planned-foot,[data-mount="SCAN.PLT.arch"],[data-mount="SCAN.SEN.short"]')) errors.push('retired controls present');
  if (document.querySelector('#left .fail, #right .fail')) errors.push('panel rendering failed');
  return errors;
}
function anchors() {
  const r = s => document.querySelector(s).getBoundingClientRect(), near = (a, b) => Math.abs(a - b) <= 1;
  const top = r('.topbar'), dock = r('.dock'), vp = r('.vp'), L = r('#left'), R = r('#right');
  const errs = [];
  const bar = r('#tools');
  if (!near(bar.left + bar.width / 2, vp.left + vp.width / 2)) errs.push('viewbar off canvas center');
  if (!near(top.top, 0) || !near(top.width, innerWidth)) errs.push('topbar not full width at the top');
  if (!near(dock.bottom, innerHeight) || !near(dock.width, innerWidth)) errs.push('bottom bar not full width at the bottom');
  if (!near(vp.top, top.bottom) || !near(vp.bottom, dock.top)) errs.push('canvas not between the bars');
  // A stage with no controls hides the left panel (Corey 12/18); then only the right anchor counts.
  const lh = document.getElementById('left').hidden;
  const rh = document.getElementById('right').hidden;
  const misplaced = () => (!lh && L.left - vp.left > 13) || (!rh && vp.right - R.right > 13) || (!lh && !rh && !near(L.top, R.top));
  if (misplaced()) errs.push('sidebars off their top-corner anchors');
  return errs;
}

async function visit(pg, problems, outDir) {
  const stages = await pg.evaluate(() => window.__shell.stages());
  const shots = [];
  for (const theme of ['dark', 'light']) {
    await pg.locator('#theme select').selectOption(theme);
    for (const [sup, sub] of stages) {
      await pg.evaluate(([a, c]) => window.__shell.go(a, c), [sup, sub]); await pg.waitForTimeout(900);
      const name = (sub ?? sup).toLowerCase().replace(/\./g, '-');
      if (theme === 'dark') {
        for (const id of await pg.evaluate(missingRows)) problems.push(`${name}: no element for sheet row ${id}`);
        for (const e of await pg.evaluate(anchors)) problems.push(`${name}: ${e}`);
      }
      if (sub === 'SCAN.MOT' || sub === 'ENV.RUN') {
        const size = pg.viewportSize();
        for (const width of [1024, 1152, 1153, 1201, 1251, 1280, 1366, 1440]) {
          await pg.setViewportSize({ ...size, width });
          const oneRow = await pg.evaluate(() => {
            const stage = document.querySelector('#stages').getBoundingClientRect();
            return [...document.querySelectorAll('.topbar .utility,#bom-tab,.stage-cell,.substeps .sub')].every(el => {
              const rect = el.getBoundingClientRect();
              return rect.top >= stage.top && rect.bottom <= stage.bottom;
            });
          });
          if (!oneRow) problems.push(`${name} ${theme} at ${width}px: toolbar wrapped`);
          const clipped = await pg.evaluate(() => Array.from(document.querySelectorAll('.topbar,#stages,.dock,.veh'))
            .filter(e => e.scrollWidth > e.clientWidth + 1).map(e => e.id || e.className));
          if (clipped.length) problems.push(`${name} ${theme} at ${width}px overflow: ${clipped.join(', ')}`);
        }
        await pg.setViewportSize(size);
      }
      const f = path.join(outDir, `${name}-${theme}.png`);
      await pg.screenshot({ path: f }); shots.push(path.relative(ROOT, f));
    }
  }
  return shots;
}

async function checkControls(pg, problems) {
  // Folds collapse to the head row and come back.
  await pg.keyboard.press('['); await pg.waitForTimeout(200);
  const folded = await pg.evaluate(() => document.getElementById('left').getBoundingClientRect().height);
  await pg.keyboard.press('['); await pg.waitForTimeout(200);
  if (folded > 60) problems.push(`left panel did not collapse (${Math.round(folded)} px)`);
  for (const mode of ['light', 'dark', 'auto']) {
    await pg.locator('#theme select').selectOption(mode);
    const ok = await pg.evaluate(m => {
      const system = matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark';
      return localStorage.getItem('hsc-theme') === m && document.documentElement.dataset.theme === (m === 'auto' ? system : m);
    }, mode);
    if (!ok) problems.push('theme selection failed for ' + mode);
  }

}

// Exercise actual local data when present. Demo runs deliberately have no private STL.
async function checkBlueprint(pg, problems) {
  if (await pg.locator('#run').count()) problems.push('Standalone Run returned');
  if (await pg.locator('#jobs-tab').count()) problems.push('Jobs button returned (Corey 12/18: removed)');
  await pg.click('.topbar a.brand#blueprint');
  const frame = pg.frameLocator('#blueprint-window iframe');
  await frame.locator('[data-tab=story]').click();
  await frame.locator('.res').waitFor();
  await frame.locator('[data-tab=planning]').click();
  await frame.locator('[data-evidence]').first().click();
  await frame.locator('#evidence article p').first().waitFor({ timeout: 5000 });
  if (await frame.locator('#evidence-title').textContent() === 'Engineering evidence') problems.push('Evidence section unavailable');
  await pg.keyboard.press('Escape');
  await frame.locator('#evidence').waitFor({ state: 'hidden', timeout: 3000 });
  if (!await pg.locator('#blueprint-window[open]').count()) problems.push('Closing evidence closed Blueprint');
  await pg.keyboard.press('Escape');
  await pg.locator('#blueprint-window').waitFor({ state: 'hidden', timeout: 3000 });
  if (!await pg.locator('#blueprint:focus').count()) problems.push('Blueprint lost focus on close');
}

async function checkViewport(pg, problems) {
  await pg.evaluate(() => window.__shell.go('SCENE'));
  // Exercise the Activity layout without launching a scan.
  const shift = await pg.evaluate(async () => {
    const workspace = document.querySelector('#workspace');
    const center = () => {
      const bar = document.querySelector('#tools').getBoundingClientRect();
      return bar.left + bar.width / 2;
    };
    const before = center();
    workspace.classList.add('runlog');
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    const delta = center() - before;
    workspace.classList.remove('runlog');
    return delta;
  });
  if (Math.abs(shift) > 1) problems.push('Activity moved viewbar by ' + shift + 'px');
  const fit = pg.locator('[data-fit="object"]');
  if (await fit.isDisabled()) {
    const index = await (await pg.request.get(new URL('/api/index', pg.url()).href)).json();
    const name = await pg.evaluate(() => JSON.parse(localStorage.getItem('hsc-ui-state-v1') || '{}').caseName);
    if (index.objects.includes(name)) problems.push('Fit object disabled for available mesh ' + name);
    return;
  }
  await fit.click();
  await pg.waitForFunction(() => window.__hsc.G.ghost.visible);
  const target = await pg.evaluate(() => window.__hsc.ctl.target.toArray());
  await pg.selectOption('#angle', 'top');
  await pg.waitForFunction(() => window.__hsc.ctl.getPolarAngle() < .01);
  await pg.click('[data-orbit]');
  await pg.waitForFunction(() => window.__hsc.ctl.autoRotate);
  await pg.click('[data-orbit]');
  if (await pg.evaluate(() => window.__hsc.ctl.autoRotate)) problems.push('Orbit did not stop');
  await fit.click();
  await pg.click('#tools [popovertarget]');
  const layout = await pg.evaluate(() => {
    const menu = document.querySelector('#view-layers');
    const bar = document.querySelector('#tools');
    return menu.scrollWidth <= menu.clientWidth && bar.offsetHeight === document.querySelector('#right .phead').offsetHeight;
  });
  if (!layout) problems.push('Layer menu overflow or view toolbar height mismatch');
  const toggle = key => pg.locator('[data-layer="' + key + '"]').click();
  await toggle('ghost');
  if (await pg.evaluate(() => window.__hsc.G.ghost.visible)) problems.push('Object failed to hide');
  await toggle('ghost');
  await pg.waitForFunction(() => window.__hsc.G.ghost.visible);
  if (await pg.locator('[data-layer="candidate"]').isEnabled()) {
    for (const key of ['candidate', 'unresolved', 'ruled_out']) {
      await toggle(key);
      const ok = await pg.evaluate(key => {
        const { ghost, envelope } = window.__hsc.G;
        return ghost.visible && envelope.visible && envelope.getObjectByName(key)?.visible;
      }, key);
      if (!ok) problems.push('Independent object and ' + key + ' overlay failed');
    }
  }
  await pg.click('#tools [popovertarget]');
  await pg.evaluate(() => window.__shell.go('ENV', 'ENV.RUN'));
  // Each stage opens on its directed shot (shell/direction.js): the Envelope hides the object and
  // pulls back to the whole hangar so every camera's silhouette is in view.
  const directed = await pg.waitForFunction(t => {
    const { G, ctl } = window.__hsc;
    return !G.ghost.visible && ctl.target.toArray().some((x, i) => Math.abs(x - t[i]) > 1e-3);
  }, target, { timeout: 4000 }).then(() => true, () => false);
  if (!directed) problems.push('Stage change did not apply its directed shot');
  await pg.locator('[data-fit="hangar"]').click();
  if (await pg.evaluate(() => window.__hsc.ctl.target.z !== 8)) problems.push('Hangar view failed to reset');
}

(async () => {
  const { chromium } = playwright();
  const srv = opt('--url') ? { url: opt('--url'), proc: null } : await startServer();
  const outDir = path.join(ROOT, 'runs/ui-shots'); fs.mkdirSync(outDir, { recursive: true });
  const b = await chromium.launch({ executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE, args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const pg = await b.newPage({ viewport: { width: 1600, height: 900 }, deviceScaleFactor: 1 });
  const problems = [];
  pg.on('console', m => { if (['error', 'warning'].includes(m.type()) && !NOISE.some(r => r.test(m.text()))) problems.push(`console ${m.type()}: ${m.text()}`); });
  pg.on('pageerror', e => problems.push('pageerror: ' + e.message));
  pg.on('response', r => { if (r.url().includes('/api/') && r.status() >= 500) problems.push(`HTTP ${r.status()} ${r.url()}`); });
  await pg.goto(srv.url); await pg.evaluate(() => localStorage.clear()); await pg.reload();
  await pg.waitForFunction(() => !!window.__shell, null, { timeout: 30000 });
  await pg.waitForTimeout(1500);
  await pg.locator('#input[open]').waitFor();
  if (await pg.locator('[data-run-stage],.stage-action').count()) problems.push('stage execution remains');
  await pg.locator('#input form button').click();
  await checkBlueprint(pg, problems);
  const shots = await visit(pg, problems, outDir);
  await checkControls(pg, problems);
  await checkViewport(pg, problems);
  await b.close(); srv.proc?.kill();
  console.log('screenshots:', shots.length, 'in runs/ui-shots/');
  console.log(problems.length ? `FAIL ${problems.length} problem(s)` : 'PASS: workflow panels present, anchors hold, folds and theme work, no console issues');
  problems.slice(0, 40).forEach(p => console.log('  ' + p));
  process.exit(problems.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
