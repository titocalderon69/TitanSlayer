/**
 * TitanFlow · titanflow-license
 * Worker unificado: storefront (/ y /get-key), verificación de licencias, LootLabs (12 h),
 * Polar (7 días), /version y panel /admin sobre Cloudflare D1 (con fallback a KEYS_KV).
 */
import {
  bindLicenseHwidAtomic,
  checkRateLimit,
  claimLootlabsSessionAtomic,
  claimPolarEvent,
  createLootlabsSession,
  deleteLicense,
  findLootlabsSession,
  findPendingLootlabsSessionByIp,
  finishPolarEvent,
  getLicenseByDigest,
  getPolarCheckout,
  insertLicense,
  insertPolarCheckoutIdempotent,
  listLicenses,
  markLootlabsSessionVerified,
  releasePolarEvent,
  updateLicense
} from './db.js';
import { adminPage, storefrontPage } from './pages.js';

const DEFAULT_BASE_URL = 'https://titanflow-license.titanflow-license-260.workers.dev';

const cors = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Headers': 'Content-Type, Authorization',
  'Access-Control-Allow-Methods': 'GET, POST, OPTIONS'
};

const htmlHeaders = {
  'Content-Type': 'text/html; charset=utf-8',
  'Cache-Control': 'no-store',
  'X-Frame-Options': 'DENY',
  'X-Content-Type-Options': 'nosniff',
  'Referrer-Policy': 'no-referrer'
};

const json = (data, status = 200, extra = {}) => new Response(JSON.stringify(data), {
  status,
  headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', ...cors, ...extra }
});

const text = value => new TextEncoder().encode(value);
const hex = bytes => [...new Uint8Array(bytes)].map(x => x.toString(16).padStart(2, '0')).join('');
async function sha(value) { return hex(await crypto.subtle.digest('SHA-256', text(value))); }

function newKey() {
  const alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
  const a = new Uint8Array(12);
  crypto.getRandomValues(a);
  return 'TITAN-' + [...a].map(x => alphabet[x % alphabet.length]).join('').match(/.{1,4}/g).join('-');
}

/* Comparación en tiempo constante para no filtrar credenciales por timing. */
function safeEq(a, b) {
  const x = String(a ?? ''), y = String(b ?? '');
  if (!x || !y || x.length !== y.length) return false;
  let diff = 0;
  for (let i = 0; i < x.length; i++) diff |= x.charCodeAt(i) ^ y.charCodeAt(i);
  return diff === 0;
}

function auth(request, env) {
  if (!env.ADMIN_USER || !env.ADMIN_PASSWORD) return false;
  const h = request.headers.get('Authorization') || '';
  if (!h.startsWith('Basic ')) return false;
  try {
    const raw = atob(h.slice(6));
    const i = raw.indexOf(':');
    if (i < 0) return false;
    return safeEq(raw.slice(0, i), env.ADMIN_USER) && safeEq(raw.slice(i + 1), env.ADMIN_PASSWORD);
  } catch { return false; }
}

/* Bloquea peticiones de escritura disparadas desde otro origen (CSRF con Basic Auth). */
function sameOrigin(request) {
  const sfs = request.headers.get('Sec-Fetch-Site');
  if (sfs && sfs !== 'same-origin' && sfs !== 'none') return false;
  const origin = request.headers.get('Origin');
  if (origin) { try { return origin === new URL(request.url).origin; } catch { return false; } }
  return true;
}

async function parseBody(request) {
  const ct = (request.headers.get('Content-Type') || '').toLowerCase();
  if (ct.includes('application/json')) {
    const v = await request.json().catch(() => null);
    return v && typeof v === 'object' && !Array.isArray(v) ? v : {};
  }
  if (ct.includes('form')) {
    const fd = await request.formData().catch(() => null);
    const out = {};
    if (fd) for (const [k, v] of fd.entries()) out[k] = typeof v === 'string' ? v : '';
    return out;
  }
  return {};
}

