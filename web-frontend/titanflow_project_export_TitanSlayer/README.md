# TitanFlow — paquete de producción Polar

Paquete actualizado para la migración de PayPal a Polar. Incluye el backend y el frontend desplegados en Cloudflare Workers, documentación de publicación y pruebas locales.

## Contenido

| Archivo | Descripción |
|---|---|
| `titanflow-license/` | Backend de licencias, LootLabs, checkout/webhook/claim Polar y panel `/admin` |
| `titanflow-site/` | Sitio público y página `/get-key` |
| `INFORME_REVISION.md` | Revisión y comprobaciones de producción |
| `DEPLOY.md` | Configuración, comandos de despliegue y pruebas |
| `RESUMEN_TECNICO_PRODUCCION.md` | Arquitectura, bindings y estado operativo |
| `test/local-test.mjs` | 32 pruebas locales ejecutables con Node.js |

## Estado de producción verificado

- `titanflow-license` y `titanflow-site` están publicados en Cloudflare Workers.
- Se descargó el código desplegado desde Cloudflare y los SHA-256 coinciden exactamente con los archivos locales de este paquete.
- `/health` responde `{"ok":true,"service":"titanflow-license","polar":true}`; `/admin` sin credenciales devuelve `401`, como corresponde; `/get-key` devuelve `200`.
- El clic en «Continuar con LootLabs» llegó al locker real en `links.lootlabs.gg`. La URL lleva `puid` para el postback y no incluye `data`; el locker mostró la advertencia de bloqueador de anuncios.
- El frontend conserva LootLabs gratis por 12 horas y el botón Premium de Polar por $2.00 USD / 7 días. La página comprobada no contiene referencias PayPal ni enlaces que abran otra pestaña.
- `POST /api/polar/create-checkout` creó una sesión real y respondió HTTP `200` con `ok: true` y una URL de `polar.sh`. La sesión quedó sin pagar.
- La suite local completó **32/32 pruebas** (`node test/local-test.mjs`), incluyendo verificación de firmas simuladas, idempotencia, emisión Premium y vigencias de 12 horas / 7 días.

La prueba de checkout no realizó ningún cobro. La entrega real del webhook de Polar y la emisión tras una compra pagada quedan pendientes hasta completar una compra real; no se presentan como verificadas en producción.

## Ejecutar las pruebas locales

```bash
node test/local-test.mjs
```

No se incluyen valores de secretos en este paquete. No volver a cargar ni cambiar `PEPPER`: hacerlo invalidaría las licencias cuyos hashes ya están almacenados.
