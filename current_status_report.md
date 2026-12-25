# EcoChain Lanka — Current Status Report

**Generated:** 2026-12-25  
**Scope:** Full repository audit of backend (`services/`), database (`db/`), infrastructure (`infra/`, `docker-compose.yml`), shared packages (`packages/`), frontend apps (`apps/`), tooling (`scripts/`, `.github/`), and live verification checks run on this machine.

---

## Executive Summary

EcoChain Lanka has a **working end-to-end local prototype** (FastAPI core in SQLite mode + four Next.js 15 static-export web apps) covering the full core loop, offline collector queue code, scrap yard sales, voucher redemption, fraud holds/admin review, anonymised reporting, and a marketing landing site.

All automated checks currently available on this machine **pass**:
- **API tests:** 30 passed (`uv run python -m pytest tests -q`, SQLite compatibility mode; 1 Starlette deprecation warning)
- **OpenAPI drift:** `openapi.json` is up to date
- **TypeScript:** `npm run typecheck` passed across all 4 apps (`household`, `collector`, `portal`, `landing`)
- **PWA bundle budgets:** passed (`household` 0.73 MB gzip / 1.68 MB raw vs 1.00 MB budget; `collector` 0.72 MB gzip / 1.66 MB raw vs 2.00 MB budget)
- **Local runtime:** API (`:8000`), Household (`:3000`), Collector (`:3001`), Portal (`:3002`), and Landing (`:3003`) are all up and returning HTTP `200`.

However, **production readiness items are not yet executed or verified**: Docker Compose, PostgreSQL/PostGIS migrations, RLS policies, DB-level constraints/triggers, OSRM routing, Web Push delivery, Supabase Auth integration, human translation review, real-device camera/offline PWA testing, frontend automated tests, and git commit history.

---

## 1. What Is Completed (Verified Working)

### Backend Core (`services/api`)
- **Architecture & routers:** FastAPI entry point (`app/main.py`) wiring 8 routers under `/api/v1`: `auth`, `household`, `collector`, `yard`, `partner`, `reports`, `admin`, `kiosk`.
- **Core domain modules:** `matching.py`, `verification.py`, `points.py`, `sales.py`, `vouchers.py`, `reports.py`, `routing.py`, `settings_service.py`, `audit.py`, `geo.py`, `security.py`, `seed.py`, `serializers.py`, `worker_tasks.py`.
- **Privacy & identity rules:**
  - Households have no name, phone number, or email; identity uses sticker IDs, recovery codes, and a 4-digit redemption PIN (kiosk).
  - Passwords, PINs, and recovery codes are hashed with PBKDF2-SHA256 (200k iterations).
  - Short-lived HS256 JWTs issued by FastAPI.
  - ES256 JWS QR pickup payloads signed server-side (`GET /keys/qr` exposes public JWK).
- **Business invariants (tested in SQLite mode):**
  - One open/completed pickup request per household per Asia/Colombo day (`uq_household_request_day` + app check).
  - No double verification within 24 hours (checked in `verification.py`).
  - Append-only points ledger (`before_update`/`before_delete` ORM listeners); balance = `SUM(points)`.
  - Idempotent collector sync via unique `client_event_id`.
  - Effective-dated points rates & bag-size multipliers (small ×0.5, medium ×1, large ×2).
  - Matching nearest available collector, radius widening, decline/timeout fallback, and atomic accept.
  - Scrap yard sales with configurable 2–5% commission and dispute flow (`GET /admin/sales?status=`).
  - Voucher redemption lifecycle (hold → debit+release on redeem, or release on expiry).
  - Anonymised brand/council reports separating estimated vs weighed, small-group suppression, CSV/PDF export, HMAC-SHA256 record hash.
  - Unusual verification events held for admin review (distance, sync gap, clock drift, volume, impossible travel, repeated pair).
- **Verification checks passed:**
  - `pytest tests -q`: **30 passed** (`test_core_loop.py`, `test_offline_trust.py`, `test_market_reports_admin.py`)
  - `scripts/export_openapi.py --check`: **up to date**