function baseOrigin(env, request) {
  return env.PUBLIC_BASE_URL || (request ? new URL(request.url).origin : DEFAULT_BASE_URL);
}

function frontend(env, request, path) {
  return new URL(path, baseOrigin(env, request)).toString();
}

function cookieValue(request, name) {
  const m = (request.headers.get('Cookie') || '').match(new RegExp('(?:^|;\\s*)' + name + '=([^;]+)'));
  if (!m) return '';
  try { return decodeURIComponent(m[1]); } catch { return ''; }
}

async function digestFor(key, env) { return sha(`${env.PEPPER}\n${key.trim().toUpperCase()}`); }
function redirectToKey(env, request, params) { return Response.redirect(`${frontend(env, request, '/get-key')}?${new URLSearchParams(params)}`, 303); }

function lootUrl(sessionId) {
  /* LootLabs usa puid como click_id de postback. `data` está reservado para un destino cifrado y no debe recibir nuestro ID de sesión. */
  return `https://loot-link.com/s?IjGWY52q&puid=${encodeURIComponent(sessionId)}`;
}

async function issueFromSession(id, session, env) {
  if (!env.PEPPER || !session || session.used || !session.verified) return null;
  const nowIso = new Date().toISOString();
  const claimed = await claimLootlabsSessionAtomic(env, id, nowIso, Date.now());
  if (!claimed) return null;
  const key = newKey();
  const digest = await digestFor(key, env);
  /* Acceso gratuito LootLabs: 12 horas. */
  const expires = new Date(Date.now() + 12 * 3600 * 1000).toISOString();
  await insertLicense(env, digest, {
    status: 'active',
    hwid_hash: null,
    expires_at: expires,
    created_at: nowIso,
    source: session.provider || 'lootlabs',
    code: env.ADMIN_SHOW_CODE !== 'off' ? key : null
  });
  return { key, expires_at: expires };
}

/* ---------- Polar checkout, webhooks y licencias Premium ---------- */

const POLAR_API = 'https://api.polar.sh';
const POLAR_VERSION = '2026-10';
const DEFAULT_POLAR_PREMIUM_CENTS = 200;

function positiveInt(value, fallback) {
  const n = Number(value);
  return Number.isInteger(n) && n > 0 ? n : fallback;
}

function b64ToBytes(value) {
  const normalized = value.replace(/-/g, '+').replace(/_/g, '/');
  const padded = normalized + '='.repeat((4 - normalized.length % 4) % 4);
  const binary = atob(padded);
  return Uint8Array.from(binary, c => c.charCodeAt(0));
}

function bytesEq(a, b) {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a[i] ^ b[i];
  return diff === 0;
}

