import { existsSync, readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import { fileURLToPath } from 'node:url';
import worker from '../src/index.js';

const __dirname = dirname(fileURLToPath(import.meta.url));
const migrationPath = resolve(__dirname, '../migrations/0001_initial.sql');

function createD1() {
  const sqlite = new DatabaseSync(':memory:');
  if (existsSync(migrationPath)) {
    sqlite.exec(readFileSync(migrationPath, 'utf8'));
  }

  function makeBound(sql, params) {
    return {
      _sql: sql,
      _params: params,
      async first(col) {
        await Promise.resolve();
        const row = sqlite.prepare(sql).get(...params);
        if (!row) return null;
        return col ? row[col] : { ...row };
      },
      async all() {
        await Promise.resolve();
        const results = sqlite.prepare(sql).all(...params).map(r => ({ ...r }));
        return { success: true, results };
      },
      async run() {
        await Promise.resolve();
        const res = sqlite.prepare(sql).run(...params);
        return {
          success: true,
          meta: {
            changes: Number(res.changes),
            last_row_id: Number(res.lastInsertRowid)
          }
        };
      }
    };
  }

  return {
    sqlite,
    prepare(sql) {
      const bound = makeBound(sql, []);
      return {
        ...bound,
        bind(...params) {
          return makeBound(sql, params);
        }
      };
    },
    async exec(sql) {
      await Promise.resolve();
      sqlite.exec(sql);
      return { count: 1, duration: 0 };
    },
    async batch(stmts) {
      await Promise.resolve();
      sqlite.exec('BEGIN IMMEDIATE');
      try {
        const out = [];
        for (const s of stmts) {
          const stmt = sqlite.prepare(s._sql);
          if (/^\s*select\b|\breturning\b/i.test(s._sql)) {
            out.push({ success: true, results: stmt.all(...s._params).map(r => ({ ...r })) });
          } else {
            const res = stmt.run(...s._params);
            out.push({ success: true, meta: { changes: Number(res.changes), last_row_id: Number(res.lastInsertRowid) } });
          }
        }
        sqlite.exec('COMMIT');
        return out;
      } catch (err) {
        sqlite.exec('ROLLBACK');
        throw err;
      }
    }
  };
}

function createStrictKV() {
  const store = new Map();
  return {
    store,
    async get(k, type) {
      const v = store.get(k);
      if (v === undefined) return null;
      return type === 'json' ? JSON.parse(v) : v;
    },
    async put(k, v, opts) {
      if (opts && opts.expirationTtl !== undefined && opts.expirationTtl < 60) {
        throw new Error(`Cloudflare KV requires expirationTtl >= 60, got ${opts.expirationTtl} for key ${k}`);
      }
      store.set(k, String(v));
    },
    async delete(k) {
      store.delete(k);
    },
    async list({ prefix = '' } = {}) {
      return {
        keys: [...store.keys()].filter(k => k.startsWith(prefix)).sort().map(name => ({ name })),
        list_complete: true,
        cursor: null
      };
    }
  };
}

const DB = createD1();
const KV = createStrictKV();
const PRODUCT = '35eee5e8-d2be-4862-b8fd-2eb74e9c4de6';
const SECRET = 'whsec_' + btoa('test-polar-webhook-secret-bytes-32!');
const POSTBACK_SECRET = 'loot-secret-test-999';
const BASE = 'https://titanflow-license.titanflow-license-260.workers.dev';

const env = {
  DB,
  KEYS_KV: KV,
  PEPPER: 'test-pepper',
  ADMIN_USER: 'titanadmin',
  ADMIN_PASSWORD: 'test-pass',
  PUBLIC_BASE_URL: BASE,
  POLAR_ACCESS_TOKEN: 'polar_oat_fake',
  POLAR_WEBHOOK_SECRET: SECRET,
  POLAR_PRODUCT_ID: PRODUCT,
  LOOTLABS_POSTBACK_SECRET: POSTBACK_SECRET
};

const basic = 'Basic ' + btoa('titanadmin:test-pass');
let ipSeq = 1;
const nextIp = () => `203.0.113.${ipSeq++}`;

const req = (path, opts = {}) => {
  const headers = new Headers(opts.headers || {});
  if (!headers.has('CF-Connecting-IP')) headers.set('CF-Connecting-IP', '198.51.100.1');
  return new Request(BASE + path, { ...opts, headers });
};
const call = (path, opts, customEnv = env) => worker.fetch(req(path, opts), customEnv);
const post = (path, body, headers = {}, customEnv = env) =>
  call(path, { method: 'POST', headers: { 'Content-Type': 'application/json', ...headers }, body: JSON.stringify(body) }, customEnv);

let fails = 0;
const check = (name, cond, detail = '') => {
  console.log((cond ? 'PASS  ' : 'FAIL  ') + name + (cond ? '' : '  -> ' + detail));
  if (!cond) fails++;
};

const ok = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });
const realFetch = globalThis.fetch;
let createPayload;
const checkoutFixtures = new Map();

