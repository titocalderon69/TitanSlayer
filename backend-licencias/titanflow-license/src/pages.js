/**
 * Páginas HTML del Worker unificado: storefront público (/ y /get-key) y panel /admin.
 */

const STOREFRONT_HTML = `<!doctype html>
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
<a class="button light" href="/api/checkpoint/lootlabs">Continuar con LootLabs ↗</a>
<a class="done" href="/api/callback?provider=lootlabs">Ya completé el checkpoint →</a>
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
if (key) {
  showKey(key, qs.get('expires'));
  history.replaceState(null, '', '/get-key');
}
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
      var r = await fetch('/api/polar/claim?checkout_id=' + encodeURIComponent(checkoutId), { cache: 'no-store' });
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
    var r = await fetch('/api/polar/create-checkout', { method: 'POST' });
    var d = await r.json();
    if (!r.ok || !d.url) throw new Error(d.error || 'checkout_failed');
    location.href = d.url;
  } catch (_) {
    error.innerHTML = '<div class="error">No se pudo iniciar el checkout. Intentá nuevamente en unos minutos.</div>';
    button.disabled = false; button.textContent = 'Comprar Acceso Premium ($2.00 USD)';
  }
};
</script></body></html>`;

export function storefrontPage() {
  return STOREFRONT_HTML;
}

export function adminPage(siteOrigin) {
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
var SITE = ${JSON.stringify(siteOrigin)};
var rows = document.getElementById('rows'), msg = document.getElementById('msg'), box = document.getElementById('created'),
    keyEl = document.getElementById('newkey'), statusEl = document.getElementById('status'), openLink = document.getElementById('open'),
    statsEl = document.getElementById('stats');
function esc(v){ return String(v == null ? '' : v).replace(/[&<>"']/g, function(c){ return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]; }); }
function fmt(d){ return d ? new Date(d).toLocaleString('es-AR') : 'Nunca'; }
function post(url, body){ return fetch(url, { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body) }); }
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
  msg.textContent = a.length ? '' : 'Todavía no hay licencias.';
  statsEl.textContent = a.length ? ('Total: ' + a.length + ' · Activas: ' + a.filter(function(x){return x.status==='active';}).length) : '';
  rows.innerHTML = a.map(rowHtml).join('');
}
async function load(){
  var r = await fetch('/admin/licenses', { headers:{'Accept':'application/json'} });
  if (!r.ok) { msg.textContent = 'No se pudo cargar la tabla.'; return; }
  render(await r.json());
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