async function verifyPolarSignature(request, rawBody, secret) {
  const id = request.headers.get('webhook-id') || '';
  const timestamp = request.headers.get('webhook-timestamp') || '';
  const signatures = request.headers.get('webhook-signature') || '';
  if (!id || id.includes('.') || !/^\d+$/.test(timestamp) || !signatures || !secret.startsWith('whsec_')) return false;
  const ts = Number(timestamp);
  if (!Number.isSafeInteger(ts) || Math.abs(Date.now() / 1000 - ts) > 300) return false;
  let key;
  try { key = b64ToBytes(secret.slice(6)); } catch { return false; }
  if (!key.length) return false;
  const signed = text(`${id}.${timestamp}.${rawBody}`);
  const cryptoKey = await crypto.subtle.importKey('raw', key, { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  const expected = new Uint8Array(await crypto.subtle.sign('HMAC', cryptoKey, signed));
  for (const token of signatures.trim().split(/\s+/)) {
    const comma = token.indexOf(',');
    if (comma < 0 || token.slice(0, comma) !== 'v1') continue;
    try { if (bytesEq(expected, b64ToBytes(token.slice(comma + 1)))) return true; } catch {}
  }
  return false;
}

async function polarApi(path, method, env, body) {
  const headers = { Authorization: `Bearer ${env.POLAR_ACCESS_TOKEN}`, 'Polar-Version': POLAR_VERSION };
  if (body) headers['Content-Type'] = 'application/json';
  const r = await fetch(`${POLAR_API}${path}`, { method, headers, body: body ? JSON.stringify(body) : undefined });
  const data = await r.json().catch(() => ({}));
  return { response: r, data };
}

function isPremiumPayment(data, env, eventType) {
  const expectedCents = positiveInt(env.POLAR_PREMIUM_CENTS, DEFAULT_POLAR_PREMIUM_CENTS);
  const amount = Number(data?.total_amount);
  if (!data || String(data.currency || '').toLowerCase() !== 'usd' || !Number.isFinite(amount) || amount < expectedCents) return false;
  const ids = [data.product_id, data.product?.id, ...(Array.isArray(data.products) ? data.products.map(p => typeof p === 'string' ? p : p?.id) : [])].filter(Boolean);
  if (!env.POLAR_PRODUCT_ID || !ids.includes(env.POLAR_PRODUCT_ID)) return false;
  if (eventType === 'order.paid') return data.status === 'paid' && data.paid !== false;
  if (eventType === 'checkout.updated') return data.status === 'succeeded';
  return false;
}

async function deterministicPolarKey(checkoutId, env) {
  const key = await crypto.subtle.importKey('raw', text(env.PEPPER), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  const bytes = new Uint8Array(await crypto.subtle.sign('HMAC', key, text(`titanflow-polar-premium-v1\n${checkoutId}`)));
  const alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
  const chars = [...bytes.slice(0, 12)].map(x => alphabet[x % alphabet.length]).join('');
  return 'TITAN-' + chars.match(/.{1,4}/g).join('-');
}

async function issuePolarPremium(checkoutId, orderId, paidAt, env) {
  const existing = await getPolarCheckout(env, checkoutId);
  if (existing?.key && existing?.expires_at) return existing;

  const key = await deterministicPolarKey(checkoutId, env);
  const paidMs = Date.parse(paidAt || '');
  const issuedMs = Number.isFinite(paidMs) && paidMs <= Date.now() + 300000 && paidMs > Date.now() - 6 * 86400000 ? paidMs : Date.now();
  const createdAt = new Date(issuedMs).toISOString();
  const expiresAt = new Date(issuedMs + 7 * 86400000).toISOString();
  const digest = await digestFor(key, env);

  await insertLicense(env, digest, {
    status: 'active',
    hwid_hash: null,
    expires_at: expiresAt,
    created_at: createdAt,
    source: 'polar',
    code: env.ADMIN_SHOW_CODE !== 'off' ? key : null
  });

  return insertPolarCheckoutIdempotent(env, {
    checkout_id: checkoutId,
    order_id: orderId || null,
    license_digest: digest,
    key,
    expires_at: expiresAt,
    created_at: createdAt,
    product_id: env.POLAR_PRODUCT_ID
  });
}

async function requireAdminAuth(request, env, ip, isHtml) {
  if (!await checkRateLimit(env, 'admin', ip, 120, 60)) {
    return isHtml ? new Response('Demasiados intentos', { status: 429 }) : json({ error: 'rate_limited' }, 429);
  }
  if (auth(request, env)) return null;
  if (!await checkRateLimit(env, 'admin-auth-fail', ip, 10, 900)) {
    return isHtml ? new Response('Demasiados intentos fallidos', { status: 429 }) : json({ error: 'rate_limited' }, 429);
  }
  return isHtml
    ? new Response('Autenticación requerida', { status: 401, headers: { 'WWW-Authenticate': 'Basic realm="TitanFlow Admin"' } })
    : json({ error: 'unauthorized' }, 401);
}

/* ---------- Router ---------- */

export default {
  async fetch(request, env) {
    if (request.method === 'OPTIONS') return new Response('', { headers: cors });
    const url = new URL(request.url);
    const ip = request.headers.get('CF-Connecting-IP') || 'unknown';

    if (url.pathname === '/health') {
      return json({
        ok: true,
        service: 'titanflow-license',
        storage: env.DB ? 'd1' : 'unconfigured',
        polar: Boolean(env.POLAR_ACCESS_TOKEN && env.POLAR_WEBHOOK_SECRET && env.POLAR_PRODUCT_ID)
      });
    }

    if ((url.pathname === '/' || url.pathname === '/get-key' || url.pathname === '/index.html') && request.method === 'GET') {
      return new Response(storefrontPage(), { headers: htmlHeaders });
    }

    if (url.pathname === '/version' && request.method === 'GET') {
      if (!env.APP_LATEST_VERSION) return json({ error: 'not_found' }, 404);
      return json({ version: String(env.APP_LATEST_VERSION), url: env.APP_DOWNLOAD_URL || null });
    }

    if (!env.DB) {
      return json({ ok: false, valid: false, status: 'error', error: 'server_not_configured' }, 503);
    }

    /* --- Verificación de licencia (cliente de escritorio) --- */
    if (url.pathname === '/api/license/verify' && request.method === 'POST') {
      if (!env.PEPPER) return json({ valid: false, status: 'error', error: 'server_not_configured' }, 503);
      if (!await checkRateLimit(env, 'verify', ip, 60, 60)) {
        return json({ valid: false, status: 'rate_limited', error: 'rate_limited' }, 429);
      }
      let b; try { b = await request.json(); } catch { return json({ valid: false, status: 'invalid' }, 400); }
      if (!b || typeof b !== 'object' || Array.isArray(b)) return json({ valid: false, status: 'invalid' }, 400);
      const key = String(b.key || '').trim(), hwid = String(b.hwid || '').trim();
      if (!key || !hwid) return json({ valid: false, status: 'invalid', expires_at: null });
      const digest = await digestFor(key, env);
      let l = await getLicenseByDigest(env, digest);
      if (!l) return json({ valid: false, status: 'invalid', expires_at: null });
      if (l.status !== 'active') return json({ valid: false, status: 'invalid', expires_at: l.expires_at || null });
      if (l.expires_at && Date.parse(l.expires_at) <= Date.now()) return json({ valid: false, status: 'expired', expires_at: l.expires_at });
      const h = await sha(`${env.PEPPER}\n${hwid}`);
      if (l.hwid_hash && l.hwid_hash !== h) return json({ valid: false, status: 'hwid_invalid', expires_at: l.expires_at || null });
      if (!l.hwid_hash) {
        const bound = await bindLicenseHwidAtomic(env, digest, h);
        if (!bound) {
          l = await getLicenseByDigest(env, digest);
          if (!l || l.status !== 'active') return json({ valid: false, status: 'invalid', expires_at: l?.expires_at || null });
          if (l.hwid_hash !== h) return json({ valid: false, status: 'hwid_invalid', expires_at: l.expires_at || null });
        }
      }
      return json({ valid: true, status: 'valid', hwid, expires_at: l.expires_at || null });
    }

    /* --- LootLabs: checkpoint gratuito 12 h --- */
    if ((url.pathname === '/api/checkpoint/lootlabs' || url.pathname === '/api/start-checkpoint') && request.method === 'GET') {
      if (url.pathname === '/api/start-checkpoint' && (url.searchParams.get('provider') || 'lootlabs') !== 'lootlabs') {
        return json({ ok: false, error: 'only_lootlabs_enabled' }, 400);
      }
      if (!await checkRateLimit(env, 'checkpoint', ip, 20, 3600)) return redirectToKey(env, request, { error: 'rate-limited' });
      const id = crypto.randomUUID();
      await createLootlabsSession(env, { id, ip, nowMs: Date.now(), ttlSec: 1800 });
      return new Response(null, {
        status: 302,
        headers: {
          Location: lootUrl(id),
          'Set-Cookie': `tf_session=${encodeURIComponent(id)}; Path=/; Max-Age=1800; HttpOnly; SameSite=Lax; Secure`
        }
      });
    }

    if (url.pathname === '/api/lootlabs/postback' && (request.method === 'GET' || request.method === 'POST')) {
      if (!env.LOOTLABS_POSTBACK_SECRET) return json({ ok: false, error: 'server_not_configured' }, 503);
      const params = new URLSearchParams(url.searchParams);
      if (request.method === 'POST') {
        const raw = await request.text();
        const ct = (request.headers.get('Content-Type') || '').toLowerCase();
        if (ct.includes('application/json')) {
          try {
            const obj = JSON.parse(raw);
            if (obj && typeof obj === 'object' && !Array.isArray(obj)) {
              for (const [k, v] of Object.entries(obj)) if (v != null && !params.has(k)) params.set(k, String(v));
            }
          } catch {}
        } else {
          for (const [k, v] of new URLSearchParams(raw).entries()) if (!params.has(k)) params.set(k, v);
        }
      }
      const token = params.get('secret') || params.get('token') || request.headers.get('X-Postback-Secret') || '';
      if (!safeEq(token, env.LOOTLABS_POSTBACK_SECRET)) return json({ ok: false, error: 'unauthorized' }, 403);

      const nowMs = Date.now();
      const candidates = [params.get('click_id'), params.get('data'), params.get('puid'), params.get('unique_id')].filter(Boolean);
      let id = '', session = null;
      for (const candidate of candidates) {
        const found = await findLootlabsSession(env, candidate, nowMs);
        if (found && found.provider === 'lootlabs') { id = candidate; session = found; break; }
      }
      if (!session || session.provider !== 'lootlabs' || session.used) return json({ ok: false, error: 'postback_invalid' }, 400);
      const marked = await markLootlabsSessionVerified(env, {
        id,
        postbackAt: new Date().toISOString(),
        uniqueId: params.get('unique_id') || null,
        clickId: params.get('click_id') || id,
        nowMs
      });
      if (!marked) return json({ ok: false, error: 'postback_invalid' }, 400);
      return json({ ok: true });
    }

    if (url.pathname === '/api/callback' && request.method === 'GET') {
      const provider = (url.searchParams.get('provider') || 'lootlabs').toLowerCase();
      if (provider !== 'lootlabs') return redirectToKey(env, request, { error: 'not-verified' });
      const nowMs = Date.now();
      const candidates = [
        cookieValue(request, 'tf_session'),
        url.searchParams.get('data'),
        url.searchParams.get('puid'),
        url.searchParams.get('click_id'),
        url.searchParams.get('unique_id')
      ].filter(Boolean);
      let id = '', session = null;
      for (const candidate of candidates) {
        const found = await findLootlabsSession(env, candidate, nowMs);
        if (found) { id = candidate; session = found; break; }
      }
      if (!session) {
        session = await findPendingLootlabsSessionByIp(env, ip, nowMs);
        if (session) id = session.id;
      }
      if (!session || session.used) return redirectToKey(env, request, { error: 'session-expired' });
      if (!session.verified) return redirectToKey(env, request, { error: 'postback-missing' });
      const issued = await issueFromSession(id, session, env);
      return issued
        ? redirectToKey(env, request, { key: issued.key, expires: issued.expires_at })
        : redirectToKey(env, request, { error: 'session-expired' });
    }

    /* --- Polar Premium ($2.00 USD / 7 días) --- */
    if (url.pathname === '/api/polar/create-checkout' && request.method === 'POST') {
      if (!env.POLAR_ACCESS_TOKEN || !env.POLAR_PRODUCT_ID) return json({ ok: false, error: 'polar_not_configured' }, 503);
      if (!await checkRateLimit(env, 'polar-create', ip, 20, 3600)) return json({ ok: false, error: 'rate_limited' }, 429);
      const successUrl = `${frontend(env, request, '/get-key')}?checkout_id={CHECKOUT_ID}`;
      let result;
      try {
        result = await polarApi('/v1/checkouts/', 'POST', env, {
          products: [env.POLAR_PRODUCT_ID],
          success_url: successUrl,
          metadata: { titanflow: 'premium-v1' },
          locale: 'es'
        });
      } catch { return json({ ok: false, error: 'polar_unavailable' }, 502); }
      const checkoutUrl = result.data?.url;
      let validHost = false;
      try { const host = new URL(checkoutUrl).hostname; validHost = host === 'polar.sh' || host.endsWith('.polar.sh'); } catch {}
      if (!result.response.ok || !checkoutUrl || !validHost || !result.data?.id) return json({ ok: false, error: 'polar_checkout_failed' }, 502);
      return json({ ok: true, url: checkoutUrl, checkout_id: result.data.id });
    }

    if (url.pathname === '/api/polar/webhook' && request.method === 'POST') {
      if (!env.POLAR_WEBHOOK_SECRET || !env.POLAR_PRODUCT_ID || !env.PEPPER) return json({ ok: false, error: 'polar_not_configured' }, 503);
      const length = Number(request.headers.get('Content-Length') || 0);
      if (length > 262144) return json({ ok: false, error: 'payload_too_large' }, 413);
      const rawBody = await request.text();
      if (rawBody.length > 262144) return json({ ok: false, error: 'payload_too_large' }, 413);
      if (!await verifyPolarSignature(request, rawBody, env.POLAR_WEBHOOK_SECRET)) return json({ ok: false, error: 'invalid_signature' }, 403);
      let event;
      try { event = JSON.parse(rawBody); } catch { return json({ ok: false, error: 'invalid_payload' }, 400); }
      const eventId = request.headers.get('webhook-id');
      const claimStatus = await claimPolarEvent(env, eventId, Date.now());
      if (claimStatus === 'processed' || claimStatus === 'ignored') return json({ ok: true, duplicate: true });
      if (claimStatus !== 'claimed') return json({ ok: false, error: 'issuance_in_progress' }, 409);

      try {
        const type = event?.type;
        const data = event?.data;
        if (type !== 'order.paid' && type !== 'checkout.updated') {
          await finishPolarEvent(env, eventId, 'ignored');
          return json({ ok: true, ignored: true });
        }
        if (!isPremiumPayment(data, env, type)) {
          await finishPolarEvent(env, eventId, 'ignored');
          return json({ ok: true, ignored: true });
        }
        const checkoutId = type === 'checkout.updated' ? data.id : data.checkout_id;
        const orderId = type === 'order.paid' ? data.id : null;
        if (!checkoutId) {
          await finishPolarEvent(env, eventId, 'ignored');
          return json({ ok: true, ignored: true });
        }
        const paidAt = type === 'order.paid' ? (data.paid_at || event.timestamp || data.created_at) : (event.timestamp || data.modified_at);
        const issued = await issuePolarPremium(checkoutId, orderId, paidAt, env);
        if (!issued) {
          await releasePolarEvent(env, eventId);
          return json({ ok: false, error: 'issuance_in_progress' }, 409);
        }
        await finishPolarEvent(env, eventId, 'processed');
        return json({ ok: true, processed: true });
      } catch (err) {
        await releasePolarEvent(env, eventId);
        throw err;
      }
    }

    if (url.pathname === '/api/polar/claim' && request.method === 'GET') {
      if (!env.POLAR_ACCESS_TOKEN || !env.POLAR_PRODUCT_ID || !env.PEPPER) return json({ ok: false, error: 'polar_not_configured' }, 503);
      if (!await checkRateLimit(env, 'polar-claim', ip, 30, 60)) return json({ ok: false, error: 'rate_limited' }, 429);
      const checkoutId = String(url.searchParams.get('checkout_id') || url.searchParams.get('polar_checkout_id') || '').trim();
      if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(checkoutId)) return json({ ok: false, error: 'checkout_id_invalid' }, 400);
      let record = await getPolarCheckout(env, checkoutId);
      if (!record?.key) {
        let result;
        try { result = await polarApi(`/v1/checkouts/${encodeURIComponent(checkoutId)}`, 'GET', env); }
        catch { return json({ ok: false, error: 'polar_unavailable' }, 502); }
        if (!result.response.ok) return json({ ok: false, error: result.response.status === 404 ? 'checkout_not_found' : 'polar_checkout_lookup_failed' }, result.response.status === 404 ? 404 : 502);
        if (!isPremiumPayment(result.data, env, 'checkout.updated')) return json({ ok: true, pending: true }, 202);
        record = await issuePolarPremium(checkoutId, null, result.data.modified_at || result.data.created_at, env);
        if (!record) return json({ ok: true, pending: true }, 202);
      }
      if (Date.parse(record.expires_at) <= Date.now()) return json({ ok: false, error: 'key_expired' }, 410);
      return json({ ok: true, key: record.key, expires_at: record.expires_at });
    }

    /* --- Panel --- */
    if (url.pathname === '/admin' || url.pathname === '/admin/') {
      const denied = await requireAdminAuth(request, env, ip, true);
      if (denied) return denied;
      return new Response(adminPage(baseOrigin(env, request)), { headers: { ...htmlHeaders, 'X-Robots-Tag': 'noindex' } });
    }

    if (url.pathname === '/admin/licenses' && request.method === 'GET') {
      const denied = await requireAdminAuth(request, env, ip, false);
      if (denied) return denied;
      return json(await listLicenses(env, 500));
    }

    if (url.pathname === '/admin/license/create' && request.method === 'POST') {
      const denied = await requireAdminAuth(request, env, ip, false);
      if (denied) return denied;
      if (!sameOrigin(request)) return json({ error: 'forbidden_origin' }, 403);
      if (!env.PEPPER) return json({ error: 'server_not_configured' }, 503);
      const b = await parseBody(request);
      const hours = Math.max(1, Math.min(24 * 30, Number(b.hours) || 24));
      const key = newKey(), digest = await digestFor(key, env);
      const createdAt = new Date().toISOString();
      const expires = new Date(Date.now() + hours * 3600000).toISOString();
      const record = { status: 'active', hwid_hash: null, expires_at: expires, created_at: createdAt, source: 'admin' };
      /* El código legible se guarda solo para las keys manuales, para poder recuperarlo desde /admin. */
      if (env.ADMIN_SHOW_CODE !== 'off') record.code = key;
      await insertLicense(env, digest, record);
      return json({ key, expires_at: expires, hash: digest });
    }

    if (url.pathname === '/admin/license/action' && request.method === 'POST') {
      const denied = await requireAdminAuth(request, env, ip, false);
      if (denied) return denied;
      if (!sameOrigin(request)) return json({ error: 'forbidden_origin' }, 403);
      const b = await parseBody(request);
      const digest = String(b.hash || ''), action = String(b.action || '');
      const l = await getLicenseByDigest(env, digest);
      if (!l) return json({ error: 'not_found' }, 404);
      if (action === 'delete') {
        await deleteLicense(env, digest);
        return json({ ok: true });
      }
      let nextStatus = l.status;
      let nextHwid = l.hwid_hash;
      if (action === 'release') nextHwid = null;
      else if (action === 'revoke') nextStatus = 'revoked';
      else if (action === 'reactivate') {
        if (l.expires_at && Date.parse(l.expires_at) <= Date.now()) return json({ error: 'license_expired' }, 400);
        nextStatus = 'active';
      }
      else return json({ error: 'invalid_action' }, 400);
      await updateLicense(env, digest, { status: nextStatus, hwid_hash: nextHwid });
      return json({ ok: true });
    }

    return json({ error: 'not_found' }, 404);
  }
};
