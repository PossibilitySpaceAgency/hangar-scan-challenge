import { defineConfig } from 'vite';

const backend = 'http://127.0.0.1:' + (process.env.HSC_PORT || '8770');
// Build output goes to runs/ui-dist, which is already gitignored.
export default defineConfig({
  base: './',
  build: { outDir: '../runs/ui-dist', emptyOutDir: true, rollupOptions: {
    output: {
      manualChunks(id) {
        if (id.includes('/node_modules/three/')) return 'three';
        if (id.includes('/node_modules/')) return 'controls';
      },
    },
  } },
  server: { proxy: { '/api': backend, '/arch/': backend, '^/(src/hangar/.*|ui)/README[.]md$': backend, '/docs/engineering.md': backend } },
});
