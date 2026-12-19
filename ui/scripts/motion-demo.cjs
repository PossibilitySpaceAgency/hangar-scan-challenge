// Writes a synthetic hsc.motion/1 file for UI checks until a real joint run exists:
//   node scripts/motion-demo.cjs <out.json> [half-size-m]
// Spot + VZ-600i walks a ring of stances and scans at each; the Spirit + MotionCam-L takes off from
// its pad (MotionCam fixed 60 deg down, no gimbal), crosses at transit height, scans a lawnmower over the top, returns home for a battery
// swap, finishes and lands. Positions are made up around a box at the origin: a UI fixture, not a plan.
const fs = require('fs');
const out = process.argv[2], R = +(process.argv[3] ?? 2.5);
const T = { ground: [], drone: [] }, caps = { ground: [], drone: [] };
let t = 0;
const S = (k, p, phase, yaw) => T[k].push({ t: +t.toFixed(2), p: p.map(x => +x.toFixed(3)), phase, ...(yaw != null ? { yaw } : {}) });
const go = (k, p, phase, v) => { const a = T[k].at(-1).p; t += Math.hypot(p[0] - a[0], p[1] - a[1], p[2] - a[2]) / v; S(k, p, phase); };

// Ground: dock, then 8 stances on a ring 3 m outside the box, 40 s panorama each.
S('ground', [-12, -10, 0], 'dock'); t += 5; S('ground', [-12, -10, 0], 'walk');
for (let i = 0; i < 8; i++) {
  const a = Math.PI * 1.25 + i * Math.PI / 4, p = [(R + 3) * Math.cos(a), (R + 3) * Math.sin(a), 0];
  go('ground', p, 'scan', 1.0);
  caps.ground.push({ t: +(t + 20).toFixed(2), p, look: [-Math.cos(a), -Math.sin(a), 0] });
  t += 40; S('ground', p, 'walk');
}
go('ground', [-12, -10, 0], 'dock', 1.0);
const tGround = t;

// Drone: pad at (12, -10), RTH height 18.5 m, transit 6 m above the box, 1.2 m standoff captures.
t = 0;
const home = [12, -10, 0], rth = 18.5, top = R + 1.2;
S('drone', home, 'dock'); t += 10; S('drone', home, 'takeoff');
const sortie = rows => {
  go('drone', [home[0], home[1], rth], 'transit', 2.5);
  go('drone', [rows[0][0], rows[0][1], rth], 'transit', 5);
  go('drone', [rows[0][0], rows[0][1], top], 'scan', 1.5);
  for (const [x, y] of rows) { go('drone', [x, y, top], 'scan', 0.8); const h = Math.hypot(x, y) || 1; caps.drone.push({ t: +(t + 0.5).toFixed(2), p: [x, y, top], look: [-0.5 * x / h, -0.5 * y / h, -0.866] }); t += 1.5; S('drone', [x, y, top], 'scan'); }
  const last = T.drone.at(-1).p;
  T.drone.at(-1).phase = 'rth';
  go('drone', [last[0], last[1], rth], 'rth', 2.5);
  go('drone', [home[0], home[1], rth], 'rth', 5);
  T.drone.at(-1).phase = 'land';
  go('drone', [home[0], home[1], 0], 'dock', 1.2);
};
const grid = [];
for (let j = 0, y = -R; y <= R + 1e-6; y += 1, j++) for (let k = 0; k <= 2 * R; k += 1) grid.push([j % 2 ? R - k : -R + k, y]);
const half = Math.ceil(grid.length / 2);
sortie(grid.slice(0, half));
T.drone.at(-1).phase = 'swap'; t += 120; S('drone', home, 'takeoff');
sortie(grid.slice(half));
const m = {
  schema: 'hsc.motion/1', demo: true, t_end_s: +Math.max(t, tGround).toFixed(2),
  vehicles: [
    { id: 'ground-1', kind: 'ground', product: 'boston-dynamics-spot', sensor: 'riegl-vz-600i', home: [-12, -10, 0], samples: T.ground, captures: caps.ground },
    { id: 'drone-1', kind: 'drone', product: 'ascent-spirit', sensor: 'photoneo-motioncam3d-l', home, samples: T.drone, captures: caps.drone },
  ],
  stations: [],
  fiducials: [[-39.9, -20], [-39.9, 0], [-39.9, 20]].map(([x, y]) => ({ p: [x, y, 2], n: [1, 0, 0] })),
  collisions: [],
};
fs.writeFileSync(out, JSON.stringify(m));
console.log(out, m.t_end_s, 's', T.ground.length + T.drone.length, 'samples');
