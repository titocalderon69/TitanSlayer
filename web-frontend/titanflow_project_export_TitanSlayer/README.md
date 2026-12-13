# TitanFlow — sitio, licencias y despliegue

Módulo web y documentación operativa de TitanFlow / TitanSlayer en Cloudflare Workers.

## Arquitectura actual

| Componente | Ruta en el repo | Rol |
|---|---|---|
| `titanflow-license` | `../../backend-licencias/titanflow-license/` | Worker unificado (storefront `/`, `/get-key`, `/api/*`, `/version`, `/admin`) sobre Cloudflare D1 + fallback `KEYS_KV` |
| `titanflow-site` | `titanflow-site/` | Worker de redirección `301` hacia `titanflow-license` (+ proxy `/api/*` de compatibilidad) |
| `DEPLOY.md` | `DEPLOY.md` | Guía paso a paso para crear la DB D1, aplicar migraciones, configurar secretos y desplegar |
| `INFORME_REVISION.md` | `INFORME_REVISION.md` | Registro histórico de revisión de producción (12-12-2026, previo a la migración a D1) |
| `RESUMEN_TECNICO_PRODUCCION.md` | `RESUMEN_TECNICO_PRODUCCION.md` | Snapshot histórico de producción (12-12-2026, previo a la migración a D1) |

## Ejecutar pruebas locales

Las pruebas viven dentro de cada Worker (ya no se usa `test/local-test.mjs` con rutas cruzadas):

```bash
# Backend unificado (D1 sobre node:sqlite + KV estricto)
cd ../../backend-licencias/titanflow-license
npm run check && npm test

# Frontend redirector
cd ../../web-frontend/titanflow_project_export_TitanSlayer/titanflow-site
npm run check && npm test
```

No se guardan secretos en el repositorio. Recordá **no rotar `PEPPER`** para no invalidar los hashes de licencias ya emitidas.
