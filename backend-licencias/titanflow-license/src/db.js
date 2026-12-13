/**
 * Acceso a datos sobre Cloudflare D1 con migración gradual (read-through) desde KEYS_KV.
 */

export async function getLicenseByDigest(env, digest) {
  const row = await env.DB.prepare(
    'SELECT digest, status, hwid_hash, expires_at, created_at, source, code FROM licenses WHERE digest = ?'
  ).bind(digest).first();
  if (row) return row;

  if (!env.KEYS_KV) return null;
  const legacy = await env.KEYS_KV.get(`license:${digest}`, 'json');
  if (!legacy || typeof legacy !== 'object') return null;

  await env.DB.prepare(
    'INSERT OR IGNORE INTO licenses (digest, status, hwid_hash, expires_at, created_at, source, code) VALUES (?, ?, ?, ?, ?, ?, ?)'
  ).bind(
    digest,
    String(legacy.status || 'active'),
    legacy.hwid_hash || null,
    legacy.expires_at || null,
    legacy.created_at || new Date().toISOString(),
    String(legacy.source || 'kv-migrated'),
    legacy.code || null
  ).run();

  return env.DB.prepare(
    'SELECT digest, status, hwid_hash, expires_at, created_at, source, code FROM licenses WHERE digest = ?'
  ).bind(digest).first();
}

export async function insertLicense(env, digest, record) {
  const res = await env.DB.prepare(
    'INSERT OR IGNORE INTO licenses (digest, status, hwid_hash, expires_at, created_at, source, code) VALUES (?, ?, ?, ?, ?, ?, ?)'
  ).bind(
    digest,
    record.status || 'active',
    record.hwid_hash || null,
    record.expires_at || null,
    record.created_at || new Date().toISOString(),
    record.source || 'unknown',
    record.code || null
  ).run();
  return Boolean(res?.meta?.changes === 1);
}

export async function updateLicense(env, digest, { status, hwid_hash }) {
  const res = await env.DB.prepare(
    'UPDATE licenses SET status = ?, hwid_hash = ? WHERE digest = ?'
  ).bind(status, hwid_hash || null, digest).run();
  return Boolean(res?.meta?.changes === 1);
}

export async function bindLicenseHwidAtomic(env, digest, hwidHash) {
  const res = await env.DB.prepare(
    "UPDATE licenses SET hwid_hash = ? WHERE digest = ? AND status = 'active' AND hwid_hash IS NULL"
  ).bind(hwidHash, digest).run();
  return Boolean(res?.meta?.changes === 1);
}

export async function listLicenses(env, limit = 500) {
  const showCode = env.ADMIN_SHOW_CODE === 'off' ? 'off' : 'on';
  const res = await env.DB.prepare(
    `SELECT l.digest AS hash, l.status, l.hwid_hash, l.expires_at, l.created_at, l.source,
            CASE WHEN ? = 'off' THEN NULL ELSE COALESCE(l.code, (SELECT pc.license_key FROM polar_checkouts pc WHERE pc.license_digest = l.digest LIMIT 1)) END AS code
     FROM licenses l
     ORDER BY l.created_at DESC
     LIMIT ?`
  ).bind(showCode, limit).all();
  return res?.results || [];
}

export async function deleteLicense(env, digest) {
  await env.DB.prepare('DELETE FROM licenses WHERE digest = ?').bind(digest).run();
  if (env.KEYS_KV) {
    await env.KEYS_KV.delete(`license:${digest}`);
  }
}

export async function createLootlabsSession(env, { id, ip, nowMs, ttlSec = 1800 }) {
  await env.DB.prepare(
    "INSERT INTO lootlabs_sessions (id, provider, created_at, expires_at, verified, used, ip) VALUES (?, 'lootlabs', ?, ?, 0, 0, ?)"
  ).bind(id, nowMs, nowMs + ttlSec * 1000, ip || null).run();
}

export async function findLootlabsSession(env, id, nowMs) {
  return env.DB.prepare(
    'SELECT id, provider, created_at, expires_at, verified, used, ip, postback_at, postback_unique_id, postback_click_id, issued_at FROM lootlabs_sessions WHERE id = ? AND expires_at > ?'
  ).bind(id, nowMs).first();
}

