// Record what the app reads from a lab server, for the read-only hosted build (src/static.js).
//   node scripts/snapshot.cjs --url http://127.0.0.1:8790/ --out ../runs/app/snap
// Opens each example with a saved replay, visits every stage and sub-stage, plays the run timeline
// and opens the BOM, report and Blueprint, saving every /api, /arch and README response it sees.
// Writes <out>/<sha1>.bin per response and <out>/index.json { "<path?query>": { f, h } }.
// /api/jobs is rewritten to say uploads are off, and keeps only finished scans.
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const { chromium } = require('playwright');

const arg = (k, d) => { const i = process.argv.indexOf(k); return i > 0 ? process.argv[i + 1] : d; };
const URL0 = arg('--url', 'http://127.0.0.1:8790/');
const OUT = path.resolve(arg('--out', path.join(__dirname, '../../runs/app/snap')));
const KEEP = ['content-type', 'x-dtype', 'x-shape'];
const lab = p => /^\/(api|arch)\/|README\.md$|^\/docs\/engineering\.md$/.test(p);

(async () => {
  fs.rmSync(OUT, { recursive: true, force: true });
  fs.mkdirSync(OUT, { recursive: true });
  const index = {};
  const browser = await chromium.launch({ executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE || undefined });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const pending = new Set();
  page.on('response', r => {
    const u = new URL(r.url());
    if (!lab(u.pathname) || r.request().method() !== 'GET' || r.status() !== 200) return;
    const key = u.pathname + u.search;
    if (index[key]) return;
    const job = r.body().then(body => {
      if (u.pathname === '/api/jobs') {
        const j = JSON.parse(body);
        body = Buffer.from(JSON.stringify({ enabled: false, jobs: (j.jobs || []).filter(x => x.state === 'done') }));
      }
      const f = crypto.createHash('sha1').update(key).digest('hex') + '.bin';
      fs.writeFileSync(path.join(OUT, f), body);
      const h = {}; for (const k of KEEP) { const v = r.headers()[k]; if (v) h[k === 'content-type' ? 'Content-Type' : k.replace(/^x-(\w)/, (_, c) => 'X-' + c.toUpperCase())] = v; }
      index[key] = { f, h };
    }).catch(() => {}).finally(() => pending.delete(job));
    pending.add(job);
  });
  const settle = async (ms = 1500) => { await page.waitForTimeout(ms); await Promise.all([...pending]); };
  await page.goto(URL0); await page.waitForFunction(() => window.__shell, null, { timeout: 60000 }); await settle(3000);
  const examples = await page.evaluate(async () => Object.keys(await (await fetch('/api/scans/playback')).json()));
  console.log('examples', examples);
  for (const ex of examples) {
    await page.evaluate(() => document.querySelector('#input-tab').click());
    await settle(800);
    await page.click(`[data-example="${ex}"]`);
    await settle(5000);
    const tabs = await page.evaluate(() => window.__shell.stages?.() ?? null);
    for (const [sup, subs] of Object.entries({ SCENE: [null], ENV: ['ENV.PLC', 'ENV.COV', 'ENV.RUN'], SCAN: ['SCAN.PLT', 'SCAN.MOT', 'SCAN.CLD'], SCORE: [null] })) {
      for (const sub of subs) { await page.evaluate(([a, b]) => window.__shell.go(a, b ?? undefined), [sup, sub]); await settle(2500); }
    }
    // Every camera mask, the timeline, then the modals.
    await page.evaluate(() => window.__shell.go('ENV', 'ENV.RUN'));
    await settle(1000);
    await page.click('#d-play').catch(() => {});
    await settle(12000);
    await page.click('#d-play').catch(() => {});
    void tabs;
    console.log(ex, Object.keys(index).length, 'responses');
  }
  for (const sel of ['#bom-tab, [data-bom], button:has-text("BOM")', 'button:has-text("Report")', 'button:has-text("Rules")', 'button:has-text("Compare")']) {
    await page.locator(sel).first().click().catch(() => {}); await settle(2500); await page.keyboard.press('Escape'); await settle(500);
  }
  await settle(2000);
  fs.writeFileSync(path.join(OUT, 'index.json'), JSON.stringify(index));
  const bytes = fs.readdirSync(OUT).reduce((n, f) => n + fs.statSync(path.join(OUT, f)).size, 0);
  console.log(`snapshot: ${Object.keys(index).length} responses, ${(bytes / 1e6).toFixed(1)} MB in ${OUT}`);
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
