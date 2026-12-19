import { defineConfig } from 'vite';

// Hosted replay page and run report (report.html#<job>): a static bundle the service and the Worker serve at /replay/ (see
// src/hangar/service/README.md). Rebuild with `npm run build:replay` after changing ui/src/replay
// or the viewport layers and models it imports; the built files are committed.
export default defineConfig({
  base: './',
  build: {
    outDir: '../src/hangar/service/static/replay', emptyOutDir: true,
    rollupOptions: { input: { index: 'replay.html', report: 'report.html' } },
  },
});
