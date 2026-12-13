# TitanFlow — informe de revisión y estado de producción

**Fecha de verificación:** 12 de diciembre de 2026 (UTC−03)  
**Alcance:** Workers `titanflow-license` (backend) y `titanflow-site` (sitio), migración de PayPal a Polar y conservación del acceso gratuito LootLabs.

## Resultado ejecutivo

La migración de código a Polar está publicada y verificada en los dos Workers. El backend conserva LootLabs con acceso gratuito por 12 horas y el flujo Premium crea checkouts de $2.00 USD, con licencias de 7 días cuando el pago es confirmado. La sesión de prueba creada en producción devolvió HTTP `200` y una URL válida de Polar; se dejó **sin pagar**.

La revisión no equivale a una compra completa: no se procesó un pago ni se recibió en producción un webhook de compra pagada. Esos pasos permanecen pendientes hasta una transacción real autorizada. Las pruebas de firma, emisión, claim e idempotencia realizadas hasta ahora son locales/simuladas.

## Verificaciones en Cloudflare y HTTP

| Comprobación | Resultado |
|---|---|
| Código remoto del backend vs. archivo local | SHA-256 idéntico: `af57ad8c138fadaaaa081066f529fd71d79f79445e0526c304255826cc298c95` |
| Código remoto del sitio vs. archivo local | SHA-256 idéntico: `e4b3b9abf690091879cef7b505456539775fadc722c69a7ee76e055e56054ae9` |
| `GET /health` | `ok: true`, servicio `titanflow-license`, `polar: true` |
| `GET /admin` sin credenciales | HTTP `401`, esperado por Basic Auth |
| `GET /get-key` | HTTP `200`; CTA Premium de Polar y LootLabs presentes |
| Clic real en CTA LootLabs | Navegó a `links.lootlabs.gg`; locker respondió HTTP `200` y mostró la indicación sobre el bloqueador |
| Página pública | Sin referencias PayPal ni `target="_blank"` |
| Bindings del backend | `KEYS_KV`, `PUBLIC_BASE_URL` y secretos Polar presentes por nombre; no se leyeron ni imprimieron valores secretos |
| `POST /api/polar/create-checkout` | HTTP `200`, `ok: true`, identificador de checkout y URL HTTPS de `polar.sh` |
| Pago del checkout de prueba | No realizado; no se inició ningún cobro |
| Suite local | 32/32 casos pasan |

El backend se volvió a publicar con la corrección de LootLabs. Los módulos descargados de Cloudflare coinciden byte por byte, por SHA-256, con los archivos locales indicados arriba.

## Comportamiento comprobado en el código

### LootLabs — gratuito, 12 horas

- `GET /api/checkpoint/lootlabs` inicia una sesión y redirige a LootLabs; establece `tf_session` con `HttpOnly`, `Secure` y `SameSite=Lax`.
- `GET|POST /api/lootlabs/postback` valida candidatos de sesión de LootLabs.
- `GET /api/callback?provider=lootlabs` emite una licencia válida por 12 horas tras verificar la sesión.
- El botón del sitio usa navegación en la misma pestaña. La tarjeta mantiene una nota breve sobre bloqueadores de anuncios/DNS.
- Linkvertise está deshabilitado; no aparecen referencias PayPal ni Linkvertise en el código fuente de los dos Workers.

### Polar — Premium, $2.00 USD / 7 días

- `POST /api/polar/create-checkout` envía el producto configurado y devuelve `url` más `checkout_id`. La URL de retorno usa `checkout_id={CHECKOUT_ID}`.
- `POST /api/polar/webhook` valida la firma Standard Webhooks sobre el cuerpo crudo, el producto configurado, el importe de 200 centavos y USD antes de emitir.
- Se manejan `order.paid` y `checkout.updated` cuando el pago figura confirmado. Las redeliveries no deben generar otra clave para el mismo checkout.
- `GET /api/polar/claim` entrega la clave únicamente tras confirmación de pago; un checkout no pagado queda pendiente.
- El evento webhook real y el pago no se probaron en producción en esta tarea.

### Panel `/admin`

La ruta sigue protegida por Basic Auth; la respuesta sin autenticar observada fue HTTP `401`. El panel mantiene su interfaz de gestión de licencias y la recuperación legible de claves manuales según la configuración del Worker.

## Pruebas locales

Ejecutar `node test/local-test.mjs`. Los 32 casos cubren, entre otras cosas, auth del panel, emisión y verificación de licencias, LootLabs, TTL gratuito de 12 h, rechazo de firmas inválidas o timestamps vencidos, evento Polar pagado simulado, claim, vigencia Premium de 7 días, idempotencia, monto erróneo, evento irrelevante y eliminación de claves manuales.

Las pruebas locales no sustituyen la entrega de un webhook real por Polar ni una compra pagada. No se ha afirmado que el proceso de compra completo esté probado en producción.

## Secretos y cuidado operativo

Los nombres `POLAR_ACCESS_TOKEN`, `POLAR_WEBHOOK_SECRET` y `POLAR_PRODUCT_ID` se observaron configurados en el Worker backend. Sus valores no se incluyen en este informe ni en el paquete. Los secretos `PEPPER`, `ADMIN_USER` y `ADMIN_PASSWORD` permanecen intactos. No volver a cambiar `PEPPER`, porque los hashes almacenados de las licencias dependen de él.


## Addendum — corrección de navegación LootLabs (12 de diciembre de 2026, UTC−03)

Se detectó que la URL creada por el backend añadía el ID interno de sesión tanto como `data` como `puid`. El enlace inicial respondía `302`, pero al seguirlo el locker devolvía `204` y no mostraba contenido. Se corrigió `lootUrl()` para enviar el ID únicamente en `puid`, manteniendo la cookie `tf_session` y el postback. LootLabs documenta que `puid` se devuelve como `click_id` en el postback; `data` está reservado para un destino alternativo cifrado. Fuentes: [Postback API](https://help.lootlabs.gg/en/article/postback-api-1ndz3i2/) y [Redirect API (Anti-Bypass)](https://help.lootlabs.gg/en/article/lootlabs-redirect-api-anti-bypass-9o0tky/).

El backend actualizado quedó desplegado. El clic interactivo desde `/get-key` siguió la redirección y llegó a `links.lootlabs.gg`. El locker respondió HTTP `200`, mostró contenido de LootLabs y presentó la indicación para desactivar el bloqueador. La URL llevaba `puid` y no llevaba `data`. SHA-256 publicado/local del backend corregido: `af57ad8c138fadaaaa081066f529fd71d79f79445e0526c304255826cc298c95`. Los secretos Polar, el binding `KEYS_KV` y `PUBLIC_BASE_URL` permanecieron configurados. El botón Premium sigue llamando a `POST /api/polar/create-checkout`; la comprobación del endpoint devolvió HTTP `200` y una URL de `polar.sh`, sin completar ningún pago.
