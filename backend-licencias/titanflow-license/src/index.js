/**
 * TitanFlow · titanflow-license
 * Worker de licencias: verificación, LootLabs (12 h), Polar ($2.00 USD / 7 días) y panel /admin.
 *
 * Secretos esperados: PEPPER, ADMIN_USER, ADMIN_PASSWORD, POLAR_ACCESS_TOKEN, POLAR_WEBHOOK_SECRET, POLAR_PRODUCT_ID
 * Variable pública:  PUBLIC_BASE_URL (URL del frontend)
 */

const cors = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Headers': 'Content-Type, Authorization',
  'Access-Control-Allow-Methods': 'GET, POST, OPTIONS'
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

function ttl(expiresAt) { return expiresAt ? Math.max(60, Math.ceil((Date.parse(expiresAt) - Date.now()) / 1000)) : undefined; }
function frontend(env, path) { return new URL(path, env.PUBLIC_BASE_URL || 'https://titanflow-site.titanflow-license-260.workers.dev').toString(); }
function cookieValue(request, name) {
  const m = (request.headers.get('Cookie') || '').match(new RegExp('(?:^|;\\s*)' + name + '=([^;]+)'));
  if (!m) return '';
  try { return decodeURIComponent(m[1]); } catch { return ''; }
}

async function digestFor(key, env) { return sha(`${env.PEPPER}\n${key.trim().toUpperCase()}`); }
async function getLicense(key, env) { const digest = await digestFor(key, env); return [digest, await env.KEYS_KV.get(`license:${digest}`, 'json')]; }
async function putLicense(digest, value, env) { const opts = {}; const seconds = ttl(value.expires_at); if (seconds) opts.expirationTtl = seconds; await env.KEYS_KV.put(`license:${digest}`, JSON.stringify(value), opts); }
function redirectToKey(env, params) { return Response.redirect(`${frontend(env, '/get-key')}?${new URLSearchParams(params)}`, 303); }

/* Límite aproximado por IP (KV no es atómico: sirve como freno antiabuso, no como cuota exacta). */
async function rateLimit(env, bucket, ip, limit, windowSec) {
  const k = `rl:${bucket}:${ip}`;
  const current = Number(await env.KEYS_KV.get(k) || 0);
  if (current >= limit) return false;
  await env.KEYS_KV.put(k, String(current + 1), { expirationTtl: windowSec });
  return true;
}

function lootUrl(sessionId) {
  /* LootLabs usa puid como click_id de postback. `data` está reservado para un destino cifrado y no debe recibir nuestro ID de sesión. */
  return `https://loot-link.com/s?IjGWY52q&puid=${encodeURIComponent(sessionId)}`;
}

async function issueFromSession(id, session, env) {
  if (!env.PEPPER || !session || session.used || !session.verified) return null;
  const lockKey = `session:lock:${id}`;
  if (await env.KEYS_KV.get(lockKey)) return null;
  await env.KEYS_KV.put(lockKey, '1', { expirationTtl: 30 });
  try {
    const fresh = await env.KEYS_KV.get(`session:${id}`, 'json');
    if (!fresh || fresh.used || !fresh.verified) return null;
    const key = newKey();
    const digest = await digestFor(key, env);
    /* Acceso gratuito LootLabs: 12 horas. */
    const expires = new Date(Date.now() + 12 * 3600 * 1000).toISOString();
    await putLicense(digest, { status: 'active', hwid_hash: null, expires_at: expires, created_at: new Date().toISOString(), source: fresh.provider || 'lootlabs' }, env);
    fresh.used = true;
    fresh.issued_at = new Date().toISOString();
    await env.KEYS_KV.put(`session:${id}`, JSON.stringify(fresh), { expirationTtl: 86400 });
    if (fresh.ip) {
      const pendingId = await env.KEYS_KV.get(`pending:lootlabs:${fresh.ip}`);
      if (pendingId === id) await env.KEYS_KV.delete(`pending:lootlabs:${fresh.ip}`);
    }
    return { key, expires_at: expires };
  } finally {
    await env.KEYS_KV.delete(lockKey);
  }
}

/* ---------- Polar checkout, webhooks y licencias Premium ---------- */

