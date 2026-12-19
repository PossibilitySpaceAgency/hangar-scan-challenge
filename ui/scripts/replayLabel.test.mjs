import { readFileSync } from 'node:fs';
import { URL } from 'node:url';
import test from 'node:test';
import assert from 'node:assert/strict';
import { replayLabel } from '../src/shell/replayLabel.js';

test('only the three superseded recordings carry a separate benchmark', () => {
  for (const [run, name] of [
    ['6c18a78529b0eeb66949', 'battery-tray'],
    ['5bf0bb5603c92c872703', 'truck-cap'],
    ['3c9122c05adbcf74941e', 'air-compressor'],
  ]) {
    const path = new URL(`../../src/hangar/service/static/examples/${name}-run.json`, import.meta.url);
    const pct = (JSON.parse(readFileSync(path, 'utf8')).coverage_3mm * 100).toFixed(1);
    assert.equal(replayLabel(run), `Benchmark with 1 drone · ${pct}% at 3 mm. Earlier ground-only replay`);
  }
  assert.equal(replayLabel('new-scan'), '');
  assert.equal(replayLabel(null), '');
});