globalThis.fetch = async (url, init = {}) => {
  const u = new URL(String(url));
  if (u.hostname !== 'api.polar.sh') throw Error('unexpected external fetch ' + u.hostname);
  if (u.pathname === '/v1/checkouts/' && init.method === 'POST') {
    createPayload = JSON.parse(init.body);
    return ok({ id: 'f5c9a680-0102-4a1a-a101-8a8a02000001', url: 'https://buy.polar.sh/checkout/test-session', status: 'open' }, 201);
  }
  if (u.pathname.startsWith('/v1/checkouts/') && init.method === 'GET') {
    const id = u.pathname.split('/').pop();
    return checkoutFixtures.has(id) ? ok(checkoutFixtures.get(id)) : ok({ detail: 'not found' }, 404);
  }
  throw Error('unexpected Polar request ' + init.method + ' ' + u.pathname);
};

async function webhook(event, id = 'msg-' + crypto.randomUUID(), tamper = false, ts = Math.floor(Date.now() / 1000), customEnv = env) {
  const body = JSON.stringify(event);
  const key = await crypto.subtle.importKey('raw', Uint8Array.from(atob(SECRET.slice(6)), c => c.charCodeAt(0)), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  const mac = new Uint8Array(await crypto.subtle.sign('HMAC', key, new TextEncoder().encode(`${id}.${ts}.${body}`)));
  const sig = btoa(String.fromCharCode(...mac));
  return call('/api/polar/webhook', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'webhook-id': id, 'webhook-timestamp': String(ts), 'webhook-signature': 'v1,' + (tamper ? 'invalid' : sig) },
    body
  }, customEnv);
}

const checkout = (id, status = 'succeeded', extra = {}) => ({
  id, status, amount: 200, total_amount: 200, currency: 'usd', product_id: PRODUCT, products: [{ id: PRODUCT }], modified_at: new Date().toISOString(), ...extra
});

async function shaHex(str) {
  const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(str));
  return [...new Uint8Array(buf)].map(b => b.toString(16).padStart(2, '0')).join('');
}

