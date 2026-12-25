-- 0001_schema.sql — EcoChain schema for PostgreSQL + PostGIS.
-- Re-runnable. The API connects as the restricted role eco_api (see 0003_rls.sql).
-- Column names and types match services/api/app/models.py.

CREATE SCHEMA IF NOT EXISTS extensions;
CREATE EXTENSION IF NOT EXISTS postgis WITH SCHEMA extensions;
CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA extensions;

CREATE TABLE IF NOT EXISTS schema_migrations (
  version text PRIMARY KEY,
  applied_at timestamptz NOT NULL DEFAULT now()
);

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'eco_api') THEN
    CREATE ROLE eco_api LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
  END IF;
END
$$;

CREATE TABLE IF NOT EXISTS organisations (
  id varchar(36) PRIMARY KEY,
  name text NOT NULL,
  type varchar(20) NOT NULL CHECK (type IN ('platform','yard','partner','brand','council')),
  district text,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS staff_users (
  id varchar(36) PRIMARY KEY,
  org_id varchar(36) REFERENCES organisations(id),
  yard_id varchar(36),
  partner_id varchar(36),
  username varchar(80) NOT NULL UNIQUE,
  email varchar(160) NOT NULL UNIQUE,
  password_hash text NOT NULL,
  role varchar(20) NOT NULL CHECK (role IN ('admin','yard','brand','council','partner')),
  display_name text NOT NULL,
  active boolean NOT NULL DEFAULT true,
  supabase_user_id varchar(64) UNIQUE,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS collectors (
  id varchar(36) PRIMARY KEY,
  username varchar(80) NOT NULL UNIQUE,
  email varchar(160) NOT NULL UNIQUE,
  password_hash text NOT NULL,
  display_name text NOT NULL,
  vehicle_type varchar(20) NOT NULL CHECK (vehicle_type IN ('foot','bike','handcart','three_wheeler','van')),
  capacity_kg double precision NOT NULL DEFAULT 50,
  district text NOT NULL,
  lat double precision,
  lng double precision,
  location geography(Point,4326),
  active boolean NOT NULL DEFAULT true,
  available boolean NOT NULL DEFAULT false,
  supabase_user_id varchar(64) UNIQUE,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

-- Households have no name, phone number or email column by design.
CREATE TABLE IF NOT EXISTS households (
  id varchar(36) PRIMARY KEY,
  status varchar(16) NOT NULL DEFAULT 'active' CHECK (status IN ('active','suspended')),
  language varchar(5) NOT NULL DEFAULT 'en' CHECK (language IN ('en','si','ta')),
  lat double precision NOT NULL,
  lng double precision NOT NULL,
  location geography(Point,4326),
  district text NOT NULL,
  ward text NOT NULL DEFAULT 'Unspecified',
  recovery_code_hash text NOT NULL,
  redemption_pin_hash text NOT NULL,
  pin_failures integer NOT NULL DEFAULT 0,
  pin_locked_until timestamptz,
  consent_at timestamptz NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

-- The sticker holds a random ID only.
CREATE TABLE IF NOT EXISTS qr_stickers (
  id varchar(36) PRIMARY KEY,
  code varchar(32) NOT NULL UNIQUE,
  household_id varchar(36) REFERENCES households(id),
  status varchar(12) NOT NULL DEFAULT 'unused' CHECK (status IN ('unused','active','revoked')),
  activated_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS waste_types (
  id varchar(36) PRIMARY KEY,
  code varchar(32) NOT NULL,
  category varchar(16) NOT NULL,
  name_en text NOT NULL,
  unit_label text NOT NULL DEFAULT 'bag',
  estimated_kg_per_unit double precision NOT NULL,
  points_per_unit integer NOT NULL,
  effective_from date NOT NULL,
  effective_to date,
  active boolean NOT NULL DEFAULT true,
  UNIQUE (code, effective_from)
);

CREATE TABLE IF NOT EXISTS pickup_requests (
  id varchar(36) PRIMARY KEY,
  household_id varchar(36) NOT NULL REFERENCES households(id),
  status varchar(16) NOT NULL DEFAULT 'requested'
    CHECK (status IN ('requested','offered','accepted','code_issued','verified','credited','cancelled','expired','held','rejected')),
  local_date date NOT NULL,
  requested_at timestamptz NOT NULL DEFAULT now(),
  offered_collector_id varchar(36) REFERENCES collectors(id),
  offered_at timestamptz,
  offer_expires_at timestamptz,
  declined_collector_ids json NOT NULL DEFAULT '[]',
  widen_level integer NOT NULL DEFAULT 0,
  assigned_collector_id varchar(36) REFERENCES collectors(id),
  accepted_at timestamptz,
  code_issued_at timestamptz,
  verified_at timestamptz,
  completed_at timestamptz,
  cancelled_at timestamptz,
  expired_at timestamptz,
  reject_reason text,
  items json NOT NULL,
  area_district text,
  area_ward text,
  lat double precision NOT NULL,
  lng double precision NOT NULL,
  location geography(Point,4326)
);

CREATE TABLE IF NOT EXISTS verification_codes (
  id varchar(36) PRIMARY KEY,
  request_id varchar(36) NOT NULL REFERENCES pickup_requests(id),
  collector_id varchar(36) NOT NULL REFERENCES collectors(id),
  pin_hash text NOT NULL,
  issued_at timestamptz NOT NULL,
  expires_at timestamptz NOT NULL,
  attempts integer NOT NULL DEFAULT 0,
  locked boolean NOT NULL DEFAULT false,
  used_at timestamptz,
  invalidated_at timestamptz
);

CREATE TABLE IF NOT EXISTS transactions (
  id varchar(36) PRIMARY KEY,
  request_id varchar(36) REFERENCES pickup_requests(id),
  household_id varchar(36) NOT NULL REFERENCES households(id),
  collector_id varchar(36) NOT NULL REFERENCES collectors(id),
  method varchar(8) NOT NULL CHECK (method IN ('qr','pin','sticker')),
  client_event_id varchar(64) NOT NULL UNIQUE,
  status varchar(10) NOT NULL CHECK (status IN ('credited','held','rejected')),
  captured_at timestamptz NOT NULL,
  received_at timestamptz NOT NULL DEFAULT now(),
  lat double precision,
  lng double precision,
  location geography(Point,4326),
  accuracy_m double precision,
  distance_m double precision,
  sticker_id varchar(36) REFERENCES qr_stickers(id),
  code_id varchar(36) REFERENCES verification_codes(id),
  fraud_reasons json NOT NULL DEFAULT '[]',
  reason text,
  points_awarded integer NOT NULL DEFAULT 0,
  reviewed_by varchar(36),
  reviewed_at timestamptz,
  review_note text,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS transaction_items (
  id varchar(36) PRIMARY KEY,
  transaction_id varchar(36) NOT NULL REFERENCES transactions(id),
  waste_type_id varchar(36) NOT NULL REFERENCES waste_types(id),
  bag_size varchar(8) NOT NULL CHECK (bag_size IN ('small','medium','large')),
  bags integer NOT NULL CHECK (bags > 0),
  units double precision NOT NULL,
  estimated_kg double precision NOT NULL,
  points integer NOT NULL
);

-- Append-only. Balance = SUM(points). Correct with new rows, never edits.
CREATE TABLE IF NOT EXISTS points_ledger (
  id varchar(36) PRIMARY KEY,
  household_id varchar(36) NOT NULL REFERENCES households(id),
  entry_type varchar(12) NOT NULL CHECK (entry_type IN ('credit','hold','release','debit','reversal','adjustment')),
  points integer NOT NULL,
  transaction_id varchar(36) REFERENCES transactions(id),
  voucher_id varchar(36),
  note text,
  created_by varchar(80),
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS scrap_yards (
  id varchar(36) PRIMARY KEY,
  name text NOT NULL,
  district text NOT NULL,
  lat double precision NOT NULL,
  lng double precision NOT NULL,
  location geography(Point,4326),
  accepted_materials json NOT NULL DEFAULT '[]',
  commission_rate double precision,
  active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS daily_prices (
  id varchar(36) PRIMARY KEY,
  yard_id varchar(36) NOT NULL REFERENCES scrap_yards(id),
  waste_type_id varchar(36) NOT NULL REFERENCES waste_types(id),
  price_per_kg double precision NOT NULL CHECK (price_per_kg > 0),
  effective_date date NOT NULL,
  published_at timestamptz NOT NULL DEFAULT now(),
  published_by varchar(36),
  UNIQUE (yard_id, waste_type_id, effective_date)
);

CREATE TABLE IF NOT EXISTS sales (
  id varchar(36) PRIMARY KEY,
  collector_id varchar(36) NOT NULL REFERENCES collectors(id),
  yard_id varchar(36) NOT NULL REFERENCES scrap_yards(id),
  waste_type_id varchar(36) NOT NULL REFERENCES waste_types(id),
  estimated_kg double precision NOT NULL,
  weight_kg double precision,
  price_per_kg double precision,
  value double precision,
  status varchar(10) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','confirmed','disputed')),
  note text,
  dispute_reason text,
  created_at timestamptz NOT NULL DEFAULT now(),
  confirmed_at timestamptz,
  confirmed_by varchar(36)
);

CREATE TABLE IF NOT EXISTS commissions (
  id varchar(36) PRIMARY KEY,
  sale_id varchar(36) NOT NULL UNIQUE REFERENCES sales(id),
  rate double precision NOT NULL,
  amount double precision NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS partners (
  id varchar(36) PRIMARY KEY,
  name text NOT NULL,
  district text NOT NULL,
  address text,
  active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS settlements (
  id varchar(36) PRIMARY KEY,
  partner_id varchar(36) NOT NULL REFERENCES partners(id),
  period_start date NOT NULL,
  period_end date NOT NULL,
  total_amount double precision NOT NULL DEFAULT 0,
  status varchar(10) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','paid')),
  created_at timestamptz NOT NULL DEFAULT now(),
  paid_at timestamptz
);

CREATE TABLE IF NOT EXISTS vouchers (
  id varchar(36) PRIMARY KEY,
  household_id varchar(36) NOT NULL REFERENCES households(id),
  partner_id varchar(36) NOT NULL REFERENCES partners(id),
  points_cost integer NOT NULL CHECK (points_cost > 0),
  code varchar(16) NOT NULL UNIQUE,
  status varchar(10) NOT NULL DEFAULT 'active' CHECK (status IN ('active','redeemed','expired','cancelled')),
  created_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL,
  redeemed_at timestamptz,
  redeemed_by varchar(36),
  hold_ledger_id varchar(36),
  settlement_id varchar(36) REFERENCES settlements(id)
);

CREATE TABLE IF NOT EXISTS fraud_flags (
  id varchar(36) PRIMARY KEY,
  transaction_id varchar(36) REFERENCES transactions(id),
  household_id varchar(36),
  collector_id varchar(36),
  rule varchar(64) NOT NULL,
  detail json NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now(),
  resolved_at timestamptz,
  resolved_by varchar(36),
  outcome varchar(16)
);

CREATE TABLE IF NOT EXISTS audit_log (
  id varchar(36) PRIMARY KEY,
  actor_type varchar(16) NOT NULL,
  actor_id varchar(64),
  action varchar(64) NOT NULL,
  entity_type varchar(32),
  entity_id varchar(64),
  detail json NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS settings (
  key varchar(64) PRIMARY KEY,
  value json NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now(),
  updated_by varchar(64)
);

CREATE TABLE IF NOT EXISTS push_subscriptions (
  id varchar(36) PRIMARY KEY,
  actor_type varchar(16) NOT NULL,
  actor_id varchar(36) NOT NULL,
  endpoint text NOT NULL,
  p256dh text NOT NULL,
  auth text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (actor_type, actor_id, endpoint)
);

INSERT INTO schema_migrations (version) VALUES ('0001') ON CONFLICT (version) DO NOTHING;
