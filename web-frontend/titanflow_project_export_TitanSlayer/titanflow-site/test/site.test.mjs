import worker from '../src/index.js';

const TARGET = 'https://titanflow-license.titanflow-license-260.workers.dev';
const SITE = 'https://titanflow-site.titanflow-license-260.workers.dev';
const env = { TARGET_BASE_URL: TARGET };

let fails = 0;
const check = (name, cond, detail = '') => {
  console.log((cond ? 'PASS  ' : 'FAIL  ') + name + (cond ? '' : '  -> ' + detail));
  if (!cond) fails++;
};

const realFetch = globalThis.fetch;
let proxiedRequest = null;

globalThis.fetch = async (req) => {
  proxiedRequest = req;
  return new Response(JSON.stringify({ valid: true, status: 'valid' }), {
    status: 200,
    headers: { 'Content-Type': 'application/json' }
  });
};

try {
  let r = await worker.fetch(new Request(SITE + '/'), env);
  check('GET / -> 301 redirect a worker unificado',
    r.status === 301 && r.headers.get('location') === `${TARGET}/`,
    `status=${r.status} loc=${r.headers.get('location')}`
  );

  r = await worker.fetch(new Request(SITE + '/index.html'), env);
  check('GET /index.html -> 301 redirect a /',
    r.status === 301 && r.headers.get('location') === `${TARGET}/`,
    `status=${r.status} loc=${r.headers.get('location')}`
  );

  r = await worker.fetch(new Request(SITE + '/get-key?checkout_id=123&foo=bar'), env);
  check('GET /get-key?checkout_id=123&foo=bar -> 301 preservando path y query',
    r.status === 301 && r.headers.get('location') === `${TARGET}/get-key?checkout_id=123&foo=bar`,
    `status=${r.status} loc=${r.headers.get('location')}`
  );

  r = await worker.fetch(new Request(SITE + '/api/license/verify', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-Custom-Header': 'abc',
      'Host': 'titanflow-site.titanflow-license-260.workers.dev'
    },
    body: JSON.stringify({ key: 'TITAN-AAAA-BBBB-CCCC', hwid: 'HWID-1' })
  }), env);
  const body = await r.json();
  const proxiedBody = proxiedRequest ? await proxiedRequest.text() : '';
  check('POST /api/license/verify -> proxy al worker unificado',
    r.status === 200 &&
    body.valid === true &&
    proxiedRequest?.url === `${TARGET}/api/license/verify` &&
    proxiedRequest?.method === 'POST' &&
    proxiedRequest?.headers.get('x-custom-header') === 'abc' &&
    proxiedBody.includes('TITAN-AAAA-BBBB-CCCC'),
    `url=${proxiedRequest?.url} status=${r.status}`
  );

  r = await worker.fetch(new Request(SITE + '/unknown'), env);
  check('GET /unknown -> 404', r.status === 404, r.status);
} finally {
  globalThis.fetch = realFetch;
}

console.log(fails === 0 ? '\nTODO OK' : `\n${fails} FALLOS`);
process.exit(fails ? 1 : 0);
