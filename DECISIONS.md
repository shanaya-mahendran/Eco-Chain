# Decisions

Short records of the choices made while building EcoChain, with the reason for each.

## Data and database

- **SQLite compatibility mode for local tests.** This machine has no Docker or PostgreSQL, so the
  API can create its tables from the SQLAlchemy models in SQLite and the test suite runs there.
  PostgreSQL/PostGIS remains the target (`db/migrations`), but it is untested here.
- **String IDs (`varchar(36)`), float money/weights rounded in code, JSON columns, UTC
  `TypeDecorator`, varchar enums.** Chosen so the same models run on SQLite and PostgreSQL without
  dialect-specific types. Geography points are stored as lat/lng columns in the ORM and converted
  to `geography(Point,4326)` in the Postgres migrations.
- **One open/completed request per household per day** is enforced twice: application check plus a
  partial unique index `uq_household_request_day` (household_id, local_date) for blocking statuses.
  Works on both databases.
- **No double verification in 24h** is checked in `verification.py`; PostgreSQL additionally gets
  an exclusion constraint (`no_double_verify_24h`) on the migration side (not executed).
- **Points ledger is append-only** through ORM `before_update`/`before_delete` listeners in SQLite
  mode and through triggers plus revoked UPDATE/DELETE grants in PostgreSQL. Balance is always
  `SUM(points)` of the household's entries.
- **Voucher ledger shape:** creating a voucher writes `hold -X`; redeeming writes `debit -X` and
  `release +X` (net zero, balance stays reduced by the used voucher); expiry writes `release +X`.
  Every balance is still the plain sum of ledger entries.
- **Effective-dated points rates** are looked up by capture date in Asia/Colombo; each request item
  is rounded individually. Bag sizes small/medium/large multiply units by 0.5/1/2.
- **Reduction/commission rate** lives in settings (0.02–0.05); sales keep the commission row that
  was computed at confirmation time.
- **Report record hash** is HMAC-SHA256 over the report excluding `record_hash` and `generated_at`,
  so the dashboard hash equals the hash inside CSV/PDF exports.

## Access control

- **Own HS256 JWTs** (PyJWT) with short TTL. Supabase Auth is an optional adapter behind env vars
  (`SUPABASE_URL`, `SUPABASE_JWT_SECRET`, `supabase_user_id` mapping); the project does not need a
  Supabase account to run locally.
- **PBKDF2-SHA256 (200k)** for recovery codes, redemption PINs, verification PINs and passwords.
  Plain PINs are never stored (verification codes keep only a hash).
- **RLS context** is set per request (`app.user_id`, `app.role`, `app.staff_id`). The API connects
  as the restricted role `eco_api`. Brand/council report and collector sync endpoints escalate to
  an internal `system` principal only after the role check, and read explicit non-location columns
  to build aggregates.
- **Kiosk (no-smartphone) access** uses sticker ID + 4-digit redemption PIN with lockout after
  repeated wrong PINs (settings `redemption_pin_max_attempts`, `redemption_pin_lock_minutes`).

## Verification and trust

- **QR payload** is a compact ES256 JWS `{typ:"pickup", rid, cid, iat, exp, jti}`. The collector app
  checks the signature offline with WebCrypto using the cached public JWK from `GET /keys/qr`
  (raw r||s signature as WebCrypto expects). Expiry and assignment are re-checked by the server.
- **PIN verification only online.** A PIN event needs the network; a QR or sticker event can be
  queued in IndexedDB.
- **Client event IDs** (`crypto.randomUUID`) are the idempotency key; unique index on
  `transactions.client_event_id`. Replaying a synced event returns the same result with
  `duplicate: true` and writes no new ledger entry.
- **Rejected events** are stored with status `rejected` and a reason (so support and audit can see
  them). Wrong PIN attempts are tracked only on the verification-code row.
- **Unusual events** (distance, sync gap, clock drift, volume, impossible travel, repeated pair)
  become `held` for admin review instead of auto-crediting. Admin release credits points and
  writes the ledger; reject sets the request and transaction to rejected.
- **Dev QR key**: `QR_PRIVATE_KEY` from env; in non-production an ephemeral key is generated at
  start (so tokens do not survive an API restart); production refuses to start without a key.

## Matching, routing, worker

- **Matching** requires same district (setting `require_same_district`) and collector capacity ≥
  estimated load, offers to the nearest available collector in the radius, then next on
  decline/timeout, widens the radius by `radius_widen_factor` once, then expires. Accept is one
  atomic conditional update.
- **Routing**: pure-Python deterministic k-means into at most `route_max_zones` (max 3) zones,
  nearest-neighbour order inside each zone; when `OSRM_URL` answers, the order is refined with
  OSRM `/trip/v1/driving` (urllib, short timeout). The response names the engine used.
- **Worker** (`services/worker/worker.py`) runs every `WORKER_INTERVAL_SECONDS`: offer timeouts,
  voucher expiry, monthly settlements, web-push dispatch stub.
- **Web Push delivery is a stub** (`notifications.deliver_web_push`): no push library is installed;
  it logs and returns False. No real messages are sent anywhere in this project.

## Web apps

- **Next.js 15 App Router, static export** (`output: 'export'`, `trailingSlash: true`) so each app
  is plain files served by nginx behind Docker. No server runtime in the apps; FastAPI is the only
  backend. Cross-page parameters use query strings (`/code/?id=...`) instead of dynamic routes.
- **Next 15 rather than 16, React 19, plain CSS tokens** (no Tailwind). `@eco/ui` and
  `@eco/api-client` are transpiled workspaces.
- **Leaflet and the QR encoder are loaded dynamically** where possible and map tiles come from
  OpenStreetMap at runtime; map pages in the PWAs work offline only for cached shells.
- **Bundle budgets are enforced on gzipped size of the exported app** (what the phone downloads),
  with raw size printed for transparency. Household 0.73 MB gzip / 1.68 MB raw against 1 MB;
  collector 0.72 MB gzip / 1.66 MB raw against 2 MB. The raw household export cannot be under
  1 MB with the Next.js runtime (~550 KB) plus 296 KB of self-hosted fonts. Set
  `BUNDLE_BUDGET=raw` to gate raw bytes instead.
- **Household request screen submits one material** (bag size + bags) per request even though the
  API accepts up to five items. Kept simple for the first version; the API is unchanged.
- **Collector QR capture** allows an optional material/bag/quantity correction; without it the
  server uses the household's request items. Sticker (no-smartphone) capture always requires items
  because there is no request.
- **Household home auto-issues a code** when the household opens `/code` for an accepted request
  without a stored code, so the QR screen still works after a reload.
- **PWA service workers** cache the app shell and same-origin assets (network first, fallback to
  cache); API calls and map tiles always go to the network. Icons are SVG.
- **Portal admin needs a list of disputed sales to resolve**, so `GET /admin/sales?status=` was
  added to the API (admin role only) and covered by a pytest assertion.
- **Sinhala/Tamil translations are machine translations**, flagged in the locale files
  (`_meta.machine: true`, `_meta.review`) and shown with a notice in the language picker.

## Process and tooling

- **`uv run python -m pytest` / `-m uvicorn`**: the `pytest.exe`/`uvicorn.exe` shims are blocked by
  an Application Control policy on this Windows machine; running them as modules works.
- **No commits, pushes, deployments or external accounts** were made. `.env.example` holds the
  variable names with placeholder values only.
