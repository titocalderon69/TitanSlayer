# TitanFlow — guía de despliegue (Polar)

Los Workers `titanflow-license` y `titanflow-site` están publicados y sus módulos actuales se verificaron contra el código de este paquete. Esta guía sirve para reproducir o actualizar el despliegue.

## URLs y binding

- Frontend: <https://titanflow-site.titanflow-license-260.workers.dev>
- Backend: <https://titanflow-license.titanflow-license-260.workers.dev>
- KV: binding `KEYS_KV` → namespace `921213e0aab14d809b4fb1a68236ffea`
- Variable del backend: `PUBLIC_BASE_URL` apunta al frontend.

## Backend — `titanflow-license`

Desde `titanflow-license/`, instalar Wrangler/las dependencias según corresponda y publicar:

```bash
npx wrangler login       # solo si la sesión no está autenticada
npx wrangler deploy
```

Secretos que deben existir en Cloudflare (introducirlos de forma interactiva; no guardarlos en archivos ni en Git):

```bash
npx wrangler secret put POLAR_ACCESS_TOKEN
npx wrangler secret put POLAR_WEBHOOK_SECRET
npx wrangler secret put POLAR_PRODUCT_ID
```

También permanecen los secretos del sistema de licencias y del panel (`PEPPER`, `ADMIN_USER`, `ADMIN_PASSWORD`). **No volver a cargar ni cambiar `PEPPER`**, porque cambiaría los hashes e invalidaría licencias existentes. No se deben publicar valores de secretos ni pasarlos al Worker del sitio.

Rutas Polar:

- `POST /api/polar/create-checkout`: crea una sesión para el producto configurado.
- `POST /api/polar/webhook`: valida Standard Webhooks sobre el cuerpo original y procesa pagos confirmados elegibles.
- `GET /api/polar/claim?checkout_id=...`: entrega la key solo cuando el checkout está pagado y validado.

El webhook admite eventos `order.paid` y `checkout.updated` con el producto esperado, `USD` y 200 centavos. La licencia Premium dura 7 días. La emisión usa una key determinista por checkout para mantener idempotencia ante reenvíos.

## Frontend — `titanflow-site`

Desde `titanflow-site/`:

```bash
npx wrangler deploy
```

El frontend llama al backend y no necesita tokens de Polar. Tras volver del checkout a `/get-key`, intenta reclamar la licencia.

## Comprobación básica

```bash
B=https://titanflow-license.titanflow-license-260.workers.dev
F=https://titanflow-site.titanflow-license-260.workers.dev

curl -i "$B/health"                 # ok:true y polar:true
curl -i "$B/admin"                  # 401 sin Basic Auth
curl -sS "$F/get-key" | grep -E 'LootLabs|12 horas|Polar|7 días'
```

Para probar la creación de una sesión (esto crea un checkout real, pero no efectúa un pago):

```bash
curl -i -X POST "$B/api/polar/create-checkout"
```

La respuesta esperada es HTTP `200`, `ok: true` y una URL HTTPS de `polar.sh` (o un subdominio autorizado de Polar). **No completar el checkout durante una prueba técnica.** Una respuesta exitosa solo demuestra la creación de la sesión; no verifica un pago ni la entrega de un webhook real.

## LootLabs y vigencias

El acceso gratuito sigue usando el checkpoint de LootLabs y emite una licencia válida por 12 horas. El backend pasa el ID de sesión solo en `puid`, que LootLabs devuelve como `click_id` en el postback. No se debe enviar el ID como `data`, campo reservado por LootLabs para destinos cifrados. Las rutas de checkpoint, callback y postback permanecen en el backend. El enlace público navega en la misma pestaña e incluye una nota sobre bloqueadores de anuncios/DNS.

## Estado probado y pendiente

Verificado el 12 de diciembre de 2026 (hora local UTC−03): `/health`, el `401` esperado de `/admin` sin credenciales, `/get-key`, los bindings y secretos por nombre, los dos módulos publicados y la creación HTTP `200` de una sesión de checkout no pagada. El clic real en el CTA gratuito siguió la redirección `302` y cargó el locker LootLabs en HTTP `200`, con la advertencia de bloqueador prevista. Los hashes SHA-256 publicados coinciden con los locales; ver `RESUMEN_TECNICO_PRODUCCION.md`.

Las 32 pruebas locales pasan. Firma y manejo de webhook están probados con eventos simulados en local, no con un pago/webhook real de Polar. La confirmación en producción de una compra, la emisión Premium posterior y la notificación real quedan pendientes hasta que se complete una transacción autorizada.
