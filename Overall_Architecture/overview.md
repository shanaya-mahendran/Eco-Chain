# EcoChain Lanka — System Overview

## Overall System

EcoChain Lanka is a decentralized peer-to-peer smart waste collection and recycling network for Sri Lanka. It is a four-sided platform that connects households, informal waste collectors, scrap yards and recyclers, and corporate brands through a zero-fleet, privacy-first, QR-code and lightweight PWA marketplace. The product is a localized waste logistics and compliance-tracking system whose primary monetizable output is verified chain-of-custody recovery data for Extended Producer Responsibility (EPR) compliance. Points-for-plastic is the household hook, not the core product.

The platform is designed to activate Sri Lanka's existing informal collector network instead of building a corporate fleet. Households log waste through a lightweight PWA and receive a one-time QR code or PIN; nearby active collectors get a WebSocket notification, verify the pickup by scanning or entering that code, and the system credits household points, logs the transaction with GPS, and records a spatial chain-of-custody point. Scrap yards broadcast daily spot prices; collectors choose where to sell; the platform takes a 2–5% brokerage commission. Corporate brands buy verified recovery dashboards and audit reports for EPR compliance. Municipalities can buy dump heatmaps and collection-gap analysis.

The tech stack is low-cost and near-zero-fleet by design: household and collector frontends are Next.js Progressive Web Apps; the backend is FastAPI in Python; the database is PostgreSQL with PostGIS on Supabase; maps and routing use OpenStreetMap, Leaflet, and OSRM; QR codes are server-generated with Python's qrcode library; scanning uses the browser BarcodeDetector API; notifications use WebSocket push rather than SMS or WhatsApp; and Supabase Auth handles collector usernames/passwords while households are identified only by a random QR code UUID.

The business model has four revenue streams: EPR compliance data sales to brands, 2–5% recycler brokerage fees, retail partnership points funding, and municipal data subscriptions. Year 1 targets are about 25,000 monthly pickups, 5,000 active households, 200 active collectors, 75 tonnes of plastic diverted per month, and roughly $15,000/month in EPR data revenue at maturity.

## Systems

### 1. Household Interface System

A zero-download Next.js PWA accessible from any browser. Each household has a unique random UUID QR code; no phone number, email, or personal identifier is stored. The household selects a waste type and quantity from preset volume-based icons (rice bag ≈3 kg PET, 10 bottles, grocery bag, mixed bag, etc.), submits a pickup request, and receives a one-time QR code or 4-digit PIN that expires in 15 minutes. The household can view points balance and generate a redemption voucher code for retail partners.

Static QR code stickers exist for households without smartphones; collectors scan them during scheduled rounds and points are credited automatically.

This system is the entry point for pickup requests and the household-facing points and redemption experience.

### 2. Collector Interface System

A separate lightweight Next.js PWA (under 2 MB) for informal waste collectors. It shows route-clustered nearby pickups on a map, lets the collector scan household one-time QR codes or enter PINs, records GPS-stamped verification, displays dynamic scrap yard prices, and tracks the collector's daily tally. It is offline-first: a service worker caches routes and pricing, IndexedDB stores pending verifications, and background sync uploads when connectivity returns. QR scanning can work offline through the BarcodeDetector API.

This system is the verifier and logistics worker for the platform.

### 3. Core Engine System

The central FastAPI Python backend plus PostgreSQL/PostGIS database. It handles authentication, pickup request CRUD, QR code generation, verification logic, the points ledger, transaction recording, spatial clustering and route optimization, dynamic pricing, chain-of-custody tracking, EPR data aggregation, and WebSocket push notifications to nearby collectors.

Key components inside this system:
- Spatial clustering: PostGIS finds nearby pickups, then k-means groups them into route zones using GiST spatial indexes.
- Points ledger: credits households, debits where needed, keeps per-QR-code balances.
- Dynamic pricing engine: scrap yards post daily prices; collectors query best price within delivery radius.
- Chain-of-custody and EPR aggregation: anonymized transaction data is aggregated into brand- and municipality-facing analytics.
- Verification protocol: one-time QR/PIN, 15-minute expiry, one pickup per household per day, no collector double-verification within 24 hours, GPS stamp at scan, random spot-checks.

### 4. Scrap Yard and Recycler B2B Pricing System

A B2B-facing interface where scrap yards and recyclers broadcast daily spot prices per material (e.g., PET Rs. 45/kg, HDPE Rs. 38/kg). Later phases add a recycler portal with supply forecasting and order management. The system uses the same daily_prices table that the collector dashboard reads, so pricing is hyper-local and transparent. The platform earns 2–5% brokerage commission per transaction.

### 5. Corporate Brand EPR Compliance and Analytics System

A corporate-facing dashboard and data product for brands such as Nestlé, Unilever, and Coca-Cola, and for local beverage makers, plus municipal clients. It provides verified recovery totals by material type, geographic distribution by district, chain-of-custody verification rate, GPS verification percentage, audit-report download, and review-call scheduling. Pricing is about $0.50–$2.00 per verified transaction record, with the Sri Lanka EPR market estimated at $5–10M annually. This is the primary revenue stream and the main regulatory-value output of the platform.

### 6. Retail Partnership and Points Redemption System

Retail partners such as Cargills, Keells, and Arpico fund points to drive foot traffic and loyalty. A household reaching 500 points generates a 5-digit voucher code in the PWA; the store staff enters it in a partner portal; the discount is applied; and the platform reimburses the partner monthly from EPR and brokerage revenue. Pricing is about LKR 100–500 per redeemed voucher.

### 7. Hosting, Auth, Maps, and Infrastructure System

The infrastructure and third-party services layer: Supabase for hosting, PostgreSQL/PostGIS database, and Auth; Supabase free tier at launch (500MB DB, 50K MAU) scaling to Pro and then to self-hosted PostgreSQL with Redis and read replicas; OpenStreetMap plus Leaflet for maps with no API limits; OSRM for routing; Python qrcode for QR generation; browser BarcodeDetector for scanning; WebSocket push for notifications; and no SMS/WhatsApp. Data security relies on encryption at rest, row-level security policies, minimal data collection, and anonymized analytics.

### 8. Anti-Fraud and Privacy System

Cross-cutting controls rather than a separate application: one-time QR/PIN expiry, one pickup per household per day, no double verification within 24 hours, GPS-stamped verification, random auditor spot-checks, photo option, household location anonymization for analytics, no household phone numbers, unique-per-household static QR codes with reactivation on loss, and encryption plus row-level security. This system underpins trust in the verification data that brands and municipalities buy.
