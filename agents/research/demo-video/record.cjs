// Records the GMR-HSC demo video: the live UI plays one saved run through every stage, with
// on-screen captions and title cards injected at runtime (nothing in ui/ changes). Read-only: run
// the lab server with --no-jobs, so no scan starts. Output: JPEG frames, then encode.sh makes the MP4.
//
//   uv run --locked python -m hangar.lab.server --port 8770 --no-jobs   # needs the saved runs
//   KOKORO_DIR=... python agents/research/demo-video/tts.py runs/demo-video     # voice lines (optional)
//   node agents/research/demo-video/record.cjs [--url http://127.0.0.1:8770/] [--out runs/demo-video] [--voice runs/demo-video/voice]
//   sh agents/research/demo-video/encode.sh runs/demo-video                       # MP4, plus a voiced MP4 when voice/ exists
//
// Frames are stepped, not screen-recorded: a page clock replaces requestAnimationFrame and
// performance.now, and each video frame advances it by 1/FPS and takes one screenshot. Software
// WebGL in a cloud container renders a few frames a second, so a live capture stutters; stepping
// gives a smooth constant-rate video however slow the renderer is.
//
// Env: PLAYWRIGHT_CHROMIUM_EXECUTABLE (cloud: /opt/pw-browsers/chromium), DEMO_HOSTED, DEMO_REPO.
const path = require('path');
const fs = require('fs');
const { chromium } = require(path.join(__dirname, '../../../ui/node_modules/playwright'));

const arg = (k, d) => { const i = process.argv.indexOf(k); return i > 0 ? process.argv[i + 1] : d; };
const URL = arg('--url', 'http://127.0.0.1:8770/');
const OUT = path.resolve(arg('--out', 'runs/demo-video'));
const W = 1600, H = 900, FPS = Number(process.env.DEMO_FPS || 30);
const HOSTED = process.env.DEMO_HOSTED || 'hangar-scan.corey-doney.workers.dev';
const REPO = process.env.DEMO_REPO ?? 'github.com/PossibilitySpaceAgency/hangar-scan-challenge';
const HERO = process.env.DEMO_HERO || 'ABB IRB 6700 arm';
// Captions and voice lines (narration.json); hold times follow the generated voice when present.
const NARR = JSON.parse(fs.readFileSync(path.join(__dirname, 'narration.json'), 'utf8'));
const VOICE = arg('--voice', '');
const DUR = VOICE ? JSON.parse(fs.readFileSync(path.join(VOICE, 'durations.json'), 'utf8')) : {};
const hold = k => (DUR[k] ? DUR[k] * 1000 + 600 : 0);
const cues = [];

const CLOCK = `
(() => {
  let now = 0, id = 0; const cbs = new Map(); const d0 = Date.now();
  performance.now = () => now;
  Date.now = () => d0 + now;
  window.requestAnimationFrame = cb => { cbs.set(++id, cb); return id; };
  window.cancelAnimationFrame = k => cbs.delete(k);
  window.__fades = [];
  window.__step = ms => {
    now += ms;
    const run = [...cbs.values()]; cbs.clear();
    for (const cb of run) { try { cb(now); } catch (e) { console.error(e); } }
    for (const f of window.__fades) { const o = +f.el.style.opacity || 0; f.el.style.opacity = o + Math.sign(f.to - o) * Math.min(Math.abs(f.to - o), ms / f.ms); }
  };
})();`;