export async function findPendingLootlabsSessionByIp(env, ip, nowMs) {
  return env.DB.prepare(
    "SELECT id, provider, created_at, expires_at, verified, used, ip, postback_at, postback_unique_id, postback_click_id, issued_at FROM lootlabs_sessions WHERE ip = ? AND provider = 'lootlabs' AND used = 0 AND expires_at > ? ORDER BY created_at DESC LIMIT 1"
  ).bind(ip, nowMs).first();
}

export async function markLootlabsSessionVerified(env, { id, postbackAt, uniqueId, clickId, nowMs }) {
  const res = await env.DB.prepare(
    "UPDATE lootlabs_sessions SET verified = 1, postback_at = ?, postback_unique_id = ?, postback_click_id = ? WHERE id = ? AND provider = 'lootlabs' AND used = 0 AND expires_at > ?"
  ).bind(postbackAt, uniqueId || null, clickId || id, id, nowMs).run();
  return Boolean(res?.meta?.changes === 1);
}

export async function claimLootlabsSessionAtomic(env, id, issuedAt, nowMs) {
  const res = await env.DB.prepare(
    'UPDATE lootlabs_sessions SET used = 1, issued_at = ? WHERE id = ? AND verified = 1 AND used = 0 AND expires_at > ?'
  ).bind(issuedAt, id, nowMs).run();
  return Boolean(res?.meta?.changes === 1);
}

export async function getPolarCheckout(env, checkoutId) {
  return env.DB.prepare(
    'SELECT checkout_id, order_id, license_digest, license_key AS key, expires_at, created_at, product_id FROM polar_checkouts WHERE checkout_id = ?'
  ).bind(checkoutId).first();
}

export async function insertPolarCheckoutIdempotent(env, record) {
  await env.DB.prepare(
    'INSERT OR IGNORE INTO polar_checkouts (checkout_id, order_id, license_digest, license_key, expires_at, created_at, product_id) VALUES (?, ?, ?, ?, ?, ?, ?)'
  ).bind(
    record.checkout_id,
    record.order_id || null,
    record.license_digest,
    record.key,
    record.expires_at,
    record.created_at,
    record.product_id
  ).run();
  return getPolarCheckout(env, record.checkout_id);
}

export async function claimPolarEvent(env, eventId, nowMs) {
  const res = await env.DB.prepare(
    "INSERT OR IGNORE INTO polar_events (event_id, status, created_at) VALUES (?, 'processing', ?)"
  ).bind(eventId, nowMs).run();
  if (res?.meta?.changes === 1) return 'claimed';
  const existing = await env.DB.prepare('SELECT status FROM polar_events WHERE event_id = ?').bind(eventId).first();
  return existing?.status || 'processing';
}

export async function finishPolarEvent(env, eventId, status) {
  await env.DB.prepare('UPDATE polar_events SET status = ? WHERE event_id = ?').bind(status, eventId).run();
}

export async function releasePolarEvent(env, eventId) {
  await env.DB.prepare("DELETE FROM polar_events WHERE event_id = ? AND status = 'processing'").bind(eventId).run();
}

export async function checkRateLimit(env, bucket, ip, limit, windowSec) {
  const nowSec = Math.floor(Date.now() / 1000);
  const resetAt = nowSec + windowSec;
  const bucketKey = `${bucket}:${ip}`;
  const row = await env.DB.prepare(
    `INSERT INTO rate_limits (bucket_key, count, reset_at)
     VALUES (?, 1, ?)
     ON CONFLICT(bucket_key) DO UPDATE SET
       count = CASE WHEN rate_limits.reset_at <= ? THEN 1 ELSE rate_limits.count + 1 END,
       reset_at = CASE WHEN rate_limits.reset_at <= ? THEN ? ELSE rate_limits.reset_at END
     RETURNING count`
  ).bind(bucketKey, resetAt, nowSec, nowSec, resetAt).first();
  return Number(row?.count || 0) <= limit;
}
