/**
 * Páginas HTML del Worker unificado: storefront público (/ y /get-key) y panel /admin.
 */

const LOGO_SVG = `
<svg class="brand-mark" width="34" height="34" viewBox="0 0 26 26" fill="none" xmlns="http://www.w3.org/2000/svg" aria-label="TitanSlayer">
  <path d="M13 1 C8 1 5 4 5 7 L5 21 C5 24 13 24 13 26 C13 24 21 24 21 21 L21 7 C21 4 18 1 13 1 Z" stroke="#FFFFFF" stroke-width="1.8" stroke-linejoin="round"/>
  <path d="M8 7 L13 13 L18 7" stroke="#FFFFFF" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M13 13 L13 21" stroke="#FFFFFF" stroke-width="1.8" stroke-linecap="round"/>
</svg>
`;

const STOREFRONT_HTML = `<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="description" content="TitanSlayer — acceso gratuito y premium para tu macro"><title>TitanSlayer — Obtener key</title>
<style>
:root{--paper:#0A0A0A;--ink:#FFFFFF;--muted:#888888;--line:#333333;--border:#444444;--white:#FFFFFF}
*{-box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.6 Inter,ui-sans-serif,system-ui,-apple-system,Segoe UI,sans-serif;overflow-x:hidden}
a{color:inherit;text-decoration:none}
#titan-bg{position:fixed;top:0;left:0;width:100%;height:100%;pointer-events:none;z-index:-1;opacity:0.35}
.shell{max-width:1160px;margin:auto;padding:0 28px;position:relative;z-index:1}
.nav{height:84px;display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid var(--line)}
.brand{display:flex;align-items:center;gap:16px;font-weight:800;letter-spacing:.14em;font-size:22px}
.brand-mark{display:block}
.links{display:flex;gap:36px;color:var(--muted);font-size:17px}.links a:hover{color:var(--ink)}
.hero{padding:82px 0 46px;max-width:790px;position:relative;z-index:1}
.eyebrow{font-size:15px;font-weight:800;letter-spacing:.18em;text-transform:uppercase;color:var(--ink)}
h1,h2,h3{font-family:Georgia,serif;font-weight:400;line-height:1.04}
h1{font-size:clamp(54px,8vw,94px);margin:20px 0 18px;letter-spacing:-.04em}h1 em,h2 em{font-style:italic;color:var(--ink)}
.lede{color:var(--muted);font-size:17px;max-width:650px}
.plans{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin:24px 0 28px;position:relative;z-index:1}
.plan{background:#0A0A0A;border:1px solid var(--border);padding:30px;min-height:360px;display:flex;flex-direction:column;position:relative;z-index:1}
.plan.premium{border:1px solid var(--border);position:relative}
.badge{position:absolute;right:20px;top:20px;background:transparent;color:var(--ink);padding:8px 12px;font-size:14px;letter-spacing:.12em;text-transform:uppercase;border:1px solid var(--border);z-index:2}
.plan h2{font-size:39px;margin:14px 0 8px}
.price{font:30px Georgia,serif;margin:6px 0 14px}.price small{font:16px system-ui;color:var(--muted)}
.plan p,.plan li{color:var(--muted);font-size:17px}.plan ul{padding-left:20px;margin:12px 0 24px}
.button{display:inline-flex;align-items:center;justify-content:center;border:1px solid var(--border);background:transparent;color:var(--ink);padding:13px 18px;font-weight:800;cursor:pointer;min-height:48px;font:inherit;z-index:2}
.button.light{background:transparent;color:var(--muted);border:1px solid var(--line)}
.button.light:hover{background:var(--line);border-color:var(--ink);color:var(--ink)}
.button:hover{background:var(--line);border-color:var(--ink);color:var(--ink)}
.plan .button{margin-top:auto;z-index:2}
.note{color:var(--muted);font-size:18px;margin:13px 0 0;z-index:2;position:relative}
.done{align-self:flex-start;margin-top:10px;font-size:15px;color:var(--ink);border-bottom:1px solid var(--ink);padding-bottom:2px;z-index:2}
.result{background:#111111;border:2px solid var(--border);padding:25px;margin:26px 0 100px;position:relative;z-index:1}
.result code{display:block;font:700 25px ui-monospace,monospace;letter-spacing:1px;word-break:break-all;margin:12px 0 18px;color:var(--ink)}
.result .button{min-height:42px;padding:9px 14px}
.error{border-left:3px solid var(--white);padding:12px 15px;background:#1a1a1a;margin:15px 0;color:var(--muted);position:relative;z-index:1}
.footer{border-top:1px solid var(--line);padding:30px 0;color:var(--muted);font-size:16px;display:flex;justify-content:space-between;position:relative;z-index:1}
@media(max-width:760px){.shell{padding:0 18px}.links{gap:12px}.plans{grid-template-columns:1fr}.hero{padding-top:58px}h1{font-size:62px}.footer{display:block}.footer span{display:block;margin-top:8px}}
</style></head>
<body>
<canvas id="titan-bg"></canvas>
<div class="shell">
<nav class="nav"><a class="brand" href="/">${LOGO_SVG}<span>TITAN/SLAYER</span></a><div class="links"><a href="/">Inicio</a><a href="/get-key">Obtener key</a></div></nav>
<main>
<section class="hero"><div class="eyebrow">TITANSLAYER / ACCESS</div><h1>Elegí tu<br><em>forma de acceso.</em></h1>
<p class="lede">Un checkpoint gratuito para probar durante 12 horas o una activación Premium continua sin anuncios ni checkpoints.</p>
<div id="error"></div></section>
<section id="plans" class="plans">
<article class="plan"><div class="eyebrow">ACCESO GRATUITO</div><h2>12 horas</h2>
<p>Completá el checkpoint de LootLabs. La sesión queda vinculada temporalmente y el servidor genera una key de un solo uso.</p>
<ul><li>Vigencia de 12 horas</li><li>Validación online</li><li>Un dispositivo por key</li></ul>
<a class="button light" href="/api/checkpoint/lootlabs">Continuar con LootLabs ↗</a>
<a class="done" href="/api/callback?provider=lootlabs">Ya completé el checkpoint →</a>
<p class="note">Si el checkpoint no abre o da error de conexión, desactivá temporalmente tu bloqueador de anuncios/DNS y volvé a intentarlo.</p>
</article>
<article class="plan premium"><span class="badge">Recomendado</span><div class="eyebrow">ACCESO PREMIUM</div><h2>Permanente</h2>
<div class="price">$2.00 <small>USD</small></div>
<p>Activación permanente para usar el programa sin anuncios, sin checkpoints y sin interrupciones.</p>
<ul><li>Acceso sin vencimiento</li><li>Activación automática después del pago</li><li>Un dispositivo por key</li></ul>
<button class="button" id="polar-checkout" type="button">Comprar Acceso Premium ($2.00 USD)</button>
<p class="note">Pago procesado de forma segura por Polar. La key se activa automáticamente al confirmarse el pago.</p>
</article></section>
<section id="result" class="result" hidden><div class="eyebrow">KEY GENERADA</div><h2>Tu acceso está listo.</h2>
<code id="key"></code><button class="button" id="copy" type="button">Copiar key</button> <span id="copied"></span>
<p class="note" id="expiry"></p></section>
</main>
<footer class="footer"><a class="brand" href="/">${LOGO_SVG}<span>TITAN/SLAYER</span></a><span>Acceso verificado · 2026</span></footer>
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
</script>
<script>
(function(){
  var c=document.getElementById('titan-bg'), ctx=c.getContext('2d'), w, h, particles=[];
  function resize(){c.width=w=window.innerWidth;c.height=h=window.innerHeight;}
  window.addEventListener('resize',resize);resize();
  for(var i=0;i<28;i++){
    particles.push({x:Math.random()*w,y:Math.random()*h,r:Math.random()*3+1,vx:(Math.random()-0.5)*0.3,vy:(Math.random()-0.5)*0.3,opacity:Math.random()*0.4+0.1,color:'#FFFFFF'});
  }
  function anim(){
    ctx.clearRect(0,0,w,h);
    for(var i=0;i<particles.length;i++){
      var p=particles[i];
      p.x+=p.vx;p.y+=p.vy;
      if(p.x<0||p.x>w)p.vx*=-1;
      if(p.y<0||p.y>h)p.vy*=-1;
      ctx.beginPath();ctx.arc(p.x,p.y,p.r,0,Math.PI*2);ctx.fillStyle=p.color;ctx.globalAlpha=p.opacity;ctx.fill();ctx.globalAlpha=1;
    }
    requestAnimationFrame(anim);
  }
  anim();
})();
</script>
</body></html>`;

