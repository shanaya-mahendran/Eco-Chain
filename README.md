# EcoChain Lanka

EcoChain connects households with recyclables to nearby informal collectors in Sri Lanka.
A one-time code proves each handover, the household earns points, the collector sells to a
scrap yard, and verified records become anonymised recovery reports.

```
 Household PWA        Collector PWA          Web portal (desktop)
 (request, code,      (offers, route,        (yard, partner store,
  points)              verify, offline)       brand, council, admin)
        \                    |                      /
         +------------- FastAPI core ---------------+
           identity, matching, verification, points,
              pricing, redemption, reports
         /                   |                      \
   own signed tokens    PostgreSQL + PostGIS       OSRM routing
   (optional Supabase)  (SQLite in local mode)      (straight-line fallback)
                             |
                     Background worker  --->  Web Push (stubbed delivery)
```

FastAPI holds all business rules and is the only writer of business data. The three web apps
are static exports (Next.js 15 App Router, TypeScript) that talk only to the API.

## Repository layout

```
apps/
  household/   Next.js PWA: welcome, sticker activation, home, pickups, new pickup, code, rewards, profile, kiosk
  collector/   Next.js PWA: login, home (offers, availability, sync), map/route, verify (QR + PIN + sticker), prices, earnings, profile
  portal/      Next.js portal: login, /yard, /partner, /brand, /council, /admin
packages/
  ui/          Design tokens CSS, components (Button, Card, StatusBadge, TabBar, Scanner), i18n (en/si/ta), self-hosted fonts
  api-client/  Typed fetch client + response types; openapi.json and schema.d.ts generated from FastAPI
services/
  api/         FastAPI app (app/), pytest suite (tests/), pyproject.toml
  worker/      Background worker (offer timeouts, voucher expiry, settlement windows, web push stub)
db/migrations/ 0001_schema.sql, 0002_constraints.sql, 0003_rls.sql (PostgreSQL + PostGIS + RLS)
infra/         migrate.sh, nginx.conf, osrm/Dockerfile
scripts/       export_openapi.py, gen_keys.py, fetch_fonts.py, check-bundle-size.mjs, smoke_e2e.py
docker-compose.yml, .env.example, .github/workflows/ci.yml
```

## Run locally without Docker (what was actually tested)

Prerequisites: Python 3.12+ with `uv`, Node.js 20+ (tested on Node 22).

1. API (SQLite mode, DEMO seed on):
   ```bash
   cd services/api
   uv sync
   SEED_DEMO=true APP_ENV=development uv run python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
   On Windows the `uvicorn` and `pytest` shims are blocked by an Application Control policy on
   this machine; always call them as `uv run python -m uvicorn ...` / `uv run python -m pytest ...`.
   API docs: http://127.0.0.1:8000/docs, health: http://127.0.0.1:8000/api/v1/health
2. Web apps (each in its own terminal, from the repo root):
   ```bash
   npm install
   npm run dev:household   # http://localhost:3000
   npm run dev:collector   # http://localhost:3001
   npm run dev:portal      # http://localhost:3002
   ```
   Defaults: `NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1`, `NEXT_PUBLIC_COLLECTOR_URL=http://localhost:3001`.
3. Optional live smoke test of the whole core loop (activates one unused DEMO sticker per run):
   ```bash
   cd services/api && uv run python ../../scripts/smoke_e2e.py EC1-DEMO000001
   ```
   Then use another sticker (EC1-DEMO000002 … 000010) on the next run.

### DEMO accounts and data

Everything in the seed is labelled DEMO. Password for every demo account: `demo-pass-2026`.

| Role | Usernames | Where to sign in |
| --- | --- | --- |
| Admin | `demo.admin` | Portal /login |
| Scrap yard | `demo.yard1`, `demo.yard2`, `demo.yard3` | Portal /login |
| Partner store | `demo.partner1`, `demo.partner2`, `demo.partner3` | Portal /login |
| Brand | `demo.brand` | Portal /login |
| Council | `demo.council` | Portal /login |
| Collectors | `demo.collector1` … `demo.collector4` | Collector app /login |
| Households | no login: activate stickers `EC1-DEMO000001` … `EC1-DEMO000010` | Household app |

Households have no name, phone number, email or password. Activation asks for the sticker ID,
a home location on the map, language, a 4-digit redemption PIN (kiosk only) and consent. The
activation response shows a recovery code once; the household app never greets by name.

Demo flow: household `/activate` → `/pickups/new` → request → collector app shows the offer →
accept → household taps "Collector is here" → QR + PIN screen → collector `/verify` scans the QR
(or types the PIN) → points are credited; the same event synced twice is not credited twice.

## Run with Docker Compose (written, not executed here)

