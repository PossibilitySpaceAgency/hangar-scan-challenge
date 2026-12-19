/* global document */
import console from "node:console";
import { env } from 'node:process';
import { Buffer } from "node:buffer";
// Exercise the release page and built renderer with intercepted requests only.
import { existsSync, readFileSync } from 'node:fs';
import { chromium } from 'playwright';
import assert from 'node:assert/strict';
import { URL, fileURLToPath } from 'node:url';

const browser = await chromium.launch({ args: ['--enable-unsafe-swiftshader'] });
try {
  const page = await browser.newPage();
  page.setDefaultTimeout(10000);
  const errors = [], posts = [], clouds = [];
  page.on('pageerror', e => errors.push(e.message));
  const job = { id:'sample-1', state:'done', created:1, stages:[], summary:{points:123, coverage_3mm:0.72},
    outputs:['motion.json','run.json','scan.ply','run-report.json'] };
  const next = { ...job, id:'sample-2', state:'queued', outputs:[], summary:{} };
  const motion = {schema:'hsc.motion/1', t_end_s:10, vehicles:[{ id:'ground-1', kind:'ground',
    product:'boston-dynamics-spot', sensor:'riegl-vz-600i', samples:[{t:0,p:[1,2,0],phase:'walk'}, {t:10,p:[5,2,0],phase:'walk'}] }]};
  const serveFile = (route, local) => existsSync(local) ? route.fulfill({path:local}) : route.fulfill({status:404});
  await page.route('**/*', route => {
    const request = route.request(), path = new URL(request.url()).pathname;
    if (request.method() === 'POST') {
      posts.push(path);
      return route.fulfill({json:next});
    }
    if (path === '/api/jobs') return route.fulfill({json:{jobs:[job,next]}});
    if (path === '/api/jobs/sample-1') return route.fulfill({json:job});
    if (path === '/api/jobs/sample-2') return route.fulfill({json:next});
    if (path.startsWith('/api/') && path.endsWith('/run.json')) return route.fulfill({json:{envelope_m3:{candidate:18,unresolved:2,excluded:4,ruled_out:55}}});
    if (path.endsWith('/scan.ply')) {
      clouds.push(path);
      const header = 'ply\nformat binary_little_endian 1.0\nelement vertex 1\nproperty float x\nproperty float y\nproperty float z\nproperty uchar sensor\nproperty ushort scan\nproperty uint ray\nend_header\n';
      return route.fulfill({body:Buffer.concat([Buffer.from(header), Buffer.alloc(19)])});
    }
    if (path.startsWith('/api/') && path.endsWith('/motion.json')) return route.fulfill({json:motion});
    if (path.startsWith('/api/')) return route.fulfill({status:404});
    const file = path.endsWith('/') ? path + 'index.html' : path;
    const local = fileURLToPath(new URL('../../src/hangar/service/static' + file,import.meta.url));
    return serveFile(route, local);
  });
  await page.goto('http://viewer.test/');
  const view = id => page.click('[data-view="' + id + '"]');
  const suite = readFileSync(new URL('../../config/cases.toml', import.meta.url), 'utf8');
  const names = [...suite.matchAll(/^name = "(.+)"/gm)].map(m => m[1]).filter(n => n !== 'Empty hangar');
  const bundled = existsSync(new URL('../../src/hangar/service/static/examples/index.json', import.meta.url));
  if (bundled) await page.waitForSelector('#examples a');
  assert.deepEqual(await page.locator('#examples > *').evaluateAll(nodes => nodes.map(n => n.firstChild.textContent)), bundled ? names : []);
  if (env.HSC_TEST_EXAMPLES) {
    const links = await page.locator('#examples a').all();
    assert.equal(links.length, 15);
    for (const link of links) {
      const hash = await link.getAttribute('href');
      await link.click();
      const player = page.frameLocator('#viewer');
      await player.locator('#coverage:not([hidden])').waitFor();
      await page.waitForFunction(() => Number(document.querySelector('#viewer').contentDocument?.querySelector('#scrub')?.value) > 0);
      assert.equal(await page.getAttribute('#viewer','src'), 'replay/' + hash);
      assert(await page.isHidden('#cloud-view'));
      await view('envelope');
      assert.match(await page.innerText('#carve'), /m³/);
      await view('score');
      await page.waitForSelector('#mapwrap:not([hidden])');
      assert.match(await page.innerText('#hero'), /%/);
      assert.equal(await page.locator('#downloads a').count(), 4);
      await view('input');
      console.log('Playback passed',hash);
    }
    assert.deepEqual(posts, []);
    assert.deepEqual(clouds, []);
  }
  await page.click('[href="#sample-1"]');
  await page.waitForSelector('#results:not([hidden])');
  assert.match(await page.innerText('#hero'), /72.0/);
  await view('setup');
  const frame = page.frameLocator('#viewer');
  await frame.getByText('8 fixed cameras').waitFor();
  await frame.getByLabel('Targets').uncheck();
  await view('envelope');
  assert.match(await page.innerText('#carve'), /18 m³/);
  await view('scan');
  await frame.getByText('simulated', { exact:false }).first().waitFor();
  assert.deepEqual(clouds, []);
  await page.click('#cloud-view');
  await frame.getByText('1 of 1 points').waitFor();
  assert.deepEqual(clouds, ['/api/jobs/sample-1/files/scan.ply']);
  await view('score');
  assert.match(await page.getAttribute('#downloads a[download][href$="scan.ply"]','href'), /sample-1/);
  await view('input');
  assert.deepEqual(posts, []);
  await page.setInputFiles('#file', {name:'test.stl', mimeType:'model/stl',buffer:Buffer.alloc(134)});
  await page.click('#go');
  await page.getByText('Queued behind another run').waitFor();
  assert.deepEqual(posts, ['/api/jobs']);
  assert.equal(await page.innerHTML('#downloads'), '');
  assert.equal(await page.getAttribute('#report','href'), null);
  assert(await page.isDisabled('[data-view="score"]'));
  await page.reload();
  await page.getByText('Queued behind another run').waitFor();
  assert.equal(posts.length, 1);
  assert.deepEqual(errors, []);
} finally { await browser.close(); }
