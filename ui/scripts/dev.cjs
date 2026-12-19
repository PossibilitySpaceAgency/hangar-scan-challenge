// Live UI in one command: the local API server plus the Vite dev server with hot reload.
//   npm run live --prefix ui        then open http://localhost:5173
// Ports: HSC_PORT (API, default 8770) and UI_PORT (Vite, default 5173). The Codex UX tester runs its
// own copy on 8771/5174 through scripts/ux-sync.sh so it never restarts Corey's preview.
// Client edits hot-reload; restart this after a change under src/hangar/ui/.
// Python for the server: $HSC_PY (default "uv run --locked python"). Extra args go to the server
// (for example: npm run live --prefix ui -- --no-jobs).
const { existsSync } = require('fs');
const { spawn, spawnSync } = require('child_process');
const path = require('path');

const ROOT = path.resolve(__dirname, '../..');
const py = (process.env.HSC_PY || 'uv run --locked python').split(' ');
const args = process.argv.slice(2);
if (!args.includes('--demo') && !args.some(a => a === '--runs' || a.startsWith('--runs=')) &&
    !existsSync(path.join(ROOT, 'runs/bom/index.json'))) {
  const result = spawnSync(py[0], [...py.slice(1), 'tools/bom.py', '--all'], { cwd: ROOT, stdio: 'inherit' });
  if (result.status !== 0) console.warn('Check BOM generation and compliance above.');
}
const kids = [
  spawn(py[0], [...py.slice(1), '-m', 'hangar.lab.server', '--port', process.env.HSC_PORT || '8770', ...args], { cwd: ROOT, stdio: 'inherit' }),
  spawn(process.platform === 'win32' ? 'npx.cmd' : 'npx', ['vite', '--port', process.env.UI_PORT || '5173', '--strictPort'], { cwd: path.join(ROOT, 'ui'), stdio: 'inherit' }),
];
const stop = code => { kids.forEach(k => k.exitCode === null && k.kill()); process.exit(code); };
kids.forEach(k => k.on('exit', c => stop(c ?? 0)));
['SIGINT', 'SIGTERM'].forEach(s => process.on(s, () => stop(0)));
