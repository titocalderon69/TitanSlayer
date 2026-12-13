# TitanFlow — resumen técnico de producción

**Estado verificado:** 12 de diciembre de 2026 (UTC−03).

## URLs

- Frontend: <https://titanflow-site.titanflow-license-260.workers.dev>
- Backend: <https://titanflow-license.titanflow-license-260.workers.dev>
- Health: <https://titanflow-license.titanflow-license-260.workers.dev/health>
- Panel: <https://titanflow-license.titanflow-license-260.workers.dev/admin>

## Estado en producción

| Componente | Estado observado |
|---|---|
| `titanflow-license` | Publicado; hash remoto igual al local; Polar está configurado según `/health` |
| `titanflow-site` | Publicado; hash remoto igual al local |
| LootLabs | Acceso gratuito de 12 horas; el clic probado llegó al locker con HTTP `200` |
| Polar | Sesión de checkout real creada con HTTP `200` y URL `polar.sh`; sesión no pagada |
| Panel `/admin` | Basic Auth activo; respuesta sin credenciales: `401` |
| `/get-key` | HTTP `200`; muestra LootLabs y el acceso Premium Polar, sin rastro PayPal |
| Pago/webhook real | No probado; requiere una transacción real autorizada |

SHA-256 de los módulos desplegados:

- Backend: `af57ad8c138fadaaaa081066f529fd71d79f79445e0526c304255826cc298c95`
- Frontend: `e4b3b9abf690091879cef7b505456539775fadc722c69a7ee76e055e56054ae9`

## Backend `titanflow-license`

- Verificación de licencias mediante `/api/license/verify`.
- `GET /health` informa `polar: true` cuando están configurados los tres valores requeridos.
- LootLabs:
  - `GET /api/checkpoint/lootlabs` → redirección a LootLabs y cookie `tf_session`; envía el ID de sesión solo como `puid`, no como `data`.
  - `GET|POST /api/lootlabs/postback` → confirma la sesión.
  - `GET /api/callback?provider=lootlabs` → key gratuita de 12 horas.
- Polar:
  - `POST /api/polar/create-checkout` → checkout del producto configurado; prueba de producción respondió `200`.
  - `POST /api/polar/webhook` → valida firma Standard Webhooks y el pago elegible de USD 2.00.
  - `GET /api/polar/claim?checkout_id=...` → reclama tras confirmación; si el checkout no está pagado, queda pendiente.
  - Las keys Premium tienen vigencia de 7 días y la emisión es idempotente por checkout.
- `/admin` usa Basic Auth y mantiene acciones de gestión de claves.

## Frontend `titanflow-site`

- Sitio público `/` y `/get-key` con estilo editorial marfil/negro.
- Tarjeta LootLabs: gratis por 12 horas, en la misma pestaña, con nota sobre bloqueadores de anuncios/DNS.
- Tarjeta Premium: Polar, $2.00 USD por 7 días (una semana) sin anuncios.
- Tras regresar de Polar, `/get-key` consulta el claim y muestra la key solo cuando hay pago confirmado.

## Bindings y secretos

- `KEYS_KV` → namespace `921213e0aab14d809b4fb1a68236ffea`.
- `PUBLIC_BASE_URL` → URL workers.dev del frontend.
- Secretos requeridos en el backend: `PEPPER`, `ADMIN_USER`, `ADMIN_PASSWORD`, `POLAR_ACCESS_TOKEN`, `POLAR_WEBHOOK_SECRET`, `POLAR_PRODUCT_ID`.
- Los secretos no están en el frontend. Este documento no almacena sus valores.
- **No cambiar `PEPPER`** sin una migración coordinada: los hashes de licencias dependen de él.

## Pruebas

`node test/local-test.mjs` pasa 32/32 casos, incluidos TTL de LootLabs de 12 horas y Premium de 7 días, firma simulada, claim e idempotencia. En producción, el clic desde `/get-key` siguió la redirección al locker real, que devolvió HTTP `200` y mostró la indicación de desactivar el bloqueador. También se creó una sesión de checkout sin pagarla. La emisión tras una compra y la recepción real del webhook continúan pendientes.
