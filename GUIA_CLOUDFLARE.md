# Guía de actualización y despliegue en Cloudflare (`feat/backend-d1-hardening-ci`)

Esta guía resume los cambios incluidos en la rama `feat/backend-d1-hardening-ci` y detalla paso a paso cómo descargarlos, probarlos en local y reflejarlos en Cloudflare sin interrumpir las licencias activas actuales.

---

## Ruta rápida

1. Descargar la rama `feat/backend-d1-hardening-ci` desde GitHub y correr las pruebas locales.
2. Crear la base **Cloudflare D1** (`titanflow-licenses`) y colocar su `database_id` en `backend-licencias/titanflow-license/wrangler.toml`.
3. Aplicar la migración SQL remota y cargar el nuevo secreto `LOOTLABS_POSTBACK_SECRET` (sin tocar `PEPPER`).
4. Desplegar ambos Workers (`titanflow-license` y `titanflow-site`) de forma manual o mediante GitHub Actions al fusionar en `main`.
5. Verificar en producción con los comandos `curl` incluidos al final.

---

## Resumen de cambios en `feat/backend-d1-hardening-ci`

| Área | Cambio principal |
| --- | --- |
| Base de datos (**D1**) | Migración de licencias, sesiones de LootLabs, checkouts/eventos de Polar y rate limits a **Cloudflare D1** (`titanflow-licenses`). Se conserva temporalmente el binding `KEYS_KV` (`921213e0aab14d809b4fb1a68236ffea`) como respaldo *read-through* para no cortar licencias ya emitidas. |
| Worker unificado (`titanflow-license`) | Sirve en un mismo origen la página pública (`/`, `/get-key`, `/index.html`), toda la API (`/api/*`), `/version` y el panel `/admin`. |
| Panel `/admin` y keys legibles | Rediseño completo con KPIs, buscador, filtros por estado/origen, acciones contextuales y persistencia de códigos legibles (`code`) para licencias de Polar, LootLabs y generación manual. |
| Worker redirector (`titanflow-site`) | Pasa a redirigir con `301` (`/`, `/get-key`, `/index.html`) hacia `titanflow-license`, conservando un proxy fallback para `/api/*` por compatibilidad con clientes previos. |
| Seguridad y contratos | `LOOTLABS_POSTBACK_SECRET` obligatorio (falla cerrado `503`/`403` si falta o no coincide), rate limits atómicos, verificación Polar `total_amount >= POLAR_PREMIUM_CENTS` y `GET /version`. |
| Macro Python | `GET_KEY_URL` en `macro-python/TitanSlayer/key_validator.py` alineada a `https://titanflow-license.titanflow-license-260.workers.dev/get-key`, más limpieza de archivos `.pyc` y logs rastreados. |
| CI/CD y entorno local | Workflow en `.github/workflows/ci.yml` (pruebas automáticas + despliegue opcional/en `main`) y servidor local sin dependencias (`npm run dev` en `backend-licencias/titanflow-license`). |

---

## 1. Descargar y revisar los cambios en local

```bash
git fetch origin
git checkout feat/backend-d1-hardening-ci
git pull origin feat/backend-d1-hardening-ci
```

### Ejecutar las pruebas automatizadas

```bash
# Backend unificado (D1 sobre node:sqlite + KV estricto)
cd backend-licencias/titanflow-license
npm run check && npm test

# Frontend redirector
cd ../../web-frontend/titanflow_project_export_TitanSlayer/titanflow-site
npm run check && npm test
```

### Levantar el servidor local (sin cuenta de Cloudflare)

```bash
cd backend-licencias/titanflow-license
npm run dev
```

Esto inicia un servidor local con SQLite en `.wrangler/local-dev.sqlite`:
- Storefront: `http://127.0.0.1:8787/get-key`
- Panel Admin: `http://127.0.0.1:8787/admin` (usuario `admin` / contraseña `admin`)
- Healthcheck: `http://127.0.0.1:8787/health`

---

## 2. Pasos obligatorios para reflejar los cambios en Cloudflare

### Paso 1 — Crear la base de datos D1 y actualizar `wrangler.toml`

Desde `backend-licencias/titanflow-license/`:

```bash
npm install
npx wrangler login        # solo si no hay sesión iniciada
npx wrangler d1 create titanflow-licenses
```

Copia el `database_id` que devuelve el comando y reemplaza `REPLACE_WITH_D1_DATABASE_ID` en [`backend-licencias/titanflow-license/wrangler.toml`](backend-licencias/titanflow-license/wrangler.toml).

### Paso 2 — Aplicar la migración SQL en D1 remoto

Desde `backend-licencias/titanflow-license/`:

```bash
npx wrangler d1 migrations apply titanflow-licenses --remote
```

### Paso 3 — Configurar secretos (atención crítica a `PEPPER`)

> [!CAUTION]
> **NO volver a cargar ni cambiar `PEPPER`.** Modificar `PEPPER` cambia los hashes SHA-256 e invalida todas las licencias activas existentes.

Carga el nuevo secreto obligatorio para LootLabs desde `backend-licencias/titanflow-license/`:

```bash
npx wrangler secret put LOOTLABS_POSTBACK_SECRET
```

Luego, en el **panel de LootLabs**, actualiza la URL de postback para enviar `?secret=<MISMO_SECRETO>` (o el header `X-Postback-Secret`). El endpoint `/api/lootlabs/postback` ahora falla cerrado (`503` si falta el secreto en Cloudflare o `403` si no coincide).