try {
  check('migración D1 existe', existsSync(migrationPath), migrationPath);

  // 1. Health & unconfigured DB
  let r = await call('/health');
  let d = await r.json();
  check('health anuncia storage d1 y Polar configurado', r.status === 200 && d.storage === 'd1' && d.polar === true, JSON.stringify(d));

  r = await post('/api/license/verify', { key: 'X', hwid: 'Y' }, {}, { ...env, DB: null });
  check('sin env.DB falla cerrado -> 503', r.status === 503, r.status);

  // 2. Storefront single-origin
  for (const path of ['/', '/get-key', '/index.html']) {
    r = await call(path);
    const html = await r.text();
    check(`storefront ${path} -> 200 HTML same-origin`,
      r.status === 200 &&
      (r.headers.get('content-type') || '').includes('text/html') &&
      html.includes('"/api/checkpoint/lootlabs"') &&
      html.includes('"/api/callback?provider=lootlabs"') &&
      html.includes("'/api/polar/create-checkout'") &&
      html.includes("'/api/polar/claim?checkout_id='") &&
      html.includes("history.replaceState(null, '', '/get-key')"),
      `${path} status=${r.status}`
    );
  }

  // 3. /version endpoint
  r = await call('/version');
  check('/version sin APP_LATEST_VERSION -> 404', r.status === 404, r.status);
  r = await call('/version', {}, { ...env, APP_LATEST_VERSION: '5.15.0', APP_DOWNLOAD_URL: 'https://example.com/TitanSlayer.exe' });
  d = await r.json();
  check('/version con APP_LATEST_VERSION -> 200 JSON', r.status === 200 && d.version === '5.15.0' && d.url === 'https://example.com/TitanSlayer.exe', JSON.stringify(d));

  // 4. Admin auth & CSRF
  r = await call('/admin');
  check('/admin sin auth -> 401', r.status === 401 && r.headers.get('www-authenticate')?.includes('Basic'), r.status);
  r = await call('/admin', { headers: { Authorization: basic } });
  const adminHtml = await r.text();
  check('/admin con auth -> 200', r.status === 200, r.status);
  check('/admin usa dashboard moderno (KPIs, búsqueda, filtros, toast y sin grilla tosca)',
    adminHtml.includes('id="search"') &&
    adminHtml.includes('id="filter-status"') &&
    adminHtml.includes('id="filter-source"') &&
    adminHtml.includes('id="kpi-total"') &&
    adminHtml.includes('id="toast"') &&
    !adminHtml.includes('td,th{border:1px solid'),
    'HTML del dashboard no coincide'
  );

  r = await post('/admin/license/create', { hours: 12 }, { Authorization: basic, 'Sec-Fetch-Site': 'cross-site' });
  check('/admin POST cross-site -> 403', r.status === 403, r.status);
  r = await post('/admin/license/create', { hours: 12 }, { Authorization: basic, Origin: 'https://evil.example' });
  check('/admin POST Origin ajeno -> 403', r.status === 403, r.status);

  // 5. Manual key creation, listing, verify, concurrent HWID race
  r = await post('/admin/license/create', { hours: 12 }, { Authorization: basic });
  d = await r.json();
  check('crear key manual legible', r.status === 200 && /^TITAN(-[A-Z2-9]{4}){3}$/.test(d.key), JSON.stringify(d));
  const manualKey = d.key;

  r = await call('/admin/licenses', { headers: { Authorization: basic } });
  let list = await r.json();
  check('admin lista key manual', list.length === 1 && list[0].code === manualKey, JSON.stringify(list));

  const verify = (key, hwid, ip = '198.51.100.1') => post('/api/license/verify', { key, hwid }, { 'CF-Connecting-IP': ip }).then(async x => ({ s: x.status, d: await x.json() }));
  let v = await verify(manualKey, 'HWID-1');
  check('key manual valida', v.d.valid && v.d.status === 'valid', JSON.stringify(v.d));
  v = await verify(manualKey, 'HWID-2');
  check('HWID distinto rechazado', v.d.status === 'hwid_invalid', JSON.stringify(v.d));

  // Concurrent first-use HWID binding race
  r = await post('/admin/license/create', { hours: 12 }, { Authorization: basic });
  const raceKey = (await r.json()).key;
  const [raceA, raceB] = await Promise.all([
    verify(raceKey, 'HWID-RACE-A', nextIp()),
    verify(raceKey, 'HWID-RACE-B', nextIp())
  ]);
  const raceStatuses = [raceA.d.status, raceB.d.status].sort();
  check('bind HWID concurrente es atómico (1 valid, 1 hwid_invalid)',
    raceStatuses[0] === 'hwid_invalid' && raceStatuses[1] === 'valid',
    JSON.stringify([raceA.d, raceB.d])
  );

  // 6. LootLabs flow, mandatory secret, strict KV check, and concurrent callback race
  r = await call('/api/start-checkpoint?provider=linkvertise');
  check('Linkvertise sigue deshabilitado', r.status === 400, r.status);

  r = await call('/api/lootlabs/postback?click_id=any', {}, { ...env, LOOTLABS_POSTBACK_SECRET: '' });
  check('postback sin LOOTLABS_POSTBACK_SECRET configurado -> 503 fail-closed', r.status === 503, r.status);

  r = await call('/api/checkpoint/lootlabs');
  const loc = r.headers.get('location') || '';
  const cookie = (r.headers.get('set-cookie') || '').split(';')[0];
  check('LootLabs redirige al destino correcto', r.status === 302 && loc.startsWith('https://loot-link.com/s?IjGWY52q'), loc);
  check('cookie tf_session segura', /HttpOnly/.test(r.headers.get('set-cookie')) && /Secure/.test(r.headers.get('set-cookie')) && /SameSite=Lax/.test(r.headers.get('set-cookie')));
  const lootParams = new URL(loc).searchParams;
  const sid = lootParams.get('puid');
  check('LootLabs usa puid sin data cifrada', Boolean(sid) && !lootParams.has('data'), loc);

  r = await call('/api/lootlabs/postback?unique_id=LL-TEST&click_id=' + sid);
  check('postback sin secreto rechazado -> 403', r.status === 403, r.status);
  r = await call('/api/lootlabs/postback?unique_id=LL-TEST&click_id=' + sid, { headers: { 'X-Postback-Secret': POSTBACK_SECRET } });
  check('postback con header X-Postback-Secret aceptado -> 200', r.status === 200, r.status);

  // Concurrent callback race on the same verified session
  const [cb1, cb2] = await Promise.all([
    call('/api/callback?provider=lootlabs', { headers: { Cookie: cookie } }),
    call('/api/callback?provider=lootlabs', { headers: { Cookie: cookie } })
  ]);
  const cbLocs = [cb1.headers.get('location') || '', cb2.headers.get('location') || ''];
  const cbWithKey = cbLocs.filter(l => l.includes('key=TITAN-'));
  const cbExpired = cbLocs.filter(l => l.includes('error=session-expired'));
  check('callback LootLabs concurrente emite exactamente 1 key (sin error KV TTL < 60)',
    cbWithKey.length === 1 && cbExpired.length === 1 && cbLocs[0].startsWith(BASE + '/get-key'),
    JSON.stringify(cbLocs)
  );
  const freeKey = new URL(cbWithKey[0]).searchParams.get('key');
  v = await verify(freeKey, 'HWID-FREE');
  check('key gratuita válida 12 h', v.d.valid && Math.abs(Date.parse(v.d.expires_at) - Date.now() - 12 * 3600000) < 120000, JSON.stringify(v.d));

  list = await (await call('/admin/licenses', { headers: { Authorization: basic } })).json();
  check('/admin/licenses muestra key legible de LootLabs',
    list.some(x => x.source === 'lootlabs' && x.code === freeKey),
    JSON.stringify(list.filter(x => x.source === 'lootlabs'))
  );

  // 7. Polar checkout, webhook validation, price >= expected, idempotency, claim
  r = await call('/api/polar/create-checkout', { method: 'POST' });
  d = await r.json();
  check('create-checkout devuelve URL buy.polar.sh', r.status === 200 && d.ok && d.url.startsWith('https://buy.polar.sh/'), JSON.stringify(d));
  check('checkout usa product ID y checkout_id placeholder', createPayload.products[0] === PRODUCT && createPayload.success_url === `${BASE}/get-key?checkout_id={CHECKOUT_ID}`, JSON.stringify(createPayload));

  const paidId = '11111111-2222-4333-8444-555555555555';
  const paid = { type: 'checkout.updated', timestamp: new Date().toISOString(), api_version: '2026-10', data: checkout(paidId) };
  r = await webhook(paid, 'msg-invalid', true);
  check('firma inválida -> 403', r.status === 403, r.status);
  r = await webhook(paid, 'msg-expired', false, Math.floor(Date.now() / 1000) - 600);
  check('timestamp viejo -> 403', r.status === 403, r.status);

  r = await webhook(paid, 'msg-checkout-paid');
  d = await r.json();
  check('checkout.updated succeeded procesado', r.status === 200 && d.processed === true, JSON.stringify(d));
  r = await call('/api/polar/claim?checkout_id=' + paidId);
  d = await r.json();
  check('claim devuelve key tras webhook', r.status === 200 && /^TITAN-/.test(d.key || ''), JSON.stringify(d));
  const premiumKey = d.key, expiry = d.expires_at;
  check('Premium dura 7 días', Math.abs(Date.parse(expiry) - Date.now() - 7 * 86400000) < 120000, expiry);
  v = await verify(premiumKey, 'HWID-PREMIUM');
  check('key Premium válida', v.d.valid && v.d.status === 'valid', JSON.stringify(v.d));
  r = await call('/api/polar/claim?checkout_id=' + paidId);
  d = await r.json();
  check('claim repetido entrega la misma key', d.key === premiumKey && d.expires_at === expiry, JSON.stringify(d));
  r = await webhook(paid, 'msg-checkout-paid');
  d = await r.json();
  check('redelivery duplicado es idempotente', r.status === 200 && d.duplicate === true, JSON.stringify(d));

  const order = { type: 'order.paid', timestamp: new Date().toISOString(), api_version: '2026-10', data: { id: 'aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee', checkout_id: paidId, status: 'paid', paid: true, total_amount: 200, currency: 'usd', product_id: PRODUCT, created_at: new Date().toISOString() } };
  r = await webhook(order, 'msg-order-paid');
  d = await r.json();
  check('order.paid del mismo checkout no duplica', r.status === 200 && d.processed === true, JSON.stringify(d));
  r = await call('/admin/licenses', { headers: { Authorization: basic } });
  list = await r.json();
  check('solo una licencia Polar emitida', list.filter(x => x.source === 'polar').length === 1, JSON.stringify(list.filter(x => x.source === 'polar')));
  check('/admin/licenses muestra key legible de Polar',
    list.some(x => x.source === 'polar' && x.code === premiumKey),
    JSON.stringify(list.filter(x => x.source === 'polar'))
  );

  // ADMIN_SHOW_CODE=off hides plaintext codes in storage and /admin/licenses
  const offEnv = { ...env, ADMIN_SHOW_CODE: 'off' };
  const offCreate = await post('/admin/license/create', { hours: 12 }, { Authorization: basic }, offEnv);
  const offDigest = (await offCreate.json()).hash;
  const offList = await (await call('/admin/licenses', { headers: { Authorization: basic } }, offEnv)).json();
  const offRow = offList.find(x => x.hash === offDigest);
  check('ADMIN_SHOW_CODE=off oculta code en creación y listado',
    Boolean(offRow) && offRow.code === null && offList.every(x => x.code === null),
    JSON.stringify(offRow)
  );

  // Tax-inclusive & configurable Polar amount
  const taxId = '11111111-2222-4333-8444-666666666666';
  r = await webhook({ ...paid, data: checkout(taxId, 'succeeded', { total_amount: 242 }) }, 'msg-tax-amount');
  d = await r.json();
  check('Polar con impuestos (242 >= 200) procesado', r.status === 200 && d.processed === true, JSON.stringify(d));

  const badId = '22222222-2222-4333-8444-555555555555';
  r = await webhook({ ...paid, data: checkout(badId, 'succeeded', { total_amount: 199 }) }, 'msg-bad-amount');
  d = await r.json();
  check('monto menor a esperado (199 < 200) ignorado', r.status === 200 && d.ignored === true, JSON.stringify(d));

  const customEnv = { ...env, POLAR_PREMIUM_CENTS: '300' };
  const customBadId = '22222222-2222-4333-8444-777777777777';
  r = await webhook({ ...paid, data: checkout(customBadId, 'succeeded', { total_amount: 250 }) }, 'msg-custom-low', false, Math.floor(Date.now() / 1000), customEnv);
  d = await r.json();
  check('POLAR_PREMIUM_CENTS=300 ignora 250', r.status === 200 && d.ignored === true, JSON.stringify(d));

  const customOkId = '22222222-2222-4333-8444-888888888888';
  r = await webhook({ ...paid, data: checkout(customOkId, 'succeeded', { total_amount: 300 }) }, 'msg-custom-ok', false, Math.floor(Date.now() / 1000), customEnv);
  d = await r.json();
  check('POLAR_PREMIUM_CENTS=300 procesa 300', r.status === 200 && d.processed === true, JSON.stringify(d));

  r = await webhook({ type: 'customer.updated', timestamp: new Date().toISOString(), data: {} }, 'msg-irrelevant');
  d = await r.json();
  check('evento irrelevante confirmado con 200', r.status === 200 && d.ignored === true, JSON.stringify(d));

  const fallbackId = '33333333-2222-4333-8444-555555555555';
  checkoutFixtures.set(fallbackId, checkout(fallbackId));
  r = await call('/api/polar/claim?checkout_id=' + fallbackId);
  d = await r.json();
  check('claim consulta Polar y emite si pagado', r.status === 200 && /^TITAN-/.test(d.key || ''), JSON.stringify(d));

  const pendingId = '44444444-2222-4333-8444-555555555555';
  checkoutFixtures.set(pendingId, checkout(pendingId, 'open'));
  r = await call('/api/polar/claim?checkout_id=' + pendingId);
  d = await r.json();
  check('claim sin pago queda pending', r.status === 202 && d.pending === true, JSON.stringify(d));
  r = await call('/api/polar/claim?checkout_id=no-uuid');
  check('claim valida checkout id', r.status === 400, r.status);

  // 8. Legacy KV read-through migration + dual-delete (no resurrection)
  const legacyKey = 'TITAN-LEGC-KV01-MIGR';
  const legacyDigest = await shaHex(`${env.PEPPER}\n${legacyKey}`);
  const legacyExpires = new Date(Date.now() + 24 * 3600000).toISOString();
  await KV.put(`license:${legacyDigest}`, JSON.stringify({
    status: 'active', hwid_hash: null, expires_at: legacyExpires, created_at: new Date().toISOString(), source: 'lootlabs'
  }), { expirationTtl: 86400 });

  v = await verify(legacyKey, 'HWID-LEGACY', nextIp());
  check('legacy KV key verifica y migra a D1', v.d.valid && v.d.status === 'valid', JSON.stringify(v.d));
  r = await call('/admin/licenses', { headers: { Authorization: basic } });
  list = await r.json();
  check('legacy KV key migrada aparece en /admin/licenses', list.some(x => x.hash === legacyDigest), JSON.stringify(list.map(x => x.hash)));

  r = await post('/admin/license/action', { hash: legacyDigest, action: 'delete' }, { Authorization: basic });
  check('borrar key migrada devuelve 200', r.status === 200, r.status);
  v = await verify(legacyKey, 'HWID-LEGACY', nextIp());
  check('key migrada borrada NO resucita desde KEYS_KV', v.d.valid === false && v.d.status === 'invalid', JSON.stringify(v.d));

  // 9. Admin actions & edge cases
  const manualHash = (await (await call('/admin/licenses', { headers: { Authorization: basic } })).json()).find(x => x.code === manualKey).hash;
  r = await post('/admin/license/action', { hash: manualHash, action: 'delete' }, { Authorization: basic });
  check('borrado de key manual funciona', r.status === 200, r.status);
  r = await call('/api/paypal/create-order', { method: 'POST' });
  check('ruta PayPal eliminada', r.status === 404, r.status);
  r = await call('/api/callback?provider=lootlabs', { headers: { Cookie: 'tf_session=%ZZ' } });
  check('cookie malformada no da 500', r.status === 303, r.status);
  r = await call('/api/license/verify', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: 'null' });
  check('JSON null en verify -> 400', r.status === 400, r.status);
  r = await call('/api/license/verify', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ key: 'X', hwid: 'Y' }) }, { ...env, PEPPER: '' });
  check('sin PEPPER falla cerrado -> 503', r.status === 503, r.status);

  // Reactivate expired license -> 400
  const expHash = 'deadbeef';
  await DB.prepare('INSERT INTO licenses (digest, status, hwid_hash, expires_at, created_at, source) VALUES (?, ?, ?, ?, ?, ?)')
    .bind(expHash, 'revoked', null, '2020-01-01T00:00:00.000Z', '2020-01-01T00:00:00.000Z', 'admin').run();
  r = await post('/admin/license/action', { hash: expHash, action: 'reactivate' }, { Authorization: basic });
  check('reactivar key expirada -> 400', r.status === 400, r.status);

  // 10. Rate limits: /api/license/verify (60/60s), /api/polar/claim (30/60s), /admin auth fail (10/900s)
  const rlVerifyIp = nextIp();
  let verifyOkCount = 0;
  for (let i = 0; i < 60; i++) {
    const res = await verify('NO-SUCH-KEY', 'HWID', rlVerifyIp);
    if (res.s === 200) verifyOkCount++;
  }
  const verifyBlocked = await verify('NO-SUCH-KEY', 'HWID', rlVerifyIp);
  check('rate limit /api/license/verify permite 60 y bloquea el 61 -> 429',
    verifyOkCount === 60 && verifyBlocked.s === 429 && verifyBlocked.d.status === 'rate_limited',
    `ok=${verifyOkCount} blocked=${verifyBlocked.s} ${JSON.stringify(verifyBlocked.d)}`
  );

  const rlClaimIp = nextIp();
  let claimAllowed = 0;
  for (let i = 0; i < 30; i++) {
    const res = await call('/api/polar/claim?checkout_id=no-uuid', { headers: { 'CF-Connecting-IP': rlClaimIp } });
    if (res.status === 400) claimAllowed++;
  }
  const claimBlocked = await call('/api/polar/claim?checkout_id=no-uuid', { headers: { 'CF-Connecting-IP': rlClaimIp } });
  check('rate limit /api/polar/claim permite 30 y bloquea el 31 -> 429',
    claimAllowed === 30 && claimBlocked.status === 429,
    `ok=${claimAllowed} blocked=${claimBlocked.status}`
  );

  const rlAdminIp = nextIp();
  let admin401 = 0;
  for (let i = 0; i < 10; i++) {
    const res = await call('/admin', { headers: { 'CF-Connecting-IP': rlAdminIp, Authorization: 'Basic ' + btoa('bad:creds') } });
    if (res.status === 401) admin401++;
  }
  const admin429 = await call('/admin', { headers: { 'CF-Connecting-IP': rlAdminIp, Authorization: 'Basic ' + btoa('bad:creds') } });
  const adminOtherIp = await call('/admin', { headers: { 'CF-Connecting-IP': nextIp(), Authorization: basic } });
  check('rate limit /admin auth fallida bloquea al 11 -> 429 sin bloquear otras IPs',
    admin401 === 10 && admin429.status === 429 && adminOtherIp.status === 200,
    `401=${admin401} 11th=${admin429.status} other=${adminOtherIp.status}`
  );
} finally {
  globalThis.fetch = realFetch;
}

console.log(fails === 0 ? '\nTODO OK' : `\n${fails} FALLOS`);
process.exit(fails ? 1 : 0);
