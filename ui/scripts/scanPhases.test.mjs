import assert from 'node:assert/strict';
import test from 'node:test';
import { scanPhase, progressLabel } from '../src/scanPhases.js';
// The rendering kit registers a clipboard handler on import.
globalThis.document = { addEventListener() {} };
const { scanTiming } = await import('../src/shell/sec/kit.js');
delete globalThis.document;
import { renderReport } from '../src/report/render.js';

test('scan and score charts agree with the printed report', () => {
  const rounds = ['ground', 'drone', 'drone'].map(platform => ({ platform }));
  const run = { rounds, summary: { stage: 'ground-drone', scan_time_s: { rounds: [80, 10, 50], total: 80 } } };
  for (const html of [scanTiming(run), renderReport({ run })]) {
    assert.match(html, /Ground Scan.*Aerial Survey.*Aerial Scan/s);
    assert.doesNotMatch(html, /\brounds?\b/i);
  }
});

test('platform-specific numbering works for abbreviated runs and fixed stations', () => {
  const pair = [{ platform: 'drone' }, { platform: 'drone' }];
  assert.equal(scanPhase(pair, 0, 'ground-drone'), 'Aerial Survey');
  assert.equal(scanPhase(pair, 1, 'ground-drone'), 'Aerial Scan');
  assert.equal(scanPhase([{}], 0, 'ground'), 'Ground Scan');
  assert.equal(scanPhase([], 0, 'fixed-tls'), 'Target Survey');
  assert.equal(scanPhase([], 1, 'fixed-tls'), 'Station Scan');
});

test('live progress uses the same names and handles the final stop check', () => {
  assert.match(progressLabel('ground round 0 plan'), /^Ground Scan/);
  assert.match(progressLabel('drone round 0 fly'), /^Aerial Survey/);
  assert.match(progressLabel('drone round 1 localize'), /^Aerial Scan/);
  assert.match(progressLabel('ground round 1 plan'), /^Checking/);
  assert.match(progressLabel('drone round 2 plan'), /^Checking/);
  assert.equal(progressLabel('fuse'), 'fuse');
});
