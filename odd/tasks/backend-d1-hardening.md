# TitanSlayer — Backend D1 Migration, Hardening, Single-Origin & CI

Objective: Harden backend security/contracts, migrate Cloudflare KV state to Cloudflare D1 with zero-downtime KV read-through fallback, unify storefront + API on `titanflow-license`, redirect `titanflow-site`, align macro `GET_KEY_URL`, and add self-contained tests + GitHub Actions CI (no custom domain, no remote deploys).
Branch: `feat/backend-d1-hardening-ci` | Delivery strategy: `ask-on-risk` | Test runners: `npm test` (backend & frontend Workers), `unittest` (macro CI)

## Specs
- `S1`: Repo hygiene — root `.gitignore`, untrack all 21 `*.pyc` files and `macro-python/TitanSlayer/titanslayer.log`, configure `"type": "module"` and pin `"wrangler": "^4.0.0"` in both `package.json` files.
- `S2`: Cloudflare D1 migration — `migrations/0001_initial.sql` + `src/db.js` with atomic SQL for HWID binding, LootLabs session claim, Polar idempotency, webhook dedup, single-query `/admin/licenses`, and optional legacy `KEYS_KV` read-through migration (plus dual-delete on admin delete so legacy keys cannot resurrect).
- `S3`: Security & contract hardening — eliminate `expirationTtl: 30` KV bug; fail closed (`503`) if `LOOTLABS_POSTBACK_SECRET` or `DB` or `PEPPER` is missing; atomic rate limits on `/api/license/verify` (60/60s), `/api/polar/claim` (30/60s), `/api/checkpoint/lootlabs` & `/api/start-checkpoint` (20/3600s), `/api/polar/create-checkout` (20/3600s), and `/admin*` (120/60s general + 10/900s failed auth); Polar `total_amount >= expectedCents` (`POLAR_PREMIUM_CENTS`, default `200`); `GET /version` returning `{ version, url }` when `APP_LATEST_VERSION` is configured (else `404`).
- `S4`: Single-origin unification — serve `/`, `/get-key`, `/index.html` from `titanflow-license` using relative `/api/*` URLs and scrubbing `?key=` via `history.replaceState`; turn `titanflow-site` into a `301` redirector preserving path/query (keeping `/api/*` proxy fallback); update `macro-python/TitanSlayer/key_validator.py` `GET_KEY_URL` to `https://titanflow-license.titanflow-license-260.workers.dev/get-key`.
- `S5`: Self-contained tests — `backend-licencias/titanflow-license/test/worker.test.mjs` (real `node:sqlite` D1 shim + strict KV mock enforcing `expirationTtl >= 60`) and `web-frontend/titanflow_project_export_TitanSlayer/titanflow-site/test/site.test.mjs`; remove obsolete cross-repo `web-frontend/titanflow_project_export_TitanSlayer/test/local-test.mjs`.
- `S6`: Minimal CI & docs — `.github/workflows/ci.yml` running backend, frontend, and macro tests on push/PR (+ gated manual deploy job); update `DEPLOY.md` and `README.md` with exact D1 cutover instructions.

## Tasks
- `T1` (`S1`, inline): `[x]` Repo hygiene (`.gitignore`, `git rm` tracked `.pyc`/`.log`, ESM `package.json` + pinned Wrangler) — commit `4a9b785`
- `T2` (`S2`, `S3`, `S4` backend, `S5` backend, inline): `[x]` Backend D1 test suite (RED) -> D1 migration, hardening & single-origin storefront (GREEN, 59/59 PASS) — commit `312c9ca`
- `T3` (`S4` frontend/macro, `S5` frontend, inline): `[x]` Frontend redirector test (RED) -> `titanflow-site` redirector, macro `GET_KEY_URL` alignment, remove legacy `local-test.mjs` (GREEN, 5/5 PASS + key_validator OK) — commit `614c4e2`
- `T4` (`S6`, inline): `[x]` GitHub Actions CI workflow + `DEPLOY.md` & `README.md` cutover docs — commit `0226b95`
- `T5` (`S1`-`S6`, delegated read-only verifier + spot check): `[x]` Independent verification & close — `PASS` on `S1`-`S6` (59/59 backend, 5/5 frontend, `py_compile` OK)

## Log
- `L1` (2026-12-13): User request verbatim: `"hace todo menos el dominio propio"` (authorized after recommendation covering D1 migration, single-origin unification, backend security/contract hardening, repo hygiene, self-contained tests, and CI, excluding custom domain and excluding remote deploys).
- `L2` (2026-12-13): Independent verifier confirmed `S1`-`S6` PASS (`0226b95`, `614c4e2`, `312c9ca`, `4a9b785`). Note: `macro-python/TitanSlayer/tests/test_core_fixes.py` could not run locally because `numpy` is not installed in the local Python environment; it is configured to run in `.github/workflows/ci.yml`.
- `L3` (2026-12-13): User asked: `"hacelo y como puedo probar que funciona correctamente la app?"` — updated `.github/workflows/ci.yml` (`deploy` auto-triggers on push to `main` with `environment: production`, `concurrency: deploy-production`, `CI: "true"`, and Cloudflare secret guards) and updated `DEPLOY.md`.
- `L4` (2026-12-13): User asked: `"y quiero que esa seccion sea profesional xq se ve en recuadro nomas y aparte no mostraba la key"` — persisted readable `code` for LootLabs and Polar in `src/index.js` + `COALESCE` subquery in `src/db.js` (honoring `ADMIN_SHOW_CODE=off`), redesigned `adminPage` in `src/pages.js` (KPIs, search, status/source filters, responsive card table, contextual actions, toast), and verified 63/63 backend + 5/5 frontend checks PASS.
- Note: Engram mirror `odd/backend-d1-hardening/tasks` is `pending` because project `titanslayer` is not yet registered in the Engram store.
