/**
 * TitanSlayer · titanflow-site
 * Frontend editorial: / y /get-key (LootLabs 12 h + Polar $2.00 USD / 7 días).
 */

const api = 'https://titanflow-license.titanflow-license-260.workers.dev';

const html = `<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="description" content="TitanSlayer — acceso gratuito y premium para tu macro"><title>TitanSlayer — Obtener key</title>
<style>
:root{--paper:#f5f5f0;--ink:#0d0a0c;--muted:#68645d;--gold:#b58b43;--line:#d9d6cc;--white:#fff}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.6 Inter,ui-sans-serif,system-ui,-apple-system,Segoe UI,sans-serif}
a{color:inherit;text-decoration:none}
.shell{max-width:1160px;margin:auto;padding:0 28px}
.nav{height:84px;display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid var(--line)}
.brand{font-weight:800;letter-spacing:.14em;font-size:16px}.brand i{font-style:normal;color:var(--gold)}
.links{display:flex;gap:28px;color:var(--muted);font-size:13px}.links a:hover{color:var(--ink)}
.hero{padding:82px 0 46px;max-width:790px}
.eyebrow{font-size:11px;font-weight:800;letter-spacing:.18em;text-transform:uppercase;color:var(--gold)}
h1,h2,h3{font-family:Georgia,serif;font-weight:400;line-height:1.04}
h1{font-size:clamp(54px,8vw,94px);margin:20px 0 18px;letter-spacing:-.04em}h1 em,h2 em{font-style:italic;color:var(--gold)}
.lede{color:var(--muted);font-size:17px;max-width:650px}
.plans{display:grid;grid-template-columns:1fr 1.08fr;gap:18px;margin:24px 0 28px}
.plan{background:var(--white);border:1px solid var(--line);padding:30px;min-height:360px;display:flex;flex-direction:column}
.plan.premium{border:2px solid var(--ink);position:relative}
.badge{position:absolute;right:20px;top:20px;background:var(--ink);color:#fff;padding:5px 8px;font-size:10px;letter-spacing:.12em;text-transform:uppercase}
.plan h2{font-size:39px;margin:14px 0 8px}
.price{font:30px Georgia,serif;margin:6px 0 14px}.price small{font:14px system-ui;color:var(--muted)}
.plan p,.plan li{color:var(--muted)}.plan ul{padding-left:20px;margin:12px 0 24px}
.button{display:inline-flex;align-items:center;justify-content:center;border:1px solid var(--ink);background:var(--ink);color:#fff;padding:13px 18px;font-weight:800;cursor:pointer;min-height:48px;font:inherit}
.button.light{background:transparent;color:var(--ink)}.button.gold{border-color:var(--gold);background:var(--gold);color:var(--ink)}
.plan .button{margin-top:auto}
.note{color:var(--muted);font-size:12px;margin:13px 0 0}
.done{align-self:flex-start;margin-top:10px;font-size:13px;color:var(--gold);border-bottom:1px solid var(--gold);padding-bottom:2px}
.result{background:#fffdf1;border:2px solid var(--gold);padding:25px;margin:26px 0 100px}
.result code{display:block;font:700 25px ui-monospace,monospace;letter-spacing:1px;word-break:break-all;margin:12px 0 18px}
.result .button{min-height:42px;padding:9px 14px}
.error{border-left:3px solid var(--gold);padding:12px 15px;background:#fff;margin:15px 0;color:var(--muted)}
.footer{border-top:1px solid var(--line);padding:30px 0;color:var(--muted);font-size:12px;display:flex;justify-content:space-between}
@media(max-width:760px){.shell{padding:0 18px}.links{gap:12px}.plans{grid-template-columns:1fr}.hero{padding-top:58px}h1{font-size:62px}.footer{display:block}.footer span{display:block;margin-top:8px}}
</style></head>
<body><div class="shell">
<nav class="nav"><a class="brand" href="/"><i>TITAN</i>/SLAYER</a><div class="links"><a href="/">Inicio</a><a href="/get-key">Obtener key</a></div></nav>
<main>
<section class="hero"><div class="eyebrow">TITANSLAYER / ACCESS</div><h1>Elegí tu<br><em>forma de acceso.</em></h1>
<p class="lede">Un checkpoint gratuito para probar durante 12 horas o una activación Premium continua por 7 días, sin anuncios ni checkpoints.</p>
<div id="error"></div></section>
<section id="plans" class="plans">
<article class="plan"><div class="eyebrow">ACCESO GRATUITO</div><h2>12 horas</h2>
<p>Completá el checkpoint de LootLabs. La sesión queda vinculada temporalmente y el servidor genera una key de un solo uso.</p>
<ul><li>Vigencia de 12 horas</li><li>Validación online</li><li>Un dispositivo por key</li></ul>
<a class="button light" href="${api}/api/checkpoint/lootlabs">Continuar con LootLabs ↗</a>
<a class="done" href="${api}/api/callback?provider=lootlabs">Ya completé el checkpoint →</a>
<p class="note">Si el checkpoint no abre o da error de conexión, desactivá temporalmente tu bloqueador de anuncios/DNS y volvé a intentarlo.</p>
</article>
<article class="plan premium"><span class="badge">Recomendado</span><div class="eyebrow">ACCESO PREMIUM</div><h2>7 días</h2>
<div class="price">$2.00 <small>USD</small></div>
<p>Activación instantánea para usar el programa sin anuncios, sin checkpoints y sin interrupciones durante 7 días (una semana).</p>
<ul><li>7 días (1 semana) sin anuncios</li><li>Activación automática después del pago</li><li>Un dispositivo por key</li></ul>
<button class="button gold" id="polar-checkout" type="button">Comprar Acceso Premium ($2.00 USD)</button>
<p class="note">Pago procesado de forma segura por Polar. La key se activa automáticamente al confirmarse el pago.</p>
</article></section>
<section id="result" class="result" hidden><div class="eyebrow">KEY GENERADA</div><h2>Tu acceso está listo.</h2>
<code id="key"></code><button class="button" id="copy" type="button">Copiar key</button> <span id="copied"></span>
<p class="note" id="expiry"></p></section>
</main>
<footer class="footer"><a class="brand" href="/"><i>TITAN</i>/SLAYER</a><span>Acceso verificado · 2026</span></footer>
</div>
<script>
var apiBase = ${JSON.stringify(api)};
var qs = new URLSearchParams(location.search);
var key = qs.get('key');
var result = document.querySelector('#result');
function showKey(k, expires) {
  result.hidden = false;
  document.querySelector('#key').textContent = k;
  document.querySelector('#expiry').textContent = expires ? 'Válida hasta ' + new Date(expires).toLocaleString() : 'Key emitida correctamente';
  document.querySelector('#copy').onclick = async function () {
    await navigator.clipboard.writeText(k);
    document.querySelector('#copied').textContent = ' Copiada.';
  };
}
if (key) showKey(key, qs.get('expires'));
var errors = {
  'postback-missing': 'LootLabs todavía no confirmó el checkpoint. Esperá unos segundos y tocá "Ya completé el checkpoint".',
  'session-expired': 'La sesión expiró. Iniciá nuevamente el checkpoint.',
  'not-verified': 'No se pudo verificar la sesión. Usá el botón correspondiente para empezar.',
  'rate-limited': 'Hiciste muchos intentos seguidos. Esperá unos minutos y volvé a probar.'
};
if (qs.get('error')) document.querySelector('#error').innerHTML = '<div class="error">' + (errors[qs.get('error')] || 'No se pudo completar la verificación.') + '</div>';

var checkoutId = qs.get('checkout_id') || qs.get('polar_checkout_id');
async function claimPolarKey() {
  if (!checkoutId || key) return;
  var error = document.querySelector('#error');
  error.innerHTML = '<div class="error">Pago recibido. Estamos confirmando tu acceso…</div>';
  for (var i = 0; i < 8; i++) {
    try {
      var r = await fetch(apiBase + '/api/polar/claim?checkout_id=' + encodeURIComponent(checkoutId), { cache: 'no-store' });
      var d = await r.json();
      if (r.ok && d.key) { error.textContent = ''; showKey(d.key, d.expires_at); history.replaceState(null, '', '/get-key'); return; }
      if (!d.pending && r.status !== 202) { error.innerHTML = '<div class="error">No pudimos verificar el pago. Si se completó, conservá el identificador de checkout y contactanos.</div>'; return; }
    } catch (_) {}
    await new Promise(function(resolve){ setTimeout(resolve, 2500); });
  }
  error.innerHTML = '<div class="error">La confirmación está tardando. No vuelvas a pagar: recargá esta página en unos segundos para reclamar la key.</div>';
}
claimPolarKey();

document.querySelector('#polar-checkout').onclick = async function () {
  var button = this, error = document.querySelector('#error');
  button.disabled = true; button.textContent = 'Conectando con Polar…'; error.textContent = '';
  try {
    var r = await fetch(apiBase + '/api/polar/create-checkout', { method: 'POST' });
    var d = await r.json();
    if (!r.ok || !d.url) throw new Error(d.error || 'checkout_failed');
    location.href = d.url;
  } catch (_) {
    error.innerHTML = '<div class="error">No se pudo iniciar el checkout. Intentá nuevamente en unos minutos.</div>';
    button.disabled = false; button.textContent = 'Comprar Acceso Premium ($2.00 USD)';
  }
};
</script></body></html>`;

export default {
  async fetch(request, env) {
    const u = new URL(request.url);
    if (u.pathname === '/' || u.pathname === '/get-key' || u.pathname === '/index.html') {
      const body = html;
      return new Response(body, { headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' } });
    }
    if (u.pathname.startsWith('/api/')) {
      const h = new Headers(request.headers);
      h.delete('host');
      h.delete('content-length');
      const init = { method: request.method, headers: h, redirect: 'manual' };
      if (request.method !== 'GET' && request.method !== 'HEAD') init.body = request.body;
      return fetch(new Request(api + u.pathname + u.search, init));
    }
    return new Response('Not found', { status: 404 });
  }
};
