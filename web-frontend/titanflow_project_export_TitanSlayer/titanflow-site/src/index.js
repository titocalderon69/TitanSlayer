/**
 * TitanSlayer · titanflow-site
 * Redirección permanente al Worker unificado (titanflow-license) + proxy fallback para /api/*.
 */

const DEFAULT_TARGET = 'https://titanflow-license.titanflow-license-260.workers.dev';

export default {
  async fetch(request, env) {
    const u = new URL(request.url);
    const targetBase = env?.TARGET_BASE_URL || DEFAULT_TARGET;

    if (u.pathname === '/' || u.pathname === '/get-key' || u.pathname === '/index.html') {
      const path = u.pathname === '/index.html' ? '/' : u.pathname;
      return Response.redirect(`${targetBase}${path}${u.search}`, 301);
    }

    if (u.pathname.startsWith('/api/')) {
      const h = new Headers(request.headers);
      h.delete('host');
      h.delete('content-length');
      const init = { method: request.method, headers: h, redirect: 'manual' };
      if (request.method !== 'GET' && request.method !== 'HEAD') {
        init.body = request.body;
        init.duplex = 'half';
      }
      return fetch(new Request(`${targetBase}${u.pathname}${u.search}`, init));
    }

    return new Response('Not found', { status: 404 });
  }
};