export function storefrontPage() {
  return STOREFRONT_HTML;
}

export function adminPage(siteOrigin) {
  return `<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex"><title>TitanFlow · Panel de Licencias</title><style>
:root{
  --paper:#FFFFFF;--ink:#0A0A0A;--muted:#666666;--line:#DDDDDD;--white:#FFFFFF;
  --ok-bg:#F2F2F2;--ok-ink:#0A0A0A;--warn-bg:#F2F2F2;--warn-ink:#0A0A0A;--err-bg:#F2F2F2;--err-ink:#0A0A0A;
  --shadow:0 1px 2px rgba(10,10,10,.04),0 8px 24px rgba(10,10,10,.04)
}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:14px/1.5 Inter,ui-sans-serif,system-ui,-apple-system,Segoe UI,sans-serif}
a{color:inherit;text-decoration:none}
.shell{max-width:1220px;margin:0 auto;padding:28px 24px 64px}
.topbar{display:flex;align-items:center;justify-content:space-between;gap:16px;padding-bottom:20px;border-bottom:1px solid var(--line)}
.brand-wrap{display:flex;align-items:center;gap:10px}
.brand{display:flex;align-items:center;gap:10px;font-weight:800;letter-spacing:.14em;font-size:15px}
.brand-mark{display:block}
.pill-admin{background:var(--ink);color:#fff;font-size:10px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;padding:4px 8px;border-radius:999px}
.top-actions{display:flex;align-items:center;gap:10px}
.head{display:flex;align-items:flex-end;justify-content:space-between;gap:16px;margin:26px 0 22px;flex-wrap:wrap}
h1{font-family:Georgia,serif;font-weight:400;font-size:38px;line-height:1.05;margin:0;letter-spacing:-.02em}
.subtitle{color:var(--muted);margin:6px 0 0;font-size:14px}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:20px}
.kpi{background:var(--white);border:1px solid var(--line);border-radius:12px;padding:16px 18px;box-shadow:var(--shadow)}
.kpi-label{font-size:11px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:var(--muted)}
.kpi-val{font-family:Georgia,serif;font-size:32px;line-height:1.15;margin-top:6px}
.card{background:var(--white);border:1px solid var(--line);border-radius:12px;box-shadow:var(--shadow)}
.create-card{padding:18px 20px;margin-bottom:18px;display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap}
.create-copy strong{display:block;font-size:14px}.create-copy span{color:var(--muted);font-size:13px}
.create-form{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
input,select,button{font:inherit;border-radius:8px;transition:background .15s,border-color .15s,opacity .15s}
select,input[type=search]{background:#F7F7F7;border:1px solid var(--line);padding:9px 12px;color:var(--ink);min-height:38px}
select:focus,input[type=search]:focus{outline:2px solid rgba(10,10,10,.25);border-color:var(--ink);background:var(--white)}
button,.btn-link{display:inline-flex;align-items:center;justify-content:center;gap:6px;padding:8px 14px;min-height:38px;border:1px solid var(--ink);background:var(--ink);color:#fff;font-weight:600;font-size:13px;cursor:pointer;border-radius:8px}
button:hover,.btn-link:hover{opacity:.9}
button:disabled{opacity:.5;cursor:not-allowed}
button.ghost,.btn-link.ghost{background:var(--white);color:var(--ink);border-color:var(--line)}
button.ghost:hover,.btn-link.ghost:hover{background:#F7F7F7;border-color:#B8B8B8;opacity:1}
button.sm{min-height:30px;padding:5px 10px;font-size:12px;border-radius:6px}
button.danger{background:var(--white);color:var(--err-ink);border-color:#D8D8D8}
button.danger:hover{background:var(--err-bg);border-color:#B8B8B8;opacity:1}
.created{display:none;background:#F7F7F7;border:1.5px solid var(--line);border-radius:12px;padding:18px 20px;margin-bottom:18px}
.created-top{display:flex;align-items:flex-start;justify-content:space-between;gap:12px}
.created-eyebrow{font-size:11px;font-weight:800;letter-spacing:.14em;text-transform:uppercase;color:var(--ink)}
.created code{display:block;font:700 22px ui-monospace,SFMono-Regular,Menlo,monospace;letter-spacing:.06em;margin:8px 0 12px;word-break:break-all;color:var(--ink)}
.created-actions{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.toolbar{padding:14px 18px;border-bottom:1px solid var(--line);display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
.toolbar-left{display:flex;align-items:center;gap:10px;flex:1;min-width:240px;flex-wrap:wrap}
.search-input{flex:1;min-width:220px;max-width:360px}
.count-note{font-size:12px;color:var(--muted)}
.table-wrap{overflow-x:auto}
table{border-collapse:collapse;width:100%}
th{text-align:left;font-size:11px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);padding:12px 16px;background:#F7F7F7;border-bottom:1px solid var(--line);white-space:nowrap}
td{padding:14px 16px;border-bottom:1px solid var(--line);vertical-align:middle}
tbody tr:last-child td{border-bottom:none}
tbody tr:hover{background:#F7F7F7}
.key-cell{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.key-code{font:700 13px ui-monospace,SFMono-Regular,Menlo,monospace;background:#F2F2F2;border:1px solid var(--line);padding:4px 8px;border-radius:6px;letter-spacing:.04em;color:var(--ink)}
.legacy-label{font-size:12px;color:var(--muted);font-style:italic}
.hash-sub{display:block;margin-top:4px;font:500 11px ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--muted)}
.badge{display:inline-flex;align-items:center;gap:5px;padding:3px 9px;border-radius:999px;font-size:12px;font-weight:600;white-space:nowrap;background:#E8E8E8;color:var(--ink)}
.badge-active{background:#E8E8E8;color:var(--ink)}
.badge-expired{background:#E8E8E8;color:var(--ink)}
.badge-revoked{background:#E8E8E8;color:var(--ink)}
.badge-src{background:#E8E8E8;color:var(--ink)}
.badge-src-polar{background:#E8E8E8;color:var(--ink)}
.badge-free{background:#E8E8E8;color:var(--muted)}
.badge-bound{background:#E8E8E8;color:#274469}
.exp-main{font-size:13px;white-space:nowrap}.exp-rel{display:block;font-size:12px;color:var(--muted)}
.actions{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.empty{padding:38px 20px;text-align:center;color:var(--muted)}
.toast{position:fixed;right:20px;bottom:20px;background:var(--ink);color:#fff;padding:11px 16px;border-radius:10px;font-size:13px;box-shadow:0 10px 28px rgba(0,0,0,.18);opacity:0;pointer-events:none;transform:translateY(8px);transition:opacity .18s,transform .18s;z-index:50}
.toast.show{opacity:1;transform:translateY(0)}
.toast.err{background:#0A0A0A}
@media(max-width:900px){.kpis{grid-template-columns:repeat(2,1fr)}}
@media(max-width:760px){
  .shell{padding:18px 14px 48px}
  thead{display:none}
  table,tbody,tr,td{display:block;width:100%}
  tbody tr{padding:12px 16px;border-bottom:1px solid var(--line)}
  tbody tr:last-child{border-bottom:none}
  td{border:none;padding:6px 0}
  td::before{content:attr(data-label);display:block;font-size:10px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin-bottom:3px}
}
</style></head><body>
<div class="shell">
  <header class="topbar">
    <div class="brand-wrap">
      <a class="brand" href="/">${LOGO_SVG}<span>TITAN/SLAYER</span></a>
      <span class="pill-admin">Admin</span>
    </div>
    <div class="top-actions">
      <a class="btn-link ghost sm" href="/get-key" target="_blank" rel="noopener">Ver /get-key ↗</a>
      <button type="button" class="ghost sm" id="reload">Actualizar</button>
    </div>
  </header>

  <section class="head">
    <div>
      <h1>Gestión de licencias</h1>
      <p class="subtitle">Consultá keys emitidas por Polar, LootLabs o creación manual, filtrá estados y administrá dispositivos.</p>
    </div>
  </section>

  <section class="kpis" aria-label="Resumen">
    <article class="kpi"><div class="kpi-label">Total</div><div class="kpi-val" id="kpi-total">—</div></article>
    <article class="kpi"><div class="kpi-label">Activas vigentes</div><div class="kpi-val" id="kpi-active">—</div></article>
    <article class="kpi"><div class="kpi-label">Con HWID vinculado</div><div class="kpi-val" id="kpi-bound">—</div></article>
    <article class="kpi"><div class="kpi-label">Premium (Polar)</div><div class="kpi-val" id="kpi-polar">—</div></article>
  </section>

  <section class="card create-card">
    <div class="create-copy">
      <strong>Generar licencia manual</strong>
      <span>Ideal para soporte, pruebas o entregas directas sin pasar por checkpoint.</span>
    </div>
    <form id="create" class="create-form">
      <select name="duration" aria-label="Duración de la licencia">
        <option value="12" selected>12 horas</option>
        <option value="24">24 horas</option>
        <option value="168">7 días</option>
        <option value="720">30 días</option>
      </select>
      <button type="submit">Generar key manual</button>
    </form>
  </section>

  <section id="created" class="created" aria-live="polite">
    <div class="created-top">
      <div>
        <div class="created-eyebrow">Key manual generada</div>
        <code id="newkey"></code>
      </div>
      <button type="button" class="ghost sm" id="close-created">Cerrar</button>
    </div>
    <div class="created-actions">
      <button id="copy" type="button" class="sm">Copiar key</button>
      <a id="open" class="btn-link ghost sm" target="_blank" rel="noopener">Abrir en /get-key ↗</a>
      <span class="count-note" id="status"></span>
    </div>
  </section>

  <section class="card">
    <div class="toolbar">
      <div class="toolbar-left">
        <input type="search" id="search" class="search-input" placeholder="Buscar por key, hash o HWID…" aria-label="Buscar licencias">
        <select id="filter-status" aria-label="Filtrar por estado">
          <option value="all">Todos los estados</option>
          <option value="active">Activas</option>
          <option value="expired">Expiradas</option>
          <option value="revoked">Revocadas</option>
        </select>
        <select id="filter-source" aria-label="Filtrar por origen">
          <option value="all">Todos los orígenes</option>
          <option value="polar">Polar</option>
          <option value="lootlabs">LootLabs</option>
          <option value="admin">Admin</option>
        </select>
      </div>
      <span class="count-note" id="stats"></span>
    </div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr><th>Key / Hash</th><th>Estado</th><th>Origen</th><th>Dispositivo</th><th>Vencimiento</th><th>Acciones</th></tr>
        </thead>
        <tbody id="rows"></tbody>
      </table>
      <div id="empty" class="empty" hidden>Todavía no hay licencias que coincidan con el filtro.</div>
    </div>
  </section>
</div>
<div id="toast" class="toast" role="status" aria-live="polite"></div>
<script>
var SITE = ${JSON.stringify(siteOrigin)};
var rows = document.getElementById('rows'), emptyEl = document.getElementById('empty'), box = document.getElementById('created'),
    keyEl = document.getElementById('newkey'), statusEl = document.getElementById('status'), openLink = document.getElementById('open'),
    statsEl = document.getElementById('stats'), searchEl = document.getElementById('search'),
    filterStatusEl = document.getElementById('filter-status'), filterSourceEl = document.getElementById('filter-source'),
    toastEl = document.getElementById('toast');
var licenses = [], toastTimer = null;

function esc(v){ return String(v == null ? '' : v).replace(/[&<>"']/g, function(c){ return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]; }); }
function toast(msg, isErr){
  toastEl.textContent = msg;
  toastEl.className = 'toast show' + (isErr ? ' err' : '');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(function(){ toastEl.className = 'toast'; }, 2600);
}
function isExpired(x){ return Boolean(x.expires_at && Date.parse(x.expires_at) <= Date.now()); }
function effectiveStatus(x){
  if (x.status === 'revoked') return 'revoked';
  if (isExpired(x)) return 'expired';
  return x.status === 'active' ? 'active' : 'revoked';
}
function fmt(d){ return d ? new Date(d).toLocaleString('es-AR') : 'Sin vencimiento'; }
function relTime(d){
  if (!d) return 'Permanente';
  var diff = Date.parse(d) - Date.now();
  if (!Number.isFinite(diff)) return '';
  if (diff <= 0) return 'Vencida';
  var mins = Math.round(diff / 60000);
  if (mins < 60) return 'En ' + mins + ' min';
  var hrs = Math.round(diff / 3600000);
  if (hrs < 48) return 'En ' + hrs + ' h';
  return 'En ' + Math.round(diff / 86400000) + ' días';
}
function sourceLabel(s){
  var map = { polar: 'Polar', lootlabs: 'LootLabs', admin: 'Admin', 'kv-migrado': 'KV previa' };
  return map[s] || (s || '—');
}
function post(url, body){ return fetch(url, { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body) }); }

function updateKpis(all){
  var activeCount = 0, boundCount = 0, polarCount = 0;
  for (var i = 0; i < all.length; i++){
    var x = all[i];
    if (effectiveStatus(x) === 'active') activeCount++;
    if (x.hwid_hash) boundCount++;
    if (x.source === 'polar') polarCount++;
  }
  document.getElementById('kpi-total').textContent = String(all.length);
  document.getElementById('kpi-active').textContent = String(activeCount);
  document.getElementById('kpi-bound').textContent = String(boundCount);
  document.getElementById('kpi-polar').textContent = String(polarCount);
}

function rowHtml(x){
  var st = effectiveStatus(x);
  var stMeta = {
    active: ['badge-active', 'Activa'],
    expired: ['badge-expired', 'Expirada'],
    revoked: ['badge-revoked', 'Revocada']
  }[st] || ['badge-revoked', esc(x.status)];

  var keyBlock = x.code
    ? '<div class="key-cell"><span class="key-code">' + esc(x.code) + '</span><button type="button" class="ghost sm" data-copy="' + esc(x.code) + '">Copiar</button></div>'
    : '<span class="legacy-label">Solo hash (emisión previa)</span>';

  var deviceHtml = x.hwid_hash
    ? '<span class="badge badge-bound" title="' + esc(x.hwid_hash) + '">Vinculado</span><span class="hash-sub">' + esc(x.hwid_hash.slice(0,12)) + '…</span>'
    : '<span class="badge badge-free">Libre</span>';

  var srcClass = x.source === 'polar' ? 'badge-src badge-src-polar' : 'badge-src';

  var btns = [];
  if (st === 'active') btns.push('<button type="button" class="ghost sm" data-h="' + esc(x.hash) + '" data-a="revoke">Revocar</button>');
  if (x.status === 'revoked' && !isExpired(x)) btns.push('<button type="button" class="ghost sm" data-h="' + esc(x.hash) + '" data-a="reactivate">Reactivar</button>');
  if (x.hwid_hash) btns.push('<button type="button" class="ghost sm" data-h="' + esc(x.hash) + '" data-a="release">Liberar HWID</button>');
  btns.push('<button type="button" class="danger sm" data-h="' + esc(x.hash) + '" data-a="delete">Borrar</button>');

  return '<tr>' +
    '<td data-label="Key / Hash">' + keyBlock + '<span class="hash-sub" title="' + esc(x.hash) + '">#' + esc(String(x.hash).slice(0,12)) + '…</span></td>' +
    '<td data-label="Estado"><span class="badge ' + stMeta[0] + '">' + stMeta[1] + '</span></td>' +
    '<td data-label="Origen"><span class="badge ' + srcClass + '">' + esc(sourceLabel(x.source)) + '</span></td>' +
    '<td data-label="Dispositivo">' + deviceHtml + '</td>' +
    '<td data-label="Vencimiento"><span class="exp-main">' + esc(fmt(x.expires_at)) + '</span><span class="exp-rel">' + esc(relTime(x.expires_at)) + '</span></td>' +
    '<td data-label="Acciones"><div class="actions">' + btns.join('') + '</div></td>' +
  '</tr>';
}

function applyFilters(){
  var q = searchEl.value.trim().toLowerCase();
  var st = filterStatusEl.value;
  var src = filterSourceEl.value;
  var filtered = licenses.filter(function(x){
    if (st !== 'all' && effectiveStatus(x) !== st) return false;
    if (src !== 'all' && String(x.source || '') !== src) return false;
    if (q) {
      var hay = (String(x.code || '') + ' ' + String(x.hash || '') + ' ' + String(x.hwid_hash || '')).toLowerCase();
      if (hay.indexOf(q) < 0) return false;
    }
    return true;
  });
  statsEl.textContent = 'Mostrando ' + filtered.length + ' de ' + licenses.length;
  rows.innerHTML = filtered.map(rowHtml).join('');
  emptyEl.hidden = filtered.length > 0;
}

async function load(){
  var r = await fetch('/admin/licenses', { headers:{'Accept':'application/json'} });
  if (!r.ok) { toast('No se pudo cargar la lista de licencias.', true); return; }
  licenses = await r.json();
  updateKpis(licenses);
  applyFilters();
}

rows.addEventListener('click', async function(e){
  var b = e.target.closest('button'); if (!b) return;
  if (b.dataset.copy) {
    await navigator.clipboard.writeText(b.dataset.copy);
    toast('Key copiada al portapapeles.');
    return;
  }
  if (!b.dataset.a) return;
  if (b.dataset.a === 'delete' && !confirm('¿Borrar esta licencia definitivamente?')) return;
  b.disabled = true;
  var r = await post('/admin/license/action', { hash: b.dataset.h, action: b.dataset.a });
  if (!r.ok) {
    var d = await r.json().catch(function(){ return {}; });
    toast(d.error || 'No se pudo completar la acción.', true);
  } else {
    toast('Licencia actualizada.');
  }
  load();
});

document.getElementById('create').onsubmit = async function(e){
  e.preventDefault();
  var r = await post('/admin/license/create', { hours: Number(new FormData(e.target).get('duration')) });
  var d = await r.json().catch(function(){ return {}; });
  if (r.ok) {
    keyEl.textContent = d.key;
    openLink.href = SITE + '/get-key?key=' + encodeURIComponent(d.key);
    box.style.display = 'block';
    statusEl.textContent = 'Vence: ' + fmt(d.expires_at);
    toast('Key manual generada.');
    load();
  } else {
    toast(d.error || 'Error al generar la key.', true);
  }
};

document.getElementById('copy').onclick = async function(){
  await navigator.clipboard.writeText(keyEl.textContent);
  toast('Key copiada al portapapeles.');
};
document.getElementById('close-created').onclick = function(){ box.style.display = 'none'; };
document.getElementById('reload').onclick = load;
searchEl.oninput = applyFilters;
filterStatusEl.onchange = applyFilters;
filterSourceEl.onchange = applyFilters;
load();
</script></body></html>`;
}