### Frontend Apps (`apps/`) & Shared Packages (`packages/`)
- **Household PWA (`apps/household`, port `3000`):** Welcome, sticker activation (`/activate`), home (`/home`), pickups list (`/pickups`), new pickup (`/pickups/new`), QR/PIN code (`/code`), rewards/vouchers (`/rewards`), profile (`/profile`), kiosk (`/kiosk`), Leaflet location map, manifest & service worker.
- **Collector PWA (`apps/collector`, port `3001`):** Login (`/login`), home/offers/availability/sync (`/home`), map/route (`/map`), verify via QR/PIN/sticker (`/verify`), prices (`/prices`), earnings (`/earnings`), profile (`/profile`), IndexedDB offline queue & WebCrypto ES256 check, manifest & service worker.
- **Web Portal (`apps/portal`, port `3002`):** Login (`/login`) and role workspaces for `/yard`, `/partner`, `/brand`, `/council`, and `/admin`.
- **Landing Site (`apps/landing`, port `3003`):** Marketing site with `en`/`si`/`ta` locales, Tailwind v4, `/privacy`, `/terms`, `not-found`, OG image (`public/og.png`), `robots.txt`, `favicon.svg`, and Dockerfile.
- **Shared packages:**
  - `packages/ui`: design tokens, reusable components (`Button`, `Card`, `StatusBadge`, `TabBar`, `Scanner`), i18n (`en`/`si`/`ta`), self-hosted Sinhala/Tamil/Latin woff2 fonts.
  - `packages/api-client`: OpenAPI spec (`openapi.json`), generated TS types (`schema.d.ts`), typed fetch client.
- **Verification checks passed:**
  - `npm run typecheck`: **passed** for all 4 apps.
  - `npm run check:bundle`: **passed** (household `0.73 MB` gzip / `1.68 MB` raw; collector `0.72 MB` gzip / `1.66 MB` raw).
  - Live HTTP checks: all 4 apps + API returned `200`.

---

## 2. What Is Done (Written, Not Executed / Partially Verified)

These artifacts are written in the repo, but have **not** been executed or verified end-to-end in their target environment:

| Area | Files | Status & Gap |
| --- | --- | --- |
| **PostgreSQL + PostGIS migrations** | `db/migrations/0001_schema.sql`, `0002_constraints.sql`, `0003_rls.sql` | Written, **never executed** (no Docker/PostgreSQL on this machine). Geography columns, `no_double_verify_24h` exclusion constraint, append-only triggers, and RLS policies are unverified. |
| **Docker Compose stack** | `docker-compose.yml`, `infra/migrate.sh`, `infra/nginx.conf`, per-app/service `Dockerfile`s | Written for `db`, `migrate`, `api`, `worker`, `household`, `collector`, `portal`, `landing`, and optional `osrm`. **Never executed** here. |
| **Background worker** | `services/worker/worker.py` | Written for offer timeouts, voucher expiry, settlements, and push stub. Not run alongside the local dev server started today. |
| **OSRM routing integration** | `services/api/app/routing.py`, `infra/osrm/Dockerfile` | Pure-Python k-means (≤ 3 zones) + nearest-neighbour works; OSRM `/trip/v1/driving` refinement is written but unverified because no OSRM container/Sri Lanka extract is running. |
| **Supabase Auth adapter** | `services/api/app/config.py`, auth/deps code | Optional adapter behind `SUPABASE_URL` / `SUPABASE_JWT_SECRET`; untested against a real Supabase project. |
| **Collector offline & camera UX** | `apps/collector/src/app/verify/page.tsx`, `packages/ui/src/scanner.tsx`, `apps/collector/src/lib/cc.ts` | IndexedDB queue, WebCrypto ES256 verification, `BarcodeDetector` + `jsQR` fallback are written. Server idempotency is tested in pytest, but **real-device camera scanning and offline browser syncing have not been exercised**. |
| **Portal UI walkthroughs** | `apps/portal/src/app/yard`, `partner`, `brand`, `council`, `admin` | Pages build and typecheck. Per README, admin overview and council page were checked in a browser; yard, partner, admin review actions, and CSV/PDF export buttons have not all been clicked through in a browser. |
| **CI workflow** | `.github/workflows/ci.yml` | Written for `api` (pytest + OpenAPI check) and `web` (typecheck + build + bundle budgets). **Never run on GitHub** because the git repo has no commits yet and targets branch `main` (local branch is `master`). |
| **Architecture diagrams** | `overall_system.md`, `Overall_Architecture/` | Present in repo, though note drift between design docs and implementation (see Section 3). |

---

## 3. What Is Not Done (Stubs, Gaps & Known Issues)

