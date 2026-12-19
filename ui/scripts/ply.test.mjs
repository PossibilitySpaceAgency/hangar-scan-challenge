import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Buffer } from 'node:buffer';
import { ReadableStream } from 'node:stream/web';
import { sampleCloud } from '../src/replay/ply.js';

const header = Buffer.from('ply\nformat binary_little_endian 1.0\nelement vertex 000000000005\nproperty float x\nproperty float y\nproperty float z\nproperty uchar sensor\nproperty ushort scan\nproperty uint ray\nend_header\n');
const points = Buffer.alloc(5 * 19);
for (let i = 0; i < 5; i++) for (let j = 0; j < 3; j++) points.writeFloatLE(i * 3 + j, i * 19 + j * 4);
const ply = Buffer.concat([header, points]);
function chunks(data, step) {
  return new ReadableStream({ start(c) {
    for (let i = 0; i < data.length; i += step) c.enqueue(data.subarray(i, i + step));
    c.close();
  } });
}

test('PLY samples actual XYZ across arbitrary header and record boundaries', async () => {
  for (const size of [1, 7, 19, 49, 1024]) {
    const { xyz, total } = await sampleCloud(chunks(ply, size), () => {}, 2);
    assert.equal(total, 5);
    assert.deepEqual([...xyz], [0, 1, 2, 9, 10, 11]);
  }
});
test('reject incomplete or unsupported PLY', async () => {
  await assert.rejects(sampleCloud(chunks(ply.subarray(0,-1), 20), () => {}), /Incomplete/);
  await assert.rejects(sampleCloud(chunks(points, 19), () => {}), /header/);
});