```bash
cp .env.example .env    # set JWT_SECRET, POSTGRES_PASSWORD, API_ROLE_PASSWORD, REPORT_HASH_SECRET, QR_PRIVATE_KEY
docker compose up --build
# optional OSRM profile: docker compose --profile osrm up
```

Services: `db` (postgis/postgis:16-3.4), `migrate` (runs `db/migrations/*.sql`, creates the
restricted role `eco_api`), `api` (:8000, connects as `eco_api`), `worker`, `household` (:3000),
`collector` (:3001), `portal` (:3002), optional `osrm`.

**This machine has no Docker and no PostgreSQL, so Compose, the SQL migrations, the PostGIS
geography columns, the 24h exclusion constraint, the append-only triggers and the RLS policies
have not been executed. They are written but unverified.**

## Quality gate

| Check | Command | Result here |
| --- | --- | --- |
| API rule tests (30 tests, SQLite compatibility mode) | `cd services/api && uv run python -m pytest tests -q` | 30 passed |
| OpenAPI drift | `cd services/api && uv run python ../scripts/export_openapi.py --check` | up to date |
| TypeScript | `npm run typecheck` (all 3 apps) | passed |
| Production build (static export) | `npm run build` | passed for household, collector, portal |
| Bundle budgets | `npm run check:bundle` | passed, see below |
| Live API smoke | `uv run python ../../scripts/smoke_e2e.py EC1-DEMO000001` | matched, accepted, code issued, credited 100 points, duplicate not credited again |
| Dev servers | `curl` every route in the 3 apps | 200 for all 22 routes |
| Browser check | Portal `/login` → `demo.admin` → `/admin/` overview, then `/council/` | loaded live data, suppression badge and record hash shown |

### Bundle budgets

`scripts/check-bundle-size.mjs` measures the **gzipped size of everything in the exported app**
(`apps/<app>/out`): JavaScript chunks, HTML, CSS, icons and the self-hosted fonts, i.e. what a
phone downloads over the wire. Fonts are already compressed (woff2) and are counted at raw size.

| App | Budget | Gzip size (enforced) | Raw size (reported) |
| --- | --- | --- | --- |
| Household | 1.00 MB | 0.73 MB — PASS | 1.68 MB |
| Collector | 2.00 MB | 0.72 MB — PASS | 1.66 MB |

The household budget is met on the wire (gzip), not on uncompressed bytes. Uncompressed is
1.68 MB because the Next.js/React runtime alone is ~550 KB and the self-hosted Sinhala + Tamil +
Latin fonts are 296 KB; getting the raw export under 1 MB would need a non-Next runtime or fewer
fonts. `BUNDLE_BUDGET=raw npm run check:bundle` reports the raw numbers.

## Milestones

| Milestone | State |
| --- | --- |
| Foundations: repo, Compose, schema, auth, roles, seed, CI | API + 30 tests + CI workflow + Compose files written and linted by use; Compose/Postgres/RLS not executed here |
| Core loop: activation → request → matching → code → verify → points | Tested (pytest + live smoke + API through browser) |
| Offline: collector queue, sync, idempotency | IndexedDB queue, WebCrypto ES256 check, sync on open/reconnect/button written; server idempotency tested; camera + offline browser use not exercised here |
| Market: yard prices, sales, commission | Tested in pytest; yard portal page built, not clicked through |
| Trust: fraud rules, admin review | Tested in pytest; admin review page built |
| Routing: ≤ 3 zones, OSRM stop order | Tested in pytest with straight-line fallback; OSRM container not run |
| Redemption: vouchers, partner portal, settlements, kiosk | Tested in pytest; app pages built |
| Analytics: brand/council dashboards, CSV + PDF | Tested in pytest; portal pages load live data in browser; PDF/CSV export buttons not clicked in the browser |
| Design + i18n + PWA | Tokens, components, fonts, en/si/ta files, manifests, service workers in place; Sinhala/Tamil are machine translations marked for review |

### Stubbed or limited

- **Web Push**: `notifications.deliver_web_push` logs and returns False (no push library installed).
- **Supabase Auth**: optional adapter behind `SUPABASE_URL` / `SUPABASE_JWT_SECRET`; not used, the
  API issues its own HS256 tokens. Not tested against a real Supabase project.
- **OSRM**: public `osrm` profile requires building a Sri Lanka extract; without it routing falls
  back to deterministic straight-line ordering and says so in the collector map.
- **Camera QR scanning**: `packages/ui/src/scanner.tsx` uses `BarcodeDetector` when present and
  falls back to jsQR; it was not exercised with a real camera in this environment. The scanner
  fallback button is labelled "Enter PIN"; QR checking with WebCrypto was not run in a browser here.
- **Translations**: si/ta files carry `_meta.machine = true` and the UI shows "Machine translation.
  A human will review it." when selected.