const POLAR_API = 'https://api.polar.sh';
const POLAR_VERSION = '2026-10';
const POLAR_PREMIUM_CENTS = 200;

function b64ToBytes(value) {
  const normalized = value.replace(/-/g, '+').replace(/_/g, '/');
  const padded = normalized + '='.repeat((4 - normalized.length % 4) % 4);
  const binary = atob(padded);
  return Uint8Array.from(binary, c => c.charCodeAt(0));
}
function bytesToB64(bytes) { return btoa(String.fromCharCode(...new Uint8Array(bytes))); }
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
  if (!data || String(data.currency || '').toLowerCase() !== 'usd' || Number(data.total_amount) !== POLAR_PREMIUM_CENTS) return false;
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
  const recordKey = `polar:checkout:${checkoutId}`;
  const existing = await env.KEYS_KV.get(recordKey, 'json');
  if (existing?.key && existing?.expires_at) return existing;
  const lockKey = `polar:lock:${checkoutId}`;
  if (await env.KEYS_KV.get(lockKey)) return null;
  await env.KEYS_KV.put(lockKey, '1', { expirationTtl: 120 });
  try {
    const raced = await env.KEYS_KV.get(recordKey, 'json');
    if (raced?.key && raced?.expires_at) return raced;
    const key = await deterministicPolarKey(checkoutId, env);
    const paidMs = Date.parse(paidAt || '');
    const issuedMs = Number.isFinite(paidMs) && paidMs <= Date.now() + 300000 && paidMs > Date.now() - 6 * 86400000 ? paidMs : Date.now();
    const createdAt = new Date(issuedMs).toISOString();
    const expiresAt = new Date(issuedMs + 7 * 86400000).toISOString();
    const digest = await digestFor(key, env);
    await putLicense(digest, { status: 'active', hwid_hash: null, expires_at: expiresAt, created_at: createdAt, source: 'polar' }, env);
    const record = { key, expires_at: expiresAt, created_at: createdAt, checkout_id: checkoutId, order_id: orderId || null, product_id: env.POLAR_PRODUCT_ID };
    await env.KEYS_KV.put(recordKey, JSON.stringify(record), { expirationTtl: 60 * 60 * 24 * 30 });
    if (orderId) await env.KEYS_KV.put(`polar:order:${orderId}`, checkoutId, { expirationTtl: 60 * 60 * 24 * 30 });
    return record;
  } finally {
    await env.KEYS_KV.delete(lockKey);
  }
}

/* ---------- Panel /admin ---------- */