1. **Web Push delivery is stubbed:** `services/api/app/notifications.py` (`deliver_web_push`) returns `False` because `pywebpush` is not installed and notifications are only stored in an in-process `SENT` list.
2. **Real-time WebSocket push (design vs. code gap):** `overall_system.md` describes a WebSocket push bus (`ws-to-collector`) to notify collectors; the actual backend uses REST APIs and the stubbed Web Push hook.
3. **Human translations for Sinhala (`si`) and Tamil (`ta`):** Both `packages/ui/src/locales/{si,ta}.json` and `apps/landing/src/locales/` are machine translations marked `_meta.machine: true` and require native-speaker review.
4. **Multi-item household pickup form:** The API accepts up to 5 items per request, but `apps/household/src/app/pickups/new/page.tsx` currently submits only a single material (bag size + quantity).
5. **No frontend automated tests:** There are no unit tests (Vitest/Jest) or browser E2E tests (Playwright/Cypress) for any of the 4 Next.js apps.
6. **Production config guard bug in `services/api/app/config.py` (line 66):**
   ```python
   if cfg.jwt_secret.startswith("change-me") or not cfg.qr_private_key_pem:
       raise RuntimeError("QR_PRIVATE_KEY must be set in production")
   ```
   This re-checks `jwt_secret` instead of `report_hash_secret`, so a weak default `REPORT_HASH_SECRET` (`dev-insecure-report-hash`) is not blocked in production.
7. **Git repository has zero commits:** `git log` reports no commits yet on `master`; all files are untracked. CI is configured for `branches: [main]`.
8. **Documentation drift:** `README.md` still refers to 3 web apps and does not document `apps/landing` (port `3003`, `npm run dev:landing`).
9. **Leftover temp file:** `scripts/_tmp_landing_check.mjs` is present in `scripts/`.
10. **Raw household bundle size > 1 MB:** Passes the gzipped wire-transfer budget (`0.73 MB` / `1.00 MB`), but raw exported size is `1.68 MB` due to Next.js runtime + self-hosted fonts.
11. **Minor test warning:** `StarletteDeprecationWarning` on `httpx` vs `httpx2` in `pytest`.
12. **Default `CORS_ORIGINS`:** Defaults to ports `3000,3001,3002` (does not list `3003` — harmless while landing stays static with no API calls, worth noting if it ever fetches from the API).

---

## 4. What Is Yet to Be Done (Recommended Next Steps)

### Priority 1 — Production Readiness & Infrastructure Verification
- [ ] Run `docker compose up --build` in an environment with Docker and PostgreSQL/PostGIS to verify `0001_schema.sql`, `0002_constraints.sql`, `0003_rls.sql`, `infra/migrate.sh`, `eco_api` role permissions, PostGIS geography queries, `no_double_verify_24h`, append-only triggers, and RLS policies.
- [ ] Fix the `REPORT_HASH_SECRET` production validation check in `services/api/app/config.py`.
- [ ] Generate and configure real production secrets (`JWT_SECRET`, `QR_PRIVATE_KEY` P-256 PEM, `REPORT_HASH_SECRET`, DB passwords) and persist them in a secret manager.
- [ ] Decide on `OSRM_URL`: build and host a Sri Lanka OSM extract (`infra/osrm`) or formally accept straight-line fallback for the pilot.
- [ ] Initialize git cleanly (initial commit, align `master` vs `main` branch name with `.github/workflows/ci.yml`), remove `scripts/_tmp_landing_check.mjs`, and verify CI passes on GitHub.

### Priority 2 — Real-World Feature Completion
- [ ] Exercise collector PWA on real mobile devices: camera QR scanning (`BarcodeDetector` / `jsQR`), WebCrypto ES256 offline verification, IndexedDB queue persistence, and reconnect sync.
- [ ] Click through and verify all portal screens in a browser: yard price broadcast & sale confirmation, partner voucher scan & settlement, admin fraud hold release/reject & dispute resolution, and brand/council CSV + PDF downloads.
- [ ] Implement real Web Push (`pywebpush` + VAPID keys + browser push subscription endpoints) **or** WebSocket push as designed in `overall_system.md` so collectors receive live offers without polling.
- [ ] Have native Sinhala and Tamil speakers review and approve `si.json` / `ta.json` translations across `packages/ui` and `apps/landing`, then clear `_meta.machine: true`.
- [ ] Run the background worker (`services/worker/worker.py`) alongside the API during demos/pilots to handle offer timeouts, voucher expiry, and settlements automatically.

### Priority 3 — Quality, UX & Polish
- [ ] Add multi-item support (up to 5 materials) in the household pickup request form (`apps/household/src/app/pickups/new/page.tsx`).
- [ ] Add automated frontend/E2E tests (e.g., Playwright covering household activation → pickup → collector verify → portal review) to catch UI regressions.
- [ ] Update `README.md` to include `apps/landing` (`:3003`), current test counts, and the architecture doc alignment.
- [ ] Upgrade test dependency (`httpx2`) to clear the Starlette deprecation warning.
- [ ] Optionally test the Supabase Auth adapter if Supabase will be used in production instead of API-issued HS256 JWTs.
