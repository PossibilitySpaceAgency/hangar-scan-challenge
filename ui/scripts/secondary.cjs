// Run against the local preview with node ui/scripts/secondary.cjs [url].
// No jobs are started. Keep the private digest out of snapshots and test output.
const assert = require('node:assert/strict');
const { chromium } = require('playwright');

async function review(page) {
  await page.goto(process.argv[2] || 'http://127.0.0.1:5174/');
  const click = selector => page.locator(selector).first().click();
  const escape = () => page.keyboard.press('Escape');
  await page.locator('#bom-tab b').waitFor();
  await click('#input form button');
  await click('#bom-tab');
  await page.keyboard.press('Shift+Tab');
  assert(await page.locator('#bom :focus').count(), 'Focus left the BOM');
  for (const width of [1024,1152,1280,1366,1440]) {
    await page.setViewportSize({ width, height:768 });
    for (const assembly of await page.locator('.bom-rail button').all()) {
      await assembly.click();
      assert(await page.locator('.bom-center').evaluate(el => el.scrollWidth <= el.clientWidth + 1), 'BOM overflow at ' + width);
    }
  }
  await click('.bom-rail button');
  await click('#bom [data-trade]');
  await page.locator('.tr-body td[data-hint]').first().hover();
  await page.locator('dialog.tr .hint.on').waitFor();
  await escape();
  assert(await page.locator('#bom').isVisible());
  await escape();
  assert(await page.locator('#bom-tab:focus').count());
  await click('#report-btn');
  if (await page.locator('.rr-empty').count()) {
    assert((await page.locator('.rr-empty').boundingBox()).height < 350);
    await click('.rr-empty [data-act=cloud]');
    assert(await page.locator('[data-sub="SCAN.CLD"][aria-selected=true]').count());
  } else await escape();
  await click('#rules-btn');
  await page.locator('#rules-list h3, #rules-list p').first().waitFor();
  if (await page.locator('#rules-list h3').count()) {
    await page.fill('#rules-q', 'scan');
    assert(await page.locator('#rules-list mark').count());
  }
  await click('#rules .secondary-close');
  await click('[data-sup=SUBMIT]');
  if (await page.locator('[data-read]').count()) {
    await click('[data-read]');
    await click('.submission-reader .secondary-close');
  }
  const map = await page.context().newPage();
  await map.goto(new URL(await page.locator('#blueprint').getAttribute('href'), page.url()).href);
  for (const mode of ['light','dark','auto']) {
    await page.selectOption('#theme select',mode);
    const theme = await page.evaluate(() => document.documentElement.dataset.theme);
    await map.waitForFunction(expected => document.documentElement.dataset.theme === expected, theme);
    for (const tab of await map.locator('#tabs button').all()) await tab.click();
  }
  assert.equal(await map.locator('#tabs button').count(), 6);
}

async function main() {
  const browser = await chromium.launch({args:['--enable-unsafe-swiftshader']});
  try {
    const context = await browser.newContext({colorScheme:'light'});
    const page = await context.newPage();
    page.setDefaultTimeout(10000);
    await review(page);
    console.log('PASS secondary views');
  } finally { await browser.close(); }
}
main().catch(e => { console.error(e); process.exitCode = 1; });