- **Household request form**: the API accepts up to 5 items per request; the household screen
  currently submits one material with bag size and quantity.
- **Redemption PIN brute force** is rate limited by lockout settings; the API is otherwise stateless.

## Rules → where they live → tests

| Rule | Implementation | Test |
| --- | --- | --- |
| No household name/phone/email; no SMS/WhatsApp | `models.Household`, `routers/auth.py`, `routers/household.py` | `test_core_loop.py::test_activation_needs_only_sticker_location_pin_consent` |
| Sticker QR holds only a random ID; activation returns a secret; short-lived tokens | `security.gen_sticker_code`, `hash_secret`, `create_token` | core loop + schema checks |
| One open/completed request per household per day (Asia/Colombo) | `routers/household.py`, `uq_household_request_day`, `DAY_BLOCKING_STATES` | `test_core_loop.py` |
| Collector cannot verify the same household twice in 24h | `verification.py`, PG constraint `no_double_verify_24h` | `test_offline_trust.py` |
| Never credit twice: unique client event ID | `Transaction.client_event_id` unique, `sync_events` | `test_offline_trust.py` idempotency test |
| Ledger append-only; balance = SUM(entries) | `points.add_entry`, ORM events, PG triggers/revoked grants | `test_offline_trust.py`, `test_market_reports_admin.py` |
| Each role sees only its own data; restricted DB role | `db.set_context`, `db/migrations/0003_rls.sql`, `eco_api` role | API-level role checks in tests; **RLS itself not executed** |
| Secrets from env vars, `.env.example` only | `config.py`, `.gitignore`, `.env.example` | — |
| Matching nearest active collector, decline/timeout next, radius widen then expire, atomic accept, settings | `matching.py`, `worker_tasks.py`, `settings_service.py` | `test_core_loop.py`, `test_market_reports_admin.py` |
| Code only on "Collector is here"; ES256 JWS + 4-digit PIN; 15 min; single use; lock after 5 wrong PINs; PIN hashed | `verification.issue_code`, `security.sign_qr/verify_qr`, `hash_secret` | `test_core_loop.py`, `test_offline_trust.py` |
| Offline queue, sync on reconnect/open/button, pending points, PIN online only | `apps/collector/src/lib/cc.ts`, `apps/collector/src/app/verify/page.tsx`; server `sync_events` | server side: `test_offline_trust.py`; client side not exercised |
| Server checks: code lifetime, assigned collector, 24h, GPS distance; unusual → held | `verification.verify_event` | `test_offline_trust.py` |
| No-smartphone flow: static sticker + proximity check | `verify_event` method `sticker`, `sticker_max_distance_m` | `test_offline_trust.py` |
| Points: units × effective-dated rate; bag size ×0.5/×1/×2; PET 50, HDPE 40, rigid 30, mixed 20, glass 25, metal 60, paper 15 | `points.py`, `models.WasteType`, `seed.py` | `test_core_loop.py` |
| Sales: kg × price/kg, commission 2–5%, dispute to admin | `sales.py`, `routers/yard.py`, `routers/admin.py` | `test_market_reports_admin.py` |
| Redemption: hold, single-use expiring voucher, debit on use, release on expiry | `vouchers.py`, `worker_tasks.expire_vouchers` | `test_market_reports_admin.py` |
| Reports: estimated vs weighed separate, suppress small groups, CSV + PDF, method note + record hash | `reports.py`, `routers/reports.py` | `test_market_reports_admin.py` |
| One open request per day, no CO2 figure, no e-waste, bag size + quantity, price rows with yard/Rs. per kg/distance/date, "Collector is here", "Scan my sticker" + separate "Collector log in" | `apps/household`, `apps/collector` UI | Typecheck + build + route 200 |

## Environment variables

See `.env.example`. API: `APP_ENV`, `DATABASE_URL`, `JWT_SECRET`, `JWT_TTL_MINUTES`,
`QR_PRIVATE_KEY` (PEM P-256, required in production, ephemeral dev key otherwise), `QR_KEY_ID`,
`REPORT_HASH_SECRET`, `OSRM_URL`, `OSRM_TIMEOUT_SECONDS`, `SUPABASE_URL`, `SUPABASE_JWT_SECRET`,
`VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT`, `CORS_ORIGINS`, `SEED_DEMO`,
`WORKER_INTERVAL_SECONDS`. Web: `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_COLLECTOR_URL` (household),
plus `NEXT_PUBLIC_HOUSEHOLD_URL` / `NEXT_PUBLIC_PORTAL_URL` in `.env.example`.

## CI

`.github/workflows/ci.yml`: job `api` runs the pytest suite and the OpenAPI drift check; job `web`
runs `npm ci`, regenerates `packages/api-client/src/schema.d.ts` and fails on diff, typechecks,
builds all three apps and runs the bundle-size gate.
