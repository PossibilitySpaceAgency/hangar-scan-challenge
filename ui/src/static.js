// Read-only hosted build (VITE_STATIC=1, served at /app on the hosted site): no lab server. Every
// request the app makes to the lab (/api, /arch, READMEs) is answered from a snapshot recorded by
// scripts/snapshot.cjs: snap/index.json maps each URL to a file and the headers it came with.
// Anything not in the snapshot answers 404, and writes answer 403, so the app shows its empty states.
import { hostedRoutes, hostedId } from './hosted.js';
export const STATIC = !!import.meta.env.VITE_STATIC;
// A hosted job link (/#<job id>) opens that job in the app (shell/input.js reads this).
export const hashJob = () => { const id = decodeURIComponent(location.hash.slice(1)); return STATIC && hostedId(id) ? id : null; };

if (STATIC) {
  const real = window.fetch.bind(window);
  const hosted = hostedRoutes(real);
  const base = new URL('./snap/', document.baseURI);
  const manifest = real(new URL('index.json', base)).then(r => r.json()).catch(() => ({}));
  // /api/jobs belongs to the hosted service (upload, status, results); everything else is the snapshot.
  const lab = p => !/^\/api\/jobs(\/|$)/.test(p) && /^\/(api|arch)\/|README\.md$|^\/docs\/engineering\.md$/.test(p);
  const methodOf = (input, init) => (init.method || input.method || 'GET').toUpperCase();
  const json = (body, status) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
  window.fetch = async (input, init = {}) => {
    const url = new URL(typeof input === 'string' ? input : input.url, location.href);
    if (url.origin !== location.origin || !lab(url.pathname)) return real(input, init);
    const method = methodOf(input, init);
    if (method !== 'GET' && method !== 'HEAD') return json({ error: 'read-only hosted viewer: run scans from the upload page' }, 403);
    return (await hosted(url)) ?? snapshot(url, method, input, init);
  };
  async function snapshot(url, method, input, init) {
    const hit = (await manifest)[url.pathname + url.search];
    // Blueprint files ship as plain files beside the app (build-hosted.sh).
    if (!hit && /^\/(arch|docs)\/|^\/api\/bom\/[^/]+\/./.test(url.pathname)) return real(input, init);
    if (!hit) return json({ error: 'not in this snapshot' }, 404);
    if (method === 'HEAD') return new Response(null, { status: 200, headers: hit.h });
    const r = await real(new URL(hit.f, base));
    return new Response(r.ok ? await r.arrayBuffer() : null, { status: r.ok ? 200 : 404, headers: hit.h });
  }
  document.documentElement.classList.add('static');
}
