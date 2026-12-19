// Replayable user session for UX testing: run a JSON list of steps in Chromium, screenshot,
// and record console errors, page errors and failed /api calls.
//   node ui/scripts/ux-drive.cjs STEPS.json --out DIR [--url http://localhost:5174/] [--theme dark] [--headed]
// STEPS.json is an array; each step is one object with one action key:
//   {"go": "/"}                       open a path under --url
//   {"click": "text=Envelope"}        Playwright selector (text=, css, role=...); add "nth": 1 if needed
//   {"hover": "[data-plan-id=ENV]"}   hover (tooltips)
//   {"fill": "input#q", "value": "x"} type into a field
//   {"press": "Escape"}               keyboard
//   {"wait": 800}                     milliseconds
//   {"waitFor": "css", "timeout": 15000}
//   {"shot": "envelope-open"}         writes DIR/<n>-envelope-open.png (viewport only; "full": true for page)
//   {"text": "css", "as": "topbar"}   records innerText (first 2000 chars) in log.json
//   {"note": "what a user would expect here"}   free text carried into log.json
// Writes DIR/log.json: steps with ok/error and timing, console errors and warnings, page errors,
// /api responses >= 400. Exit 1 if any step failed, so a finding's steps file doubles as a repro.
const fs = require('fs');
const path = require('path');

const args = process.argv.slice(2);
const opt = (k, d) => { const i = args.indexOf(k); return i < 0 ? d : args[i + 1] ?? true; };
const stepsFile = args.find(a => a.endsWith('.json'));
if (!stepsFile) { console.error('usage: ux-drive.cjs STEPS.json --out DIR [--url URL]'); process.exit(2); }
const base = opt('--url', 'http://localhost:5174/');
const out = opt('--out', path.join('runs/ux/drive', path.basename(stepsFile, '.json')));
const NOISE = [/GL Driver Message/, /GPU stall due to ReadPixels/, /Automatic fallback to software WebGL/];

const ACTIONS = {
  // 'load', not 'networkidle': the live Vite server keeps a socket open, so the network never idles.
  go: async (page, s) => { await page.goto(new URL(s.go, base).href, { waitUntil: 'load', timeout: 60000 }); await page.waitForTimeout(1500); },
  click: (page, s, loc) => loc(s.click).click({ timeout: s.timeout || 8000 }),
  hover: (page, s, loc) => loc(s.hover).hover({ timeout: s.timeout || 8000 }),
  fill: (page, s, loc) => loc(s.fill).fill(String(s.value ?? ''), { timeout: s.timeout || 8000 }),
  press: (page, s) => page.keyboard.press(s.press),
  wait: (page, s) => page.waitForTimeout(s.wait),
  waitFor: (page, s) => page.waitForSelector(s.waitFor, { timeout: s.timeout || 15000 }),
  shot: async (page, s, loc, log, n) => {
    const file = path.join(out, `${String(n).padStart(2, '0')}-${s.shot}.png`);
    await page.screenshot({ path: file, fullPage: !!s.full });
    log.shots.push(file);
  },
  text: async (page, s, loc, log) => { log.texts[s.as || s.text] = (await loc(s.text).innerText({ timeout: 8000 })).slice(0, 2000); },
  note: () => null,
};

function act(page, s, log, n) {
  const loc = sel => (s.nth != null ? page.locator(sel).nth(s.nth) : page.locator(sel).first());
  const key = Object.keys(ACTIONS).find(k => s[k] != null);
  if (!key) throw new Error('unknown step ' + JSON.stringify(s));
  return ACTIONS[key](page, s, loc, log, n);
}

(async () => {
  const { chromium } = require('playwright');
  fs.mkdirSync(out, { recursive: true });
  const steps = JSON.parse(fs.readFileSync(stepsFile, 'utf8'));
  const exe = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE; // cloud containers; unset on a Mac
  const browser = await chromium.launch({ headless: !args.includes('--headed'), args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'], ...(exe ? { executablePath: exe } : {}) });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, colorScheme: opt('--theme', 'dark') });
  const log = { url: base, steps: [], console: [], pageErrors: [], api: [], shots: [], texts: {} };
  page.on('console', m => {
    if (!['error', 'warning'].includes(m.type()) || NOISE.some(r => r.test(m.text()))) return;
    log.console.push(`${m.type()}: ${m.text()}`.slice(0, 500));
  });
  page.on('pageerror', e => log.pageErrors.push(String(e).slice(0, 500)));
  page.on('response', r => { if (r.url().includes('/api/') && r.status() >= 400) log.api.push(`${r.status()} ${r.url()}`); });
  let failed = 0;
  for (const [i, s] of steps.entries()) {
    const t = Date.now();
    try { await act(page, s, log, i); log.steps.push({ i, step: s, ok: true, ms: Date.now() - t }); }
    catch (e) {
      failed++;
      log.steps.push({ i, step: s, ok: false, ms: Date.now() - t, error: String(e.message || e).split('\n')[0] });
      await page.screenshot({ path: path.join(out, `${String(i).padStart(2, '0')}-FAILED.png`) }).catch(() => {});
    }
  }
  await browser.close();
  fs.writeFileSync(path.join(out, 'log.json'), JSON.stringify(log, null, 2));
  console.log(`${steps.length - failed}/${steps.length} steps ok, ${log.console.length} console, ${log.pageErrors.length} page errors, ${log.api.length} api>=400 -> ${out}/log.json`);
  process.exit(failed ? 1 : 0);
})();