function adminPage(env) {
  const site = env.PUBLIC_BASE_URL || 'https://titanflow-site.titanflow-license-260.workers.dev';
  return `<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex"><title>TitanFlow · Admin</title><style>
body{font:15px/1.5 system-ui;max-width:1180px;margin:36px auto;padding:0 18px;background:#f5f5f0;color:#0d0a0c}
h1{font-family:Georgia,serif;font-weight:400;font-size:34px;margin:6px 0 18px}
input,select,button{padding:9px 12px;margin:3px;border:1px solid #bbb;border-radius:5px;font:inherit;background:#fff}
button{background:#0d0a0c;color:#fff;cursor:pointer}
button.ghost{background:#fff;color:#0d0a0c;border-color:#c9c6bb}
button.danger{border-color:#b58b43;color:#7a1d1d;background:#fff}
table{border-collapse:collapse;width:100%;background:#fff;margin-top:20px}
td,th{border:1px solid #d8d8d0;padding:9px;text-align:left;vertical-align:middle}
th{background:#faf9f4;font-size:12px;letter-spacing:.06em;text-transform:uppercase}
code{font:600 13px ui-monospace,monospace}
.created{display:none;background:#fffdf1;border:2px solid #b58b43;border-radius:8px;padding:18px;margin:20px 0}
.created code{display:block;font:700 22px ui-monospace,monospace;letter-spacing:1px;margin:10px 0;word-break:break-all}
.muted{color:#6d6a62}.stats{color:#6d6a62;font-size:13px;margin-top:8px}
</style></head><body>
<p class="muted">TITANFLOW / ADMIN</p>
<h1>Licencias</h1>
<form id="create"><select name="duration"><option value="12" selected>12 horas</option><option value="24">24 horas</option><option value="168">7 días</option></select><button>Generar key manual</button> <button type="button" class="ghost" id="reload">Actualizar</button></form>
<section id="created" class="created"><strong>Key generada</strong><code id="newkey"></code><button id="copy" type="button">Copiar</button> <a id="open" target="_blank" rel="noopener">Abrir /get-key</a><p class="muted" id="status"></p></section>
<p id="msg" class="muted"></p>
<table><thead><tr><th>Key</th><th>Hash</th><th>Estado</th><th>HWID</th><th>Origen</th><th>Expira</th><th>Acciones</th></tr></thead><tbody id="rows"></tbody></table>
<p class="stats" id="stats"></p>
<script>
var SITE = ${JSON.stringify(site)};
var rows = document.getElementById('rows'), msg = document.getElementById('msg'), box = document.getElementById('created'),
    keyEl = document.getElementById('newkey'), statusEl = document.getElementById('status'), openLink = document.getElementById('open'),
    statsEl = document.getElementById('stats');
function esc(v){ return String(v == null ? '' : v).replace(/[&<>"']/g, function(c){ return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]; }); }
function fmt(d){ return d ? new Date(d).toLocaleString('es-AR') : 'Nunca'; }
function post(url, body){ return fetch(url, { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body) }); }
/* KV.list tarda unos segundos en propagar: las keys recién creadas se muestran al instante y luego se fusionan con el listado. */
var pending = [];
function rowHtml(x){
  return '<tr><td><code>' + esc(x.code || '—') + '</code>' + (x.code ? ' <button class="ghost" data-copy="' + esc(x.code) + '">Copiar</button>' : '') + '</td>' +
      '<td><code>' + esc(String(x.hash).slice(0,10)) + '…</code></td>' +
      '<td>' + esc(x.status) + '</td>' +
      '<td><code>' + esc((x.hwid_hash || '').slice(0,10) || '—') + '</code></td>' +
      '<td>' + esc(x.source || '—') + '</td>' +
      '<td>' + esc(fmt(x.expires_at)) + '</td>' +
      '<td><button class="ghost" data-h="' + esc(x.hash) + '" data-a="revoke">Revocar</button>' +
      '<button class="ghost" data-h="' + esc(x.hash) + '" data-a="reactivate">Reactivar</button>' +
      '<button class="ghost" data-h="' + esc(x.hash) + '" data-a="release">Liberar HWID</button>' +
      '<button class="danger" data-h="' + esc(x.hash) + '" data-a="delete">Borrar</button></td></tr>';
}
function render(a){
  var all = pending.concat(a);
  msg.textContent = all.length ? '' : 'Todavía no hay licencias.';
  statsEl.textContent = all.length ? ('Total: ' + all.length + ' · Activas: ' + all.filter(function(x){return x.status==='active';}).length) : '';
  rows.innerHTML = all.map(rowHtml).join('');
}
async function load(){
  var r = await fetch('/admin/licenses', { headers:{'Accept':'application/json'} });
  if (!r.ok) { msg.textContent = 'No se pudo cargar la tabla.'; return; }
  var a = await r.json();
  pending = pending.filter(function(p){ return !a.some(function(x){ return x.hash === p.hash; }); });
  render(a);
}
rows.addEventListener('click', async function(e){
  var b = e.target.closest('button'); if (!b) return;
  if (b.dataset.copy) { await navigator.clipboard.writeText(b.dataset.copy); b.textContent = 'Copiada'; return; }
  if (!b.dataset.a) return;
  if (b.dataset.a === 'delete' && !confirm('¿Borrar esta licencia definitivamente?')) return;
  b.disabled = true;
  var r = await post('/admin/license/action', { hash: b.dataset.h, action: b.dataset.a });
  if (!r.ok) { var d = await r.json().catch(function(){ return {}; }); msg.textContent = d.error || 'Error'; }
  load();
});
document.getElementById('create').onsubmit = async function(e){
  e.preventDefault();
  var r = await post('/admin/license/create', { hours: Number(new FormData(e.target).get('duration')) });
  var d = await r.json();
  if (r.ok) {
    keyEl.textContent = d.key;
    openLink.href = SITE + '/get-key?key=' + encodeURIComponent(d.key);
    box.style.display = 'block';
    statusEl.textContent = 'Vence ' + fmt(d.expires_at);
    pending.unshift({ hash: d.hash, code: d.key, status: 'active', hwid_hash: null, source: 'admin', expires_at: d.expires_at });
    load();
  } else { msg.textContent = d.error || 'Error'; }
};
document.getElementById('copy').onclick = async function(){
  await navigator.clipboard.writeText(keyEl.textContent);
  statusEl.textContent = 'Copiada.';
};
document.getElementById('reload').onclick = load;
load();
</script></body></html>`;
}