Confirma que en el Worker `titanflow-license` permanecen configurados los secretos existentes:
- `PEPPER` *(sin cambios)*
- `ADMIN_USER` y `ADMIN_PASSWORD`
- `POLAR_ACCESS_TOKEN`, `POLAR_WEBHOOK_SECRET` y `POLAR_PRODUCT_ID`

Variables opcionales (en `[vars]` de `wrangler.toml` o como secretos):
- `POLAR_PREMIUM_CENTS`: monto mínimo en centavos USD (por defecto `200`).
- `APP_LATEST_VERSION`: ya definida como `"5.15.0"` en `wrangler.toml`.
- `APP_DOWNLOAD_URL`: URL HTTPS de descarga para `GET /version`.
- `ADMIN_SHOW_CODE`: visible por defecto; usar `"off"` si se desea dejar de guardar la key legible en D1.

### Paso 4 — Desplegar ambos Workers

#### Opción A — Despliegue manual con Wrangler

1. Desplegar el Worker principal (desde la raíz del repositorio):

```bash
cd backend-licencias/titanflow-license
npx wrangler deploy
```

2. Desplegar el Worker redirector (desde la raíz del repositorio):

```bash
cd web-frontend/titanflow_project_export_TitanSlayer/titanflow-site
npm install
npx wrangler deploy
```

#### Opción B — Despliegue automático con GitHub Actions al fusionar en `main`

> El workflow duplicado `.github/workflows/deploy.yml` quedó unificado dentro de [`.github/workflows/ci.yml`](.github/workflows/ci.yml) para que un único pipeline ejecute pruebas, migraciones D1 y despliegue sin colisiones.

1. En el repositorio de GitHub (*Settings → Secrets and variables → Actions*, o dentro del environment `production`), configura:
   - `CLOUDFLARE_API_TOKEN` **(obligatorio)**, con permisos `Workers Scripts: Edit` y `D1: Edit`.
   - `CLOUDFLARE_ACCOUNT_ID` **(opcional)**, necesario solo si el token tiene acceso a más de una cuenta de Cloudflare.
2. **Antes de fusionar `feat/backend-d1-hardening-ci` en `main`**, confirma que `backend-licencias/titanflow-license/wrangler.toml` ya tiene el `database_id` real commiteado (el job `deploy` de [`.github/workflows/ci.yml`](.github/workflows/ci.yml) falla a propósito si detecta `REPLACE_WITH_D1_DATABASE_ID` o si falta `CLOUDFLARE_API_TOKEN`).
3. Al hacer `push` a `main`, GitHub Actions ejecutará las 3 suites de pruebas, aplicará las migraciones D1 y desplegará ambos Workers automáticamente. También se puede disparar manualmente desde *Actions → CI → Run workflow* marcando `deploy_production: true`.

### Paso 5 — Verificar en producción

```bash
B="https://titanflow-license.titanflow-license-260.workers.dev"
F="https://titanflow-site.titanflow-license-260.workers.dev"

curl -i "$B/health"
curl -i "$B/admin"
curl -i "$B/version"
curl -i "$F/get-key"
curl -sS "$B/get-key" | grep -E 'LootLabs|12 horas|Polar|7 días'
```

Resultados esperados:

| Endpoint | Resultado esperado |
| --- | --- |
| `GET $B/health` | HTTP `200` con `{"ok":true,"service":"titanflow-license","storage":"d1","polar":true}` |
| `GET $B/admin` | HTTP `401` sin credenciales; al iniciar sesión muestra el panel rediseñado |
| `GET $B/version` | HTTP `200` con JSON `{ "version": "5.15.0", "url": ... }` |
| `GET $F/get-key` | HTTP `301` con `Location: $B/get-key` |
| `GET $B/get-key` | HTTP `200` con las opciones de LootLabs (12 horas) y Polar (7 días) |

### Paso 6 — Limpieza opcional después de 7 días

Cuando hayan transcurrido 7 días en producción sobre D1 y las licencias antiguas almacenadas en KV hayan expirado, elimina el bloque `[[kv_namespaces]]` de `backend-licencias/titanflow-license/wrangler.toml` y vuelve a ejecutar `npx wrangler deploy`.

---

## Checklist de verificación

- [ ] Rama `feat/backend-d1-hardening-ci` descargada y pruebas locales en verde.
- [ ] Base D1 `titanflow-licenses` creada y `database_id` reemplazado en `wrangler.toml`.
- [ ] Migración `0001_initial.sql` aplicada con `--remote`.
- [ ] Secreto `LOOTLABS_POSTBACK_SECRET` configurado en Cloudflare y en el panel de LootLabs.
- [ ] Secretos existentes verificados (`PEPPER` sin modificar).
- [ ] Workers `titanflow-license` y `titanflow-site` desplegados.
- [ ] Endpoints `/health`, `/admin`, `/version` y `/get-key` verificados en producción.

---

## Referencias

- Guía técnica extendida: [web-frontend/titanflow_project_export_TitanSlayer/DEPLOY.md](web-frontend/titanflow_project_export_TitanSlayer/DEPLOY.md)
- Configuración de Wrangler (backend): [backend-licencias/titanflow-license/wrangler.toml](backend-licencias/titanflow-license/wrangler.toml)
- Migración inicial D1: [backend-licencias/titanflow-license/migrations/0001_initial.sql](backend-licencias/titanflow-license/migrations/0001_initial.sql)
- Pipeline CI/CD: [.github/workflows/ci.yml](.github/workflows/ci.yml)
