# TitanFlow — guía de despliegue (D1 + Worker unificado)

## Arquitectura unificada (same-origin)

- **Worker principal (`titanflow-license`)**: <https://titanflow-license.titanflow-license-260.workers.dev>
  - Sirve el storefront público (`/`, `/get-key`, `/index.html`), `/health`, `/version`, el panel `/admin` y toda la API (`/api/*`) bajo el mismo origen.
  - Persiste licencias, sesiones de LootLabs, checkouts/eventos de Polar y rate limits en **Cloudflare D1** (`DB`, base `titanflow-licenses`).
  - Mantiene temporalmente el binding `KEYS_KV` (`921213e0aab14d809b4fb1a68236ffea`) como fallback *read-through* para migrar automáticamente licencias activas previas sin cortar usuarios.
- **Worker de redirección (`titanflow-site`)**: <https://titanflow-site.titanflow-license-260.workers.dev>
  - Redirige con `301` (`/`, `/get-key`, `/index.html`) hacia `titanflow-license` preservando path y query strings, y mantiene proxy fallback para `/api/*` por compatibilidad con versiones anteriores del cliente.

---

## Cutover inicial a Cloudflare D1 (paso a paso)

### 1. Crear la base de datos D1

Desde `backend-licencias/titanflow-license/`:

```bash
npx wrangler login       # solo si la sesión no está autenticada
npx wrangler d1 create titanflow-licenses
```

Copiar el `database_id` devuelto y reemplazar `REPLACE_WITH_D1_DATABASE_ID` en [backend-licencias/titanflow-license/wrangler.toml](../../../backend-licencias/titanflow-license/wrangler.toml).

### 2. Aplicar la migración remota

Desde `backend-licencias/titanflow-license/`:

```bash
npx wrangler d1 migrations apply titanflow-licenses --remote
```

### 3. Configurar secretos obligatorios

> **IMPORTANTE:** **No volver a cargar ni cambiar `PEPPER`**. Cambiar `PEPPER` modifica los hashes SHA-256 e invalida todas las licencias existentes.

Verificar o cargar el secreto obligatorio nuevo para LootLabs:

```bash
npx wrangler secret put LOOTLABS_POSTBACK_SECRET
```

En el panel de LootLabs, configurar la URL de postback incluyendo `?secret=<TU_SECRETO>` (o el header `X-Postback-Secret`). El endpoint `/api/lootlabs/postback` falla cerrado (`503`) si este secreto no está definido.

Confirmar que permanecen configurados en Cloudflare:
- `PEPPER` (no rotar)
- `ADMIN_USER`, `ADMIN_PASSWORD`
- `POLAR_ACCESS_TOKEN`, `POLAR_WEBHOOK_SECRET`, `POLAR_PRODUCT_ID`

Variables opcionales en `wrangler.toml` `[vars]` o secretos:
- `POLAR_PREMIUM_CENTS` (por defecto `200`; acepta pagos `>=` este monto en centavos USD, cubriendo impuestos)
- `APP_LATEST_VERSION` (ej. `"5.15.0"`) y `APP_DOWNLOAD_URL` para `GET /version`

### 4. Desplegar ambos Workers (manual o automático por CI)

**Opción A — Despliegue automático con GitHub Actions (recomendado):**

El workflow [`.github/workflows/ci.yml`](../../../.github/workflows/ci.yml) corre los 3 suites de pruebas y despliega automáticamente a producción en cada `push` a `main` (o manualmente con `workflow_dispatch` + `deploy_production: true`), usando el entorno `production` y `concurrency: deploy-production`.

En tu repositorio de GitHub (*Settings → Secrets and variables → Actions*, o dentro del environment `production`), configurá:
- `CLOUDFLARE_API_TOKEN` (obligatorio; token con permisos `Workers Scripts: Edit` y `D1: Edit`)
- `CLOUDFLARE_ACCOUNT_ID` (opcional; solo requerido si el token tiene acceso a varias cuentas de Cloudflare)

*(Asegurate de haber reemplazado `REPLACE_WITH_D1_DATABASE_ID` en `wrangler.toml` y cargado `LOOTLABS_POSTBACK_SECRET` en Cloudflare antes del primer push a `main`).*

**Opción B — Despliegue manual desde tu máquina:**

Desde `backend-licencias/titanflow-license/`:

```bash
npx wrangler deploy
```

Desde `web-frontend/titanflow_project_export_TitanSlayer/titanflow-site/`:

```bash
npx wrangler deploy
```

### 5. Retirar `KEYS_KV` tras 7 días

Después de 7 días corridos en producción sobre D1 (cuando hayan vencido las licencias previas de KV), se puede eliminar el bloque `[[kv_namespaces]]` de `backend-licencias/titanflow-license/wrangler.toml` y volver a ejecutar `npx wrangler deploy`.

---

## Comprobación básica post-despliegue

```bash
B=https://titanflow-license.titanflow-license-260.workers.dev
F=https://titanflow-site.titanflow-license-260.workers.dev

curl -i "$B/health"                 # ok:true, storage:"d1", polar:true
curl -i "$B/admin"                  # 401 sin Basic Auth
curl -i "$B/version"                # 200 JSON si APP_LATEST_VERSION está configurada
curl -i "$F/get-key"                # 301 hacia $B/get-key
curl -sS "$B/get-key" | grep -E 'LootLabs|12 horas|Polar|7 días'
```

Para probar la creación de una sesión Polar (crea una sesión real sin efectuar pago):

```bash
curl -i -X POST "$B/api/polar/create-checkout"
```

---

## Pruebas automatizadas locales

Cada Worker tiene su propia suite autocontenida:

```bash
cd backend-licencias/titanflow-license && npm run check && npm test
cd web-frontend/titanflow_project_export_TitanSlayer/titanflow-site && npm run check && npm test
```

*(Nota: la entrega real de un webhook tras un pago real de Polar sigue requiriendo una transacción autorizada en producción).*
