import { URL } from 'node:url';
import assert from 'node:assert/strict';
import { Buffer } from 'node:buffer';
import { readFile } from 'node:fs/promises';
import { test } from 'node:test';
import { chromium } from 'playwright';

test('a rejected upload stays on Input and retries the same STL without restoring the prior replay', async () => {
  const html = await readFile(new URL('../../src/hangar/service/static/index.html', import.meta.url), 'utf8');
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(5000);
    const bodies = [];
    await page.route('**/*', route => {
      const req = route.request();
      const path = new URL(req.url()).pathname;
      if (path === '/') return route.fulfill({ contentType:'text/html', body:html });
      if (path === '/examples/index.json') return route.fulfill({ json:{ tray:'Tray' } });
      if (path === '/examples/tray-run.json') return route.fulfill({ json:{ coverage_3mm:0.65 } });
      if (path === '/api/jobs' && req.method() === 'POST') {
        bodies.push(req.postDataBuffer().toString());
        if (bodies.length === 1) return route.fulfill({ status:429, json:{ error:'Retry in one minute' } });
        if (bodies.length === 2) return route.fulfill({ status:503, body:'<html>Unavailable</html>' });
        return route.fulfill({ json:{ id:'new-run' } });
      }
      if (path === '/api/jobs/new-run') return route.fulfill({ json:{ id:'new-run', state:'queued', stages:[] } });
      return route.fulfill({ json:{ jobs:[] } });
    });
    await page.goto('http://localhost/');
    await page.getByText('Tray').click();
    await page.waitForSelector('[data-view="scan"][aria-current="true"]');
    await page.click('[data-view="input"]');
    await page.setInputFiles('#file', { name:'part.STL', mimeType:'model/stl', buffer:Buffer.from('part') });
    for (const message of ['Retry in one minute', 'Upload failed. Check the file and retry.']) {
      await page.click('#go');
      await page.getByText(message).waitFor();
      assert.equal(new URL(page.url()).hash, '');
      assert.equal(await page.isVisible('#job'), false);
      assert.equal(await page.isEnabled('[data-view="score"]'), false);
      assert.equal(await page.isEnabled('#go'), true);
    }
    await page.click('#go');
    await page.getByText('Queued behind another run').waitFor();
    assert.deepEqual(bodies, ['part', 'part', 'part']);
    assert.equal(new URL(page.url()).hash, '#new-run');
    assert.equal(await page.textContent('#uploadError'), '');
  } finally {
    await browser.close();
  }
});
