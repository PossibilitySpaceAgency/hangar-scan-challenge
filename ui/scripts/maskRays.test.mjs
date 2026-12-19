/* global window, document, process, console */
import assert from 'node:assert/strict';
import { chromium } from 'playwright';

const browser = await chromium.launch({ args: ['--enable-unsafe-swiftshader'] });
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  page.on('pageerror', e => { throw e; });
  const shaderErrors = [];
  page.on('console', msg => {
    if (msg.type() === 'error' && /shader|webglprogram/i.test(msg.text())) shaderErrors.push(msg.text());
  });
  await page.goto(process.argv[2] ?? 'http://127.0.0.1:5174/');
  await page.waitForFunction(() => window.__shell && window.__hsc);
  await page.click('[data-example="concave-machine"]');
  await page.waitForSelector('#input[open]', { state:'hidden' });
  await page.click('[data-sup="ENV"]');
  await page.click('[data-sub="ENV.RUN"]');
  await page.waitForFunction(() => window.__hsc.G.envelope.visible);
  const cameras = await page.evaluate(() => window.__shell.selected().cameras);
  assert.equal(cameras.length, 8);
  const surfaces = new Set();
  for (const cam of cameras) {
    await page.evaluate(() => document.activeElement?.blur());
    await page.keyboard.press('.'); // fine step: the next camera
    await page.waitForFunction(id => {
      const group = window.__hsc.G.maskRays;
      return group?.visible && group.userData.camera?.id === id && group.children.length === 3;
    }, cam.id, { timeout: 4000 });
    const { start, hits } = await page.evaluate(() => {
      const [, rays, projection] = window.__hsc.G.maskRays.children;
      const points = rays.geometry.attributes.position.array;
      const hits = [];
      for (let i = 3; i < points.length; i += 6) {
        const [x, y, z] = points.slice(i, i + 3);
        if (Math.abs(z) < 1e-4) hits.push('floor');
        else if (Math.abs(Math.abs(x) - 40) < 1e-4 || Math.abs(Math.abs(y) - 36) < 1e-4) hits.push('wall');
        else throw Error('Ray misses hangar boundary');
      }
      if (!projection.material.uniforms.maskTex.value.image.data.includes(1)) throw Error('Empty mask');
      return { start: Array.from(points.slice(0, 3)), hits };
    });
    for (const hit of hits) surfaces.add(hit);
    assert.ok(start.length === 3 && start.every((x, i) => Math.abs(x - cam.pose.position[i]) < 0.0001));
  }
  assert.deepEqual(surfaces, new Set(['floor', 'wall']));
  // Fine steps go back through the same cameras; Play runs on into Scan.
  await page.keyboard.press(',');
  await page.waitForFunction(id => window.__hsc.G.maskRays.userData.camera?.id === id, cameras.at(-2).id, { timeout: 4000 });
  await page.click('#d-play');
  await page.waitForFunction(() => window.__shell.active().sup.id === 'SCAN', null, { timeout: 20000 });
  await page.click('#d-play');
  assert.deepEqual(shaderErrors, []);
  console.log(cameras.length, 'camera steps, step back and play into Scan passed');
  await page.evaluate(() => window.__shell.go('SCENE'));
  assert.equal(await page.evaluate(() => window.__hsc.G.maskRays.children.length), 0);
} finally {
  await browser.close();
}
