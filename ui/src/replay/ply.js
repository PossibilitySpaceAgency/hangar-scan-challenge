// Read the fusion writers' binary vertex records (system/fusion/cloud.py): fixed TLS writes
// x y z sensor(uchar) scan(ushort) ray(uint), 19 bytes; ground-drone adds platform, a uint scan,
// sigma, n and mask, 28 bytes. Any little-endian layout with float x, y, z first is read.
// Keep at most limit measured XYZ samples even when a file is several GB.
const end = 'end_header\n';
const SIZE = { char: 1, uchar: 1, int8: 1, uint8: 1, short: 2, ushort: 2, int16: 2, uint16: 2,
  int: 4, uint: 4, int32: 4, uint32: 4, float: 4, float32: 4, double: 8, float64: 8 };
const GET = { 1: 'getUint8', 2: 'getUint16', 4: 'getUint32' };
function count(header) {
  const n = header.match(/\nelement vertex (\d+)\n/);
  const props = [...header.matchAll(/^property (\w+) (\w+)$/gm)].map(m => ({ type: m[1], name: m[2] }));
  if (!header.startsWith('ply\nformat binary_little_endian 1.0\n') || !n || props.some(p => !SIZE[p.type]) ||
      props.slice(0, 3).map(p => p.type + ' ' + p.name).join() !== 'float x,float y,float z') {
    throw Error('Unsupported PLY format. Use the download instead.');
  }
  const layout = { stride: 0 };
  for (const p of props) {
    if (p.name === 'sensor' || p.name === 'scan') layout[p.name] = { at: layout.stride, get: GET[SIZE[p.type]] };
    layout.stride += SIZE[p.type];
  }
  const size = Number(n[1]);
  if (!Number.isSafeInteger(size * layout.stride) || !size) throw Error('Invalid point count.');
  return { size, layout };
}

async function readHeader(reader) {
  let pending = new Uint8Array(0);
  while (pending.length < 4096) {
    const { value, done } = await reader.read();
    if (done) break;
    const bytes = new Uint8Array(pending.length + value.length);
    bytes.set(pending);
    bytes.set(value, pending.length);
    const header = new TextDecoder().decode(bytes.subarray(0, 4096));
    const index = header.indexOf(end);
    if (index >= 0) {
      const offset = index + end.length;
      const { size, layout } = count(header.slice(0, offset));
      return { total: size, layout, bytes: bytes.subarray(offset) };
    }
    pending = bytes;
  }
  throw Error('Missing PLY header.');
}

// cols 3: x y z; cols 5: x y z sensor scan (the lab's points.bin record, for the full app).
export async function sampleCloud(stream, progress, limit = 200000, cols = 3) {
  const reader = stream.getReader();
  try {
    const { total, layout, bytes } = await readHeader(reader);
    const { stride, sensor, scan } = layout;
    const field = (data, at, f) => f ? data[f.get](at + f.at, true) : 0;
    const step = Math.ceil(total / limit);
    const xyz = new Float32Array(Math.ceil(total / step) * cols);
    let chunk = bytes, consumed = 0, next = 0, k = 0;
    for (;;) {
      const data = new DataView(chunk.buffer, chunk.byteOffset, chunk.byteLength);
      while (next < total && (next - consumed) * stride + stride <= chunk.length) {
        const offset = (next - consumed) * stride;
        for (let i = 0; i < 3; i++) xyz[k++] = data.getFloat32(offset + 4 * i, true);
        if (cols === 5) { xyz[k++] = field(data, offset, sensor); xyz[k++] = field(data, offset, scan); }
        next += step;
      }
      const records = Math.floor(chunk.length / stride);
      consumed += records;
      progress(consumed / total);
      const tail = chunk.subarray(records * stride);
      const { done, value } = await reader.read();
      if (done) {
        if (consumed !== total || tail.length) throw Error('Incomplete PLY. Try again.');
        return { xyz, total };
      }
      chunk = new Uint8Array(tail.length + value.length);
      chunk.set(tail);
      chunk.set(value, tail.length);
    }
  } finally { await reader.cancel(); }
}