const OVERLAY = `
(() => {
  const css = document.createElement('style');
  css.textContent = \`
    #demo-cap { position: fixed; inset: auto; margin: 0; border: 0; overflow: visible; left: 50%; bottom: 104px; transform: translateX(-50%); z-index: 99999;
      max-width: 1040px; padding: 14px 26px; border-radius: 10px; pointer-events: none;
      background: rgba(12,13,16,.86); color: #f4f1ea; font: 500 22px/1.35 Inter, system-ui, sans-serif;
      text-align: center; box-shadow: 0 6px 24px rgba(0,0,0,.35); opacity: 0; }
    #demo-cap b { color: #e8b13a; font-weight: 600; }
    #demo-cap small { display: block; margin-top: 4px; font-size: 16px; color: #c9c4b8; font-weight: 400; }
    #demo-card { position: fixed; inset: 0; margin: 0; border: 0; padding: 0; width: 100vw; height: 100vh; max-width: none; max-height: none; z-index: 100000; display: flex; flex-direction: column;
      align-items: center; justify-content: center; gap: 18px; background: #14161a; color: #f4f1ea;
      font-family: Inter, system-ui, sans-serif; opacity: 0; pointer-events: none; }
    #demo-card h1 { font-size: 54px; font-weight: 650; margin: 0; letter-spacing: -.01em; }
    #demo-card h2 { font-size: 26px; font-weight: 400; margin: 0; color: #c9c4b8; max-width: 1100px; text-align: center; line-height: 1.4; }
    #demo-card .k { color: #e8b13a; }
    #demo-card ul { list-style: none; padding: 0; margin: 10px 0 0; font-size: 22px; color: #e6e1d6; text-align: center; line-height: 1.7; }
    #demo-card .bar { width: 120px; height: 4px; background: #e8b13a; border-radius: 2px; }
    #demo-card .foot { position: absolute; bottom: 40px; font-size: 16px; color: #8d887d; }
\`;
  document.head.appendChild(css);
  // Popovers sit in the top layer, so captions and cards also cover the app's modal dialogs
  // (the object chooser opens as one). Re-showing moves an element to the top of that layer.
  const cap = Object.assign(document.createElement('div'), { id: 'demo-cap', popover: 'manual' });
  const card = Object.assign(document.createElement('div'), { id: 'demo-card', popover: 'manual' });
  document.body.append(cap, card);
  const raise = el => { if (el.matches(':popover-open')) el.hidePopover(); el.showPopover(); };
  const fc = { el: cap, to: 0, ms: 300 }, fk = { el: card, to: 0, ms: 450 };
  window.__fades.push(fc, fk);
  window.__demo = {
    cap(html) { if (html) { cap.innerHTML = html; raise(cap); } fc.to = html ? 1 : 0; },
    card(html, instant) { if (html) { card.innerHTML = html; raise(card); } fk.to = html ? 1 : 0; if (instant) card.style.opacity = fk.to; },
  };
})();`;

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch({
    executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE || undefined,
    args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--hide-scrollbars'],
  });
  const ctx = await browser.newContext({
    viewport: { width: W, height: H }, colorScheme: 'dark',
  });
  const page = await ctx.newPage();
  await page.addInitScript(CLOCK);
  const FR = path.join(OUT, 'frames');
  fs.rmSync(FR, { recursive: true, force: true }); fs.mkdirSync(FR);
  const cdp = await ctx.newCDPSession(page);
  let frames = 0;
  // One video frame: advance the page clock, let the app draw, capture.
  const frame = async () => {
    await page.evaluate(ms => window.__step(ms), 1000 / FPS);
    const { data } = await cdp.send('Page.captureScreenshot', { format: 'jpeg', quality: 90 });
    fs.writeFileSync(path.join(FR, `f${String(frames++).padStart(6, '0')}.jpg`), Buffer.from(data, 'base64'));
  };
  const errors = [];
  page.on('pageerror', e => errors.push(String(e)));
  page.on('console', m => m.type() === 'error' && errors.push(m.text()));
  const vt = () => frames / FPS;
    // wait(ms) is video time: it records ms worth of frames.
  const wait = async ms => { for (let n = Math.round(ms * FPS / 1000); n > 0; n--) await frame(); };
  const cap = async html => { await page.evaluate(h => window.__demo.cap(h), html ?? null); };
  const card = (html, instant) => page.evaluate(([h, i]) => window.__demo.card(h, i), [html ?? null, !!instant]);
  const shot = name => page.screenshot({ path: path.join(OUT, `${name}.png`) });
  // Click, then park the pointer on empty canvas so no hover card stays up, and drop focus so
  // keyboard shortcuts reach the app rather than the clicked button.
  const click = async loc => {
    await loc.scrollIntoViewIfNeeded().catch(() => {}); await loc.click();
    await page.mouse.move(W * 0.55, 22);
    await page.evaluate(() => document.activeElement?.blur?.());
  };
  const next = () => click(page.locator('#d-next'));
  const stage = name => page.locator('button.cv', { hasText: name }).first();
  const key = k => page.keyboard.press(k);
  // Hold until the mission clock reads its end (or a ceiling passes).
  // Play the mission to its end: the next-view button stops at All home (and possibly earlier
  // breakpoints), so press it again whenever playback pauses before the clock reaches the end.
  const clockEnd = () => page.evaluate(() => { const t = document.querySelector('#dock .time, .time'); const [a, b] = (t?.innerText || '').split('/').map(x => x.trim()); return !!a && a === b; });
  const playing = () => page.evaluate(() => document.getElementById('d-next')?.getAttribute('aria-label') === 'Pause');
  const untilHome = async (ceil, during) => {
    const end = vt() + ceil / 1000;
    while (vt() < end && !(await clockEnd())) {
      if (!(await playing())) await next();
      await during?.(vt());
      await wait(100);
    }
  };

  await page.goto(URL, { waitUntil: 'networkidle' });
  await page.evaluate(OVERLAY);
  // Let data and meshes load in real time behind the title card before the clock starts.
  // Beats: a caption with its voice line. A beat holds at least ms, and at least as long as its
  // voice line plus a breath, so the narration never runs over the next action.
  const beat = async (k, ms = 0) => {
    const n = NARR[k]; cues.push([k, +vt().toFixed(2)]);
    if (n.cap) await cap(n.cap);
    await wait(Math.max(ms, hold(k)));
  };

  // 1. Title card over the app while it loads.
  await card(`<div class="bar"></div><h1>Hangar Scan Challenge</h1>
    <h2>Robots scan an unknown object parked in a hangar into one survey-grade point cloud.<br>
    <span class="k">One Boston Dynamics Spot</span> with a RIEGL VZ-600i and <span class="k">Ascent Spirit drones</span> with a Photoneo MotionCam-3D L.</h2>
    <div class="foot">Simulated run, recorded from the GMR-HSC app</div>`, true);
  for (let i = 0; i < 20; i++) { await page.evaluate(() => window.__step(16)); await page.waitForTimeout(200); }
  await beat('title', 6500);
  await card(null);
  await wait(600);

  // 2. Object.
  cues.push(['pick', +vt().toFixed(2)]);
  await cap(NARR.pick.cap);
  await wait(Math.max(3500, hold('pick') - 2500));
  await click(page.locator('button, [role=button], .card, li, div', { hasText: HERO }).filter({ hasText: '3 mm' }).last());
  await wait(2500);

  // 3. Setup: the deployment playbook.
  await click(stage('Setup'));
  await beat('setup', 3000);
  const steps = page.locator('button.step');
  for (const [i, k] of ['s1', 's2', 's3', 's4', 's5'].entries()) {
    await click(steps.nth(i));
    await beat(k, 2800);
  }
  await shot('01-setup');

  // 4. Envelope: silhouettes flash, then the envelope.
  await click(stage('Envelope'));
  await wait(300);
  await next();
  // The 8 silhouettes flash for about 5.6 s, then the envelope holds for 2.5 s before the playhead
  // reaches Fleet. Pause on the envelope so the next beats can take their time.
  await beat('env1', 6400);
  if (await playing()) await next();
  await click(page.locator('[data-fit="object"]'));
  await beat('env2', 5000);
  await shot('02-envelope');
  await beat('env3', 4000);

  // 5. Scan: fleet at home, then the mission at 50x.
  await click(stage('Scan'));
  await wait(400);
  await beat('fleet', 4500);
  await shot('03-fleet');
  await click(page.locator('#d-speed')); await click(page.locator('#d-speed'));
  await click(page.locator('button.cv', { hasText: /^Mission$/ }).first());
  // Mission lines are spoken back to back while the mission plays; it ends when all are home.
  const t1 = vt(), queue = ['m1', 'm2'];
  let due = t1, shotMission = false;
  await untilHome(90000, async t => {
    if (queue.length && t >= due) { const k = queue.shift(); cues.push([k, +t.toFixed(2)]); await cap(NARR[k].cap); due = t + hold(k) / 1000; }
    if (!shotMission && t - t1 >= 8) { shotMission = true; await shot('04-mission'); }
  });
  while (queue.length || vt() < due) {   // a short mission still lets every line finish
    if (queue.length && vt() >= due) { const k = queue.shift(); cues.push([k, +vt().toFixed(2)]); await cap(NARR[k].cap); due = vt() + hold(k) / 1000; }
    await wait(100);
  }
  await beat('home', 3500);
  await shot('05-home');

  // 6. Cloud.
  await click(page.locator('button', { hasText: /^Cloud$/ }).first()).catch(() => {});
  await beat('cloud', 5000);
  await shot('06-cloud');

  // 7. Score: the heatmap orbits while the numbers are read.
  await click(stage('Score'));
  await wait(300);
  await click(page.locator('[data-orbit]'));
  await beat('score', 9000);
  await shot('07-score');

  // 8. BOM and report.
  await click(page.locator('[data-orbit]'));
  await click(page.locator('#bom-tab'));
  await beat('bom', 6500);
  await shot('08-bom');
  await key('Escape');
  await wait(800);
  await click(page.locator('#report-btn'));
  cues.push(['report', +vt().toFixed(2)]);
  await cap(NARR.report.cap);
  await wait(Math.max(5000, hold('report')));
  await shot('09-report');
  await key('Escape');
  await cap(null);
  await wait(600);

  // 9. End card. DEMO_REPO fills the repository line when the public repo exists.
  await card(`<div class="bar"></div><h1>Try it</h1>
    <ul><li>Upload an STL, watch the 3D replay, download the PLY:</li>
    <li class="k">${HOSTED}</li>
    ${REPO ? `<li>Code, BOM and sensor config: <span class="k">${REPO}</span></li>` : ''}</ul>
    <div class="foot">All results are simulated. One Spot + Ascent Spirit drones · 8 fixed cameras</div>`);
  await beat('end', 6000);
  await wait(1500);   // tail so the last voice line is not cut

  fs.writeFileSync(path.join(OUT, 'cues.json'), JSON.stringify(cues));
  if (errors.length) fs.writeFileSync(path.join(OUT, 'errors.txt'), errors.join('\n'));
  await ctx.close();
  console.log('wrote', frames, 'frames,', vt().toFixed(1), 's of video, to', OUT + ';', errors.length, 'page errors');
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
