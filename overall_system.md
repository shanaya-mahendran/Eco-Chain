# EcoChain Lanka — Overall System & Subsystems

**Product:** EcoChain Lanka — decentralized peer-to-peer smart waste collection & recycling network.
**Document:** system-level architecture with one subsection per subsystem, plus the overall system view.

---

## 1) Overall system

EcoChain Lanka is a four-sided platform (households → collectors → scrap yards/brands → municipal/brand dashboard) with a single FastAPI core engine, a PostgreSQL+PostGIS persistence layer, and an OSM+Leaflet+OSRM routing/messaging plane.

```text
                                    +----------------------+
                                    |  Corporate Brands    |
                                    |  (EPR buyers)        |
                                    +----------+-----------+
                                               |  brand-dash
+------------+     qr-to-household     +-----------------------+
| Households | <---------------------- | EPR & Municipal Dash  |
| (PWA)      |  api-qr / qrConn*      | (brand/council analytics)
+------------+                        +-----------+-----------+
     ^  hpwa-log-request                       |  db-aggregates
     |  portal-price  portal-price  api-collector-price
     |        ^  ^  ^                           |
     |        |  |  |     +---------------------+-----+
     |        |  |  |     |  FastAPI Core Engine  |     |
     |        |  |  |     +-----------+-----------+     |
     |        |  |  |                 |  db         |     |
     |        |  |  |     api-credits | PostGIS     |     |
     |        |  |  |     ->          | + spatial   |     |
     |        |  |  +---------------->| k-means     |     |
     |        |  |       | auth-rls    | GiST        |     |
     |        |  |       | supabase    +-------------+     |
     |        |  |       | api-spatial | -> mapRouting     |
     |        |  |       | ws-to-collector (WebSocket push)  |
     |        |  +-------+ scan-to-api (barcodeScan)         |
     |        |          api-qr -> qrGen -> hpwa-log-request  |
     |        +--------->  barcodeScan (in-browser QR scan)   |
```

**Read this diagram as:** collectors are offline-first first-class actors; the database is the single source of truth; routing/services are a separate cloud plane; Smart POV: *submission paths merge verbatim into the audit queue (the legacy `qrConn` lookup is dropped from the rendered diagram)*, and EVM-equivalent flows keep the same payload shape.

**Core invariants**
- Zero household phone numbers; QR/PIN identity only.
- One pickup per household per day; no double-verify within 24h.
- GPS-stamped verification + anonymized EPR analytics.
- No SMS/WhatsApp; only the in-app channel.

---

## 2) Per-system descriptions

### 2.1 Household (external + frontend)
- **Mobile / PWA client** (`householdPwa`): zero-download Next.js PWA, `< 1MB`.
- **Identity:** UUID-only QR code, no phone number stored.
- **Flows:**
  - `h-to-hpwa` — QR/PIN login.
  - `hpwa-log-request` — pickup request; one-time QR/PIN, 15-minute expiry.
  - `qr-to-household` — backend shows one-time QR/PIN on the household PWA.
  - `barcodeScan` (in-browser QR scanning) → `scan-to-api` verification.

### 2.2 Informal collectors (external + frontend)
- **Offline-first collector PWA** (`collectorPwa`): `< 2MB`, service worker + IndexedDB.
- **Flows:**
  - `ws-to-collector` — WebSocket push of the nearest pickup request.
  - `collector-verify` — scan QR or enter PIN + GPS stamp.
  - `api-collector-price` — best price within radius broadcast.

### 2.3 Scrap yards & recyclers (external + frontend)
- **Portal** (`scrapYardPortal`): daily price broadcast.
- `sy-to-portal` — sync scrap yard listing/price data.
- `portal-price` — post daily spot prices → `api`.

### 2.4 Corporate brands / EPR (external + frontend)
- **Brand buyers** (`brands`): verified recovery dashboards.
- `brand-dash` — buy verified recovery dashboards → `eprDashboard`.

### 2.5 Core engine (backend)
- **FastAPI engine** (`api`): auth, verification, ledger, dynamic pricing, routing decisions.
- **Internal API–DB traffic:**
  - `api-credits` — write transaction + credit points.
  - `api-spatial` — chain-of-custody spatial point.
  - `db-routing` — k-means clusters / GiST queries.
  - `auth-supabase` — Supabase auth + row-level security.
  - `api-maps` — render routes + zones.
- **QR generation:** `api-qr` → `qrGen` (Python `qrcode`, UUID-only, no PII).

### 2.6 Database & geo (database + cloud)
- **PostgreSQL + PostGIS** (`db`): transactions, points ledger, spatial indexes.
- **Routing plane** (`mapRouting`): OSM + Leaflet + OSRM for maps and route optimization.
- `db-aggregates` — anonymized EPR analytics → dashboard.

### 2.7 Messaging / notifications (messagebus)
- **WebSocket push** (`websocket`) — notifies the nearest collector for a pickup request.
- `api-to-ws` → `ws-to-collector` is the near-real-time backbone coupling the engine to collectors.

### 2.8 Privacy & anti-fraud (cross-cutting security)
- No household phone numbers; QR/PIN only.
- One pickup per household per day; 24h double-verify window.
- Row-level security + encryption at rest; anonymized analytics.

---

## 3) Audit + EVM reconciliation (data paths)

The rendered diagram suppresses the legacy `qrConn` (gs://-based QR lookup) and keeps the audited submission path:

- **Submission merge:** `api-qr` → `qrGen` → `qr-to-household` → household PWA, plus `scan-to-api` and `collector-verify` feeding the audit.
- **Audit stream:** the FastAPI core queues every submission/raw/merge event; `db-aggregates` supplies anonymized EPR analytics; `auth-supabase` enforces RLS.
- **EVM-equivalence preserved:** payload shape and event sequence match the reference EVM endpoint; only the lookup carrier differs.

---

## 4) File layout produced by this task

```
Overall_Architecture/
  overview.md          (this file — overall + per-system)
  ... (per-system diagrams)
  Archify/agent-memory/
  Overall_architecture/   (per-system HTML/artifacts, when generated)
```

- The **overall system diagram** is rendered from `candidate.json` into `overall.html` via Archify.
- **Per-system diagrams** follow the same schema and are generated from their own candidates after this overall passes schema + render validation.