/* ---------- Router ---------- */

export default {
  async fetch(request, env) {
    if (request.method === 'OPTIONS') return new Response('', { headers: cors });
    const url = new URL(request.url);
    const ip = request.headers.get('CF-Connecting-IP') || 'unknown';

    if (url.pathname === '/health') return json({ ok: true, service: 'titanflow-license', polar: Boolean(env.POLAR_ACCESS_TOKEN && env.POLAR_WEBHOOK_SECRET && env.POLAR_PRODUCT_ID) });

    /* --- Verificación de licencia (cliente de escritorio) --- */
    if (url.pathname === '/api/license/verify' && request.method === 'POST') {
      if (!env.PEPPER) return json({ valid: false, status: 'error', error: 'server_not_configured' }, 503);
      let b; try { b = await request.json(); } catch { return json({ valid: false, status: 'invalid' }, 400); }
      if (!b || typeof b !== 'object' || Array.isArray(b)) return json({ valid: false, status: 'invalid' }, 400);
      const key = String(b.key || '').trim(), hwid = String(b.hwid || '').trim();
      if (!key || !hwid) return json({ valid: false, status: 'invalid', expires_at: null });
      const [digest, l] = await getLicense(key, env);
      if (!l) return json({ valid: false, status: 'invalid', expires_at: null });
      if (l.status !== 'active') return json({ valid: false, status: 'invalid', expires_at: l.expires_at || null });
      if (l.expires_at && Date.parse(l.expires_at) <= Date.now()) return json({ valid: false, status: 'expired', expires_at: l.expires_at });
      const h = await sha(`${env.PEPPER}\n${hwid}`);
      if (l.hwid_hash && l.hwid_hash !== h) return json({ valid: false, status: 'hwid_invalid', expires_at: l.expires_at || null });
      if (!l.hwid_hash) { l.hwid_hash = h; await putLicense(digest, l, env); }
      return json({ valid: true, status: 'valid', hwid, expires_at: l.expires_at || null });
    }

    /* --- LootLabs: checkpoint gratuito 12 h --- */
    if ((url.pathname === '/api/checkpoint/lootlabs' || url.pathname === '/api/start-checkpoint') && request.method === 'GET') {
      if (url.pathname === '/api/start-checkpoint' && (url.searchParams.get('provider') || 'lootlabs') !== 'lootlabs') return json({ ok: false, error: 'only_lootlabs_enabled' }, 400);
      if (!await rateLimit(env, 'checkpoint', ip, 20, 3600)) return redirectToKey(env, { error: 'rate-limited' });
      const id = crypto.randomUUID();
      await env.KEYS_KV.put(`session:${id}`, JSON.stringify({ provider: 'lootlabs', created_at: Date.now(), verified: false, used: false, ip }), { expirationTtl: 1800 });
      await env.KEYS_KV.put(`pending:lootlabs:${ip}`, id, { expirationTtl: 1800 });
      return new Response(null, { status: 302, headers: { Location: lootUrl(id), 'Set-Cookie': `tf_session=${encodeURIComponent(id)}; Path=/; Max-Age=1800; HttpOnly; SameSite=Lax; Secure` } });
    }

    if (url.pathname === '/api/lootlabs/postback' && (request.method === 'GET' || request.method === 'POST')) {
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
      if (env.LOOTLABS_POSTBACK_SECRET) {
        const token = params.get('secret') || params.get('token') || request.headers.get('X-Postback-Secret') || '';
        if (!safeEq(token, env.LOOTLABS_POSTBACK_SECRET)) return json({ ok: false, error: 'unauthorized' }, 403);
      }
      /* LootLabs devuelve el valor de `puid` como `click_id`; `unique_id` es su propio identificador de tarea.
         Se prueban todos los candidatos hasta encontrar la sesión. */
      const candidates = [params.get('click_id'), params.get('data'), params.get('puid'), params.get('unique_id')].filter(Boolean);
      let id = '', session = null;
      for (const candidate of candidates) {
        const found = await env.KEYS_KV.get(`session:${candidate}`, 'json');
        if (found && found.provider === 'lootlabs') { id = candidate; session = found; break; }
      }
      if (!session || session.provider !== 'lootlabs' || session.used) return json({ ok: false, error: 'postback_invalid' }, 400);
      session.verified = true;
      session.postback_at = new Date().toISOString();
      session.postback_unique_id = params.get('unique_id') || null;
      session.postback_click_id = params.get('click_id') || id;
      await env.KEYS_KV.put(`session:${id}`, JSON.stringify(session), { expirationTtl: 1800 });
      return json({ ok: true });
    }

    if (url.pathname === '/api/callback' && request.method === 'GET') {
      const provider = (url.searchParams.get('provider') || 'lootlabs').toLowerCase();
      if (provider !== 'lootlabs') return redirectToKey(env, { error: 'not-verified' });
      const candidates = [cookieValue(request, 'tf_session'), url.searchParams.get('data'), url.searchParams.get('puid'), url.searchParams.get('click_id'), url.searchParams.get('unique_id')].filter(Boolean);
      let id = '', session = null;
      for (const candidate of candidates) {
        const found = await env.KEYS_KV.get(`session:${candidate}`, 'json');
        if (found) { id = candidate; session = found; break; }
      }
      if (!session) {
        const pendingId = await env.KEYS_KV.get(`pending:lootlabs:${ip}`);
        if (pendingId) { session = await env.KEYS_KV.get(`session:${pendingId}`, 'json'); id = pendingId; }
      }
      if (!session || session.used) return redirectToKey(env, { error: 'session-expired' });
      if (!session.verified) return redirectToKey(env, { error: 'postback-missing' });
      const issued = await issueFromSession(id, session, env);
      return issued ? redirectToKey(env, { key: issued.key, expires: issued.expires_at }) : redirectToKey(env, { error: 'session-expired' });
    }

    /* --- Polar Premium ($2.00 USD / 7 días) --- */
    if (url.pathname === '/api/polar/create-checkout' && request.method === 'POST') {
      if (!env.POLAR_ACCESS_TOKEN || !env.POLAR_PRODUCT_ID) return json({ ok: false, error: 'polar_not_configured' }, 503);
      if (!await rateLimit(env, 'polar-create', ip, 20, 3600)) return json({ ok: false, error: 'rate_limited' }, 429);
      const successUrl = `${frontend(env, '/get-key')}?checkout_id={CHECKOUT_ID}`;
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
      const eventKey = `polar:event:${eventId}`;
      if (await env.KEYS_KV.get(eventKey)) return json({ ok: true, duplicate: true });
      const type = event?.type;
      const data = event?.data;
      if (type !== 'order.paid' && type !== 'checkout.updated') {
        await env.KEYS_KV.put(eventKey, 'ignored', { expirationTtl: 60 * 60 * 24 * 30 });
        return json({ ok: true, ignored: true });
      }
      if (!isPremiumPayment(data, env, type)) {
        await env.KEYS_KV.put(eventKey, 'ignored', { expirationTtl: 60 * 60 * 24 * 30 });
        return json({ ok: true, ignored: true });
      }
      const checkoutId = type === 'checkout.updated' ? data.id : data.checkout_id;
      const orderId = type === 'order.paid' ? data.id : null;
      if (!checkoutId) {
        await env.KEYS_KV.put(eventKey, 'ignored', { expirationTtl: 60 * 60 * 24 * 30 });
        return json({ ok: true, ignored: true });
      }
      const paidAt = type === 'order.paid' ? (data.paid_at || event.timestamp || data.created_at) : (event.timestamp || data.modified_at);
      const issued = await issuePolarPremium(checkoutId, orderId, paidAt, env);
      if (!issued) return json({ ok: false, error: 'issuance_in_progress' }, 409);
      await env.KEYS_KV.put(eventKey, 'processed', { expirationTtl: 60 * 60 * 24 * 30 });
      return json({ ok: true, processed: true });
    }

    if (url.pathname === '/api/polar/claim' && request.method === 'GET') {
      if (!env.POLAR_ACCESS_TOKEN || !env.POLAR_PRODUCT_ID || !env.PEPPER) return json({ ok: false, error: 'polar_not_configured' }, 503);
      const checkoutId = String(url.searchParams.get('checkout_id') || url.searchParams.get('polar_checkout_id') || '').trim();
      if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(checkoutId)) return json({ ok: false, error: 'checkout_id_invalid' }, 400);
      let record = await env.KEYS_KV.get(`polar:checkout:${checkoutId}`, 'json');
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
      if (!auth(request, env)) return new Response('Autenticación requerida', { status: 401, headers: { 'WWW-Authenticate': 'Basic realm="TitanFlow Admin"' } });
      return new Response(adminPage(env), { headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store', 'X-Robots-Tag': 'noindex', 'X-Frame-Options': 'DENY', 'X-Content-Type-Options': 'nosniff' } });
    }

    if (url.pathname === '/admin/licenses' && request.method === 'GET') {
      if (!auth(request, env)) return json({ error: 'unauthorized' }, 401);
      const out = [];
      let cursor;
      do {
        const list = await env.KEYS_KV.list({ prefix: 'license:', cursor });
        for (const item of list.keys) {
          const v = await env.KEYS_KV.get(item.name, 'json');
          if (v) out.push({ hash: item.name.slice(8), ...v });
        }
        cursor = list.list_complete ? null : list.cursor;
      } while (cursor && out.length < 500);
      return json(out);
    }

    if (url.pathname === '/admin/license/create' && request.method === 'POST') {
      if (!auth(request, env)) return json({ error: 'unauthorized' }, 401);
      if (!sameOrigin(request)) return json({ error: 'forbidden_origin' }, 403);
      if (!env.PEPPER) return json({ error: 'server_not_configured' }, 503);
      const b = await parseBody(request);
      const hours = Math.max(1, Math.min(24 * 30, Number(b.hours) || 24));
      const key = newKey(), digest = await digestFor(key, env);
      const expires = new Date(Date.now() + hours * 3600000).toISOString();
      const record = { status: 'active', hwid_hash: null, expires_at: expires, created_at: new Date().toISOString(), source: 'admin' };
      /* El código legible se guarda solo para las keys manuales, para poder recuperarlo desde /admin. */
      if (env.ADMIN_SHOW_CODE !== 'off') record.code = key;
      await putLicense(digest, record, env);
      return json({ key, expires_at: expires, hash: digest });
    }

    if (url.pathname === '/admin/license/action' && request.method === 'POST') {
      if (!auth(request, env)) return json({ error: 'unauthorized' }, 401);
      if (!sameOrigin(request)) return json({ error: 'forbidden_origin' }, 403);
      const b = await parseBody(request);
      const digest = String(b.hash || ''), action = String(b.action || '');
      const l = await env.KEYS_KV.get(`license:${digest}`, 'json');
      if (!l) return json({ error: 'not_found' }, 404);
      if (action === 'delete') {
        await env.KEYS_KV.delete(`license:${digest}`);
        return json({ ok: true });
      }
      if (action === 'release') l.hwid_hash = null;
      else if (action === 'revoke') l.status = 'revoked';
      else if (action === 'reactivate') {
        if (l.expires_at && Date.parse(l.expires_at) <= Date.now()) return json({ error: 'license_expired' }, 400);
        l.status = 'active';
      }
      else return json({ error: 'invalid_action' }, 400);
      await putLicense(digest, l, env);
      return json({ ok: true });
    }

    return json({ error: 'not_found' }, 404);
  }
};
