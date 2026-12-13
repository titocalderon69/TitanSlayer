import { mkdirSync, readFileSync } from 'node:fs';
import http from 'node:http';
import { dirname, resolve } from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import { fileURLToPath } from 'node:url';
import worker from '../src/index.js';

const __dirname = dirname(fileURLToPath(import.meta.url));
const rootDir = resolve(__dirname, '..');
const migrationPath = resolve(rootDir, 'migrations/0001_initial.sql');
const wranglerDir = resolve(rootDir, '.wrangler');
const dbPath = resolve(wranglerDir, 'local-dev.sqlite');

mkdirSync(wranglerDir, { recursive: true });
const sqlite = new DatabaseSync(dbPath);
sqlite.exec(readFileSync(migrationPath, 'utf8'));

function makeBound(sql, params) {
  return {
    _sql: sql,
    _params: params,
    async first(col) {
      const row = sqlite.prepare(sql).get(...params);
      if (!row) return null;
      return col ? row[col] : { ...row };
    },
    async all() {
      const results = sqlite.prepare(sql).all(...params).map(r => ({ ...r }));
      return { success: true, results };
    },
    async run() {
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

const DB = {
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
    sqlite.exec(sql);
    return { count: 1, duration: 0 };
  },
  async batch(stmts) {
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

const HOST = process.env.HOST || '127.0.0.1';
const PORT = Number(process.env.PORT || 8787);
const ORIGIN = `http://${HOST}:${PORT}`;

const env = {
  DB,
  PEPPER: process.env.PEPPER || 'local-dev-pepper',
  ADMIN_USER: process.env.ADMIN_USER || 'admin',
  ADMIN_PASSWORD: process.env.ADMIN_PASSWORD || 'admin',
  LOOTLABS_POSTBACK_SECRET: process.env.LOOTLABS_POSTBACK_SECRET || 'local-dev-secret',
  APP_LATEST_VERSION: process.env.APP_LATEST_VERSION || '5.15.0',
  APP_DOWNLOAD_URL: process.env.APP_DOWNLOAD_URL || '',
  POLAR_ACCESS_TOKEN: process.env.POLAR_ACCESS_TOKEN || '',
  POLAR_WEBHOOK_SECRET: process.env.POLAR_WEBHOOK_SECRET || '',
  POLAR_PRODUCT_ID: process.env.POLAR_PRODUCT_ID || '',
  POLAR_PREMIUM_CENTS: process.env.POLAR_PREMIUM_CENTS || '200',
  ADMIN_SHOW_CODE: process.env.ADMIN_SHOW_CODE || 'on',
  PUBLIC_BASE_URL: ORIGIN
};

function readRawBody(req) {
  return new Promise((resolveBody, rejectBody) => {
    const chunks = [];
    req.on('data', chunk => chunks.push(chunk));
    req.on('end', () => resolveBody(Buffer.concat(chunks)));
    req.on('error', rejectBody);
  });
}

const server = http.createServer(async (req, res) => {
  try {
    const headers = new Headers();
    for (const [key, val] of Object.entries(req.headers)) {
      if (val === undefined) continue;
      if (Array.isArray(val)) {
        for (const item of val) headers.append(key, item);
      } else {
        headers.set(key, val);
      }
    }
    if (!headers.has('cf-connecting-ip')) {
      headers.set('cf-connecting-ip', req.socket.remoteAddress || '127.0.0.1');
    }

    const method = req.method || 'GET';
    const init = { method, headers };
    if (method !== 'GET' && method !== 'HEAD') {
      const body = await readRawBody(req);
      if (body.length > 0) init.body = body;
    }

    const request = new Request(new URL(req.url || '/', ORIGIN), init);
    const response = await worker.fetch(request, env);

    const setCookies = typeof response.headers.getSetCookie === 'function'
      ? response.headers.getSetCookie()
      : [];
    const outHeaders = {};
    for (const [k, v] of response.headers.entries()) {
      if (k.toLowerCase() === 'set-cookie') continue;
      outHeaders[k] = v;
    }
    if (setCookies.length > 0) outHeaders['set-cookie'] = setCookies;

    res.writeHead(response.status, outHeaders);
    const buf = Buffer.from(await response.arrayBuffer());
    res.end(buf);
  } catch (err) {
    console.error(err);
    if (!res.headersSent) res.writeHead(500, { 'Content-Type': 'text/plain; charset=utf-8' });
    res.end('Internal dev server error');
  }
});

server.listen(PORT, HOST, () => {
  console.log(`TitanFlow local dev server corriendo en ${ORIGIN}`);
  console.log(`  Admin:   ${ORIGIN}/admin  (user: ${env.ADMIN_USER} / pass: ${env.ADMIN_PASSWORD})`);
  console.log(`  Get Key: ${ORIGIN}/get-key`);
  console.log(`  Health:  ${ORIGIN}/health`);
  console.log(`  SQLite:  ${dbPath}`);
});
