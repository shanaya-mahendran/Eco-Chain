# EcoChain Lanka — System Architecture Overview

**Product:** EcoChain Lanka — a decentralized, peer-to-peer smart waste collection and recycling network for Sri Lanka.
**Purpose of this document:** describe the overall system and each of its eight systems *before* the architectural diagrams are generated. Each section ends with the diagram that renders it.
**Sources:** `EcoChain - Project Proposal.pdf` (Part 3: Solution Architecture, Part 5: Technology Stack) and `Submission 03.pdf`.
**Diagrams:** interactive HTML, generated with [Archify](https://github.com/tt-a1i/archify) from the JSON sources in `../sources/` — open any file in `../diagrams/` in a browser.

---

## Diagram index

| # | Diagram | System | Source |
|---|---------|--------|--------|
| 00 | [Overall System](../diagrams/00-overall-system.html) | Whole platform | `sources/00-overall-system.architecture.json` |
| 01 | [Household Interface](../diagrams/01-household-interface.html) | §2.1 Household Interface System | `sources/01-household-interface.architecture.json` |
| 02 | [Collector Interface](../diagrams/02-collector-interface.html) | §2.2 Collector Interface System | `sources/02-collector-interface.architecture.json` |
| 03 | [Core Engine](../diagrams/03-core-engine.html) | §2.3 Core Engine System | `sources/03-core-engine.architecture.json` |
| 04 | [Scrap Yard B2B Pricing](../diagrams/04-scrap-yard-pricing.html) | §2.4 Scrap Yard & Recycler B2B Pricing System | `sources/04-scrap-yard-pricing.architecture.json` |
| 05 | [EPR Compliance & Analytics](../diagrams/05-epr-analytics.html) | §2.5 Corporate Brand EPR Compliance & Analytics System | `sources/05-epr-analytics.architecture.json` |
| 06 | [Retail Redemption](../diagrams/06-retail-redemption.html) | §2.6 Retail Partnership & Points Redemption System | `sources/06-retail-redemption.architecture.json` |
| 07 | [Hosted Infrastructure](../diagrams/07-hosted-infrastructure.html) | §2.7 Hosting, Auth, Maps & Infrastructure System | `sources/07-hosted-infrastructure.architecture.json` |
| 08 | [Anti-Fraud & Privacy](../diagrams/08-anti-fraud-privacy.html) | §2.8 Anti-Fraud & Privacy System | `sources/08-anti-fraud-privacy.architecture.json` |

---

## 1. Overall System

EcoChain Lanka is a **four-sided platform** — households → collectors → scrap yards/recyclers → corporate brands and municipalities — joined by one **FastAPI core engine** over a **PostgreSQL + PostGIS** database, with an **OpenStreetMap/Leaflet/OSRM** routing plane and **WebSocket push** notifications instead of SMS or WhatsApp.

The product is not "points for plastic": it is a **localized waste-logistics and compliance-tracking system**. The household incentive is the hook; the monetizable output is **verified chain-of-custody recovery data** for Extended Producer Responsibility (EPR) compliance. The platform builds **zero fleet** (it activates Sri Lanka's existing informal collector network) and **zero hardware** (visual verification + QR/PIN double confirmation instead of scales or sensors).

**Actors**

- **Households** — log waste through a privacy-preserving Next.js PWA; identified only by a random UUID QR code. No phone number, email, or personal identifier is ever stored.
- **Informal collectors** — offline-first Next.js PWA (< 2 MB): route-clustered pickups, QR/PIN verification, GPS stamping, daily tallies, scrap-yard price board.
- **Scrap yards & recyclers** — post daily spot prices per material through a simple web form; collectors then choose where to sell.
- **Corporate brands & municipalities** — buy verified recovery dashboards and audit reports (EPR compliance, dump heatmaps) from anonymized transaction data.

**Core invariants**

- Zero household phone numbers; QR / PIN identity only.
- One pickup request per household per day; a collector cannot verify the same household twice within 24 hours.
- One-time QR/PIN codes expire in 15 minutes.
- Every verification is GPS-stamped; analytics use anonymized household locations.
- No SMS / WhatsApp — notifications are WebSocket push to the collector PWA only.

**Main data flow** — the household opens the PWA, logs waste (preset volume icons) and receives a one-time QR/PIN. The request goes to the FastAPI backend, which writes it to PostgreSQL with PostGIS location data. A WebSocket push notifies the nearest active collector. The collector visually verifies the waste, scans the QR or enters the PIN; the backend then writes a transaction record, credits household points, updates the collector's daily tally, and records a spatial chain-of-custody point. Scrap-yard prices flow in through the pricing engine and out to the collector dashboard; anonymized transactions aggregate into the EPR dashboards.

**Technology stack**

| Layer | Technology |
|---|---|
| Household frontend | Lightweight Next.js PWA (< 1 MB) |
| Collector frontend | Offline-first Next.js PWA (< 2 MB) |
| API layer | FastAPI (Python), async RESTful services |
| Database | PostgreSQL + PostGIS (Supabase), GiST spatial indexes |
| Routing / maps | OpenStreetMap + Leaflet, OSRM |
| QR generation | Python `qrcode` (UUID only, server-side) |
| QR scanning | Browser `BarcodeDetector` API |
| Auth | Supabase Auth (collectors: username/password; households: QR code ID) |
| Hosting | Supabase free tier → Pro → self-hosted PostgreSQL + Redis + read replicas |
| Messaging | WebSocket push (no SMS/WhatsApp) |

**Reading the overall diagram:** the horizontal main path is the pickup journey (household → core engine → collector → verification → ledger); stores and second entrances hang above/below; the trust boundary frame around auth/RLS marks where identity and row-level security are enforced.

---

## 2. The Systems

### 2.1 Household Interface System

**Purpose:** the zero-download, privacy-first entry point for pickup requests and the household-facing points experience.

**Components**

- **Household PWA (Next.js, < 1 MB):** opens from any browser link; works offline for logging and syncs later.
- **QR identity:** each household receives a unique random-UUID QR sticker; the QR encodes no personal information.
- **Static QR sticker:** for households without smartphones — the collector scans it during scheduled rounds and points are credited directly.
- **Preset volume icons** instead of scales: Rice Bag ≈ 3 kg PET, 10 Bottles ≈ 0.4 kg, Grocery Bag ≈ 1 kg, Mixed Bag ≈ 2 kg.

**Key flows**

1. Household opens the PWA link and enters/scans its QR code ID (or opens the saved PWA).
2. Selects waste type and quantity with preset icons and submits a pickup request.
3. The core engine issues a **one-time QR code (or 4-digit PIN)** displayed on screen, expiring in **15 minutes**.
4. The collector scans the one-time code (or the static sticker) and the pickup is verified.
5. Points are credited to the household's QR code ID; the PWA shows the balance and can generate a **5-digit redemption code** for partner stores.

**Boundary note:** no phone number, email, or personal identifier is stored; the backend never exposes household identity to collectors — only the one-time code and volume preset.

**Diagram:** [Household Interface](../diagrams/01-household-interface.html)

---

### 2.2 Collector Interface System

**Purpose:** the verifier and logistics tool for the informal collector network — offline-first so it works on 2G/3G for a full shift.

**Components**

- **Collector PWA (Next.js, < 2 MB):** route-clustered nearby pickups on a map, QR/PIN verification, daily tally, dynamic price board.
- **Service worker:** caches route data, pricing table, and pending verifications.
- **IndexedDB:** stores QR scan results, GPS coordinates, and timestamps while offline.
- **Background sync:** uploads pending verifications when connectivity is restored (works offline up to 8 hours).
- **BarcodeDetector API:** in-browser QR scanning that works offline, no native app or scanner hardware.

**Key flows**

1. A WebSocket push notifies the nearest active collector of a new pickup request.
2. The collector sees route-clustered pickups (PostGIS proximity + k-means zones) and the best scrap-yard price within delivery radius.
3. On arrival: visual verification of the waste, then scan the one-time QR code or enter the PIN.
4. The app records the scan **with a GPS stamp** and the pickup is added to the daily tally.
5. If offline, the verification is queued in IndexedDB and background-synced later; the 24-hour double-verify rule is enforced on sync.

**Performance targets:** first load < 3 s on 3G, total size < 2 MB, offline up to 8 hours, battery drain under 5% per 4-hour shift.

**Diagram:** [Collector Interface](../diagrams/02-collector-interface.html)

---

### 2.3 Core Engine System

**Purpose:** the central FastAPI engine and PostgreSQL/PostGIS store — auth, verification, ledger, pricing, spatial clustering, chain-of-custody, and EPR aggregation.

**Components / responsibilities**

- **Request & verification API:** pickup request CRUD, one-time QR/PIN issuance (Python `qrcode`), the dual-confirmation protocol, and the anti-fraud rules (15-minute expiry, one request/day, 24-hour double-verify block).
- **Points ledger:** credits points to a household's QR code ID; keeps per-code balances; consumption happens through retail redemption.
- **Spatial clustering:** PostGIS finds nearby pickups, then k-means groups them into **three route zones**; GiST indexes with bounding-box pre-filtering keep queries fast.
- **Dynamic pricing engine:** stores scrap-yard daily bids in `daily_prices`; answers "best price within delivery radius" with PostGIS distance.
- **Chain-of-custody:** every verified pickup writes a spatial point (GPS + timestamp + material) tracing household → collector → recycler.
- **EPR aggregation:** anonymized transaction data aggregates into brand- and municipality-facing analytics.
- **WebSocket push:** notifies the nearest active collector's PWA of a new pickup.

**Core tables**

| Table | Columns |
|---|---|
| `households` | `id` (UUID), `qr_code_id` (UUID, unique), `location`, `total_points`, `created_at` — no phone number |
| `collectors` | `id` (UUID), `username`, `password_hash`, `current_location`, `daily_pickups`, `is_active` |
| `transactions` | `id`, `household_id`, `collector_id`, `waste_type`, `units`, `points_awarded`, `qr_verified`, `gps_lat`, `gps_lng`, `created_at` |
| `scrap_yards` | `id`, `name`, `contact_person`, `location`, `materials_accepted` |
| `daily_prices` | `id`, `scrap_yard_id`, `material_type`, `price_per_kg`, `effective_date` |

**Diagram:** [Core Engine](../diagrams/03-core-engine.html)

---

### 2.4 Scrap Yard & Recycler B2B Pricing System

**Purpose:** turn reward values into a transparent, hyper-local free market — scrap yards broadcast, collectors choose the best price.

**Components**

- **Scrap yard web form / portal:** yards post daily spot prices per material (e.g., PET Rs. 45/kg, HDPE Rs. 38/kg).
- **`daily_prices` store:** one row per yard × material × effective date, kept in the same database the collector dashboard reads.
- **Best-price query:** PostGIS distance calculation over the collector's delivery radius.
- **Brokerage:** the platform earns a 2–5% commission per transaction; later phases add a recycler portal with supply forecasting and order management.

**Key flows**

1. Scrap yard posts today's prices through the form.
2. The platform validates and stores them with an effective date.
3. The collector PWA shows real-time prices; the collector queries the best price within delivery radius.
4. Material flows to the chosen yard; the transaction (and its chain-of-custody point) is recorded in the ledger.

**Diagram:** [Scrap Yard B2B Pricing](../diagrams/04-scrap-yard-pricing.html)

---

### 2.5 Corporate Brand EPR Compliance & Analytics System

**Purpose:** the primary revenue product — sell *verified* recovery data that brands and municipalities can trust and audit.

**Components**

- **Analytics API:** aggregates anonymized transactions into recovery totals by material, district, and period.
- **Anonymized aggregate store:** built from `transactions` with household locations anonymized; no personal identifiers.
- **Brand dashboard:** verified recovery totals by material type, geographic distribution by district, chain-of-custody verification rate, GPS-verification percentage.
- **Audit exports:** audit-report download and review-call scheduling for EPR filings.
- **Municipal view:** dump heatmaps and collection-gap analysis.

**Key flows**

1. Verified pickups accumulate as anonymized chain-of-custody records.
2. The analytics API aggregates them by material / district / period.
3. The dashboard (and downloadable audit report) exposes verified totals plus verification-rate metrics.
4. Brands pay **$0.50–$2.00 per verified transaction record**; this is the main monetization of the platform.

**Diagram:** [EPR Compliance & Analytics](../diagrams/05-epr-analytics.html)

---

### 2.6 Retail Partnership & Points Redemption System

**Purpose:** close the household incentive loop — points become discounts at partner stores, funded by retail partners and reimbursed from platform revenue.

**Components**

- **Voucher generator (household PWA):** at 500 points the household generates a **5-digit voucher code**.
- **Voucher service (core engine):** issues, validates, and marks codes redeemed; ties each code to a household QR code ID (no personal data).
- **Partner portal:** store staff enter the voucher code and apply the discount.
- **Reimbursement:** the platform reimburses the partner monthly from EPR and brokerage revenue (about LKR 100–500 per redeemed voucher).
- **Partners:** Cargills, Keells, Arpico and similar chains, plus community kiosks.

**Key flows**

1. Household reaches the points threshold in the PWA and generates a voucher code.
2. Store staff enter the code in the partner portal.
3. The voucher service validates it against the ledger and marks it redeemed.
4. The discount is applied at the till; the platform settles with the partner monthly.

**Diagram:** [Retail Redemption](../diagrams/06-retail-redemption.html)

---

### 2.7 Hosting, Auth, Maps & Infrastructure System

**Purpose:** the near-zero-cost infrastructure layer that keeps the platform free to run at launch and gives it a clear scaling path.

**Components**

- **Supabase (hosting):** free tier at launch (500 MB DB, 50 K MAU, 5 GB egress) → Pro at $25/month (8 GB, 250 GB egress) → self-hosted PostgreSQL + Redis + read replicas and a CDN for PWA assets at 500,000+ pickups/month.
- **PostgreSQL + PostGIS:** relational + spatial store with GiST indexes.
- **Supabase Auth:** username/password for collectors; QR code ID for households; row-level security policies.
- **OpenStreetMap + Leaflet:** maps with no API key or usage limits.
- **OSRM:** open-source routing, self-hostable, no API key.
- **Python `qrcode`:** server-side generation of unique QR codes (UUID only).
- **BarcodeDetector API:** in-browser scanning, no native dependencies.
- **WebSocket push:** the messaging plane — no SMS gateway, no WhatsApp.

**Scaling path**

| Phase | Infrastructure | Capacity |
|---|---|---|
| 1 — MVP | Supabase free tier: 500 MB DB, 2 GB bandwidth | ~5,000 pickups/month |
| 2 — Growth | Supabase Pro: 8 GB DB, 250 GB egress | ~50,000 pickups/month |
| 3 — Scale | Self-hosted PostgreSQL + Redis + read replicas, CDN for PWA assets | 500,000+ pickups/month |

**Diagram:** [Hosted Infrastructure](../diagrams/07-hosted-infrastructure.html)

---

### 2.8 Anti-Fraud & Privacy System

**Purpose:** cross-cutting controls that make the verification data trustworthy enough for brands and municipalities to buy — and make the platform privacy-safe for households.

**Verification controls (fraud)**

- One-time QR/PIN **expires in 15 minutes**.
- **One pickup request per household per day.**
- A collector **cannot verify the same household twice within 24 hours**.
- **GPS-stamped verification** using the collector's location at scan time.
- **Random spot-checks by platform auditors** and an optional photo.

**Privacy controls**

- No phone numbers, emails, or personal identifiers for households — QR code ID only.
- Analytics use **anonymized household locations**.
- Households consent only to sale of anonymized data.
- Encryption at rest + **row-level security** policies on Supabase.
- QR code loss → a new sticker is issued and the old code is deactivated.

**Key flows**

1. A verification request hits the gate: code validity, expiry, daily limits, 24-hour rule.
2. Location accuracy is checkpointed against the collector's GPS stamp.
3. Random spot-checks and photo evidence sample the stream.
4. Only anonymized, verified records continue to the ledger, chain-of-custody, and EPR analytics.

**Diagram:** [Anti-Fraud & Privacy](../diagrams/08-anti-fraud-privacy.html)

---

## 3. Folder layout

```
Overall_Architecture/
├── docs/         ← this document (read first), plus the older draft notes
├── diagrams/     ← generated interactive HTML diagrams (open in a browser)
├── sources/      ← Archify JSON sources for every diagram (editable)
├── work/         ← extracted text, validation receipts, repair evidence (working files)
└── tools/        ← Archify checkout (github.com/tt-a1i/archify) used to render
```

To regenerate any diagram after editing its JSON source:

```bash
cd Overall_Architecture
node tools/archify/archify/bin/archify.mjs finalize architecture sources/<name>.architecture.json diagrams/<name>.html --quality showcase --json --out-dir work/<name>
```
