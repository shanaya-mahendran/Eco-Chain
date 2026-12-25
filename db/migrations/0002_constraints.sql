-- 0002_constraints.sql — spatial triggers, GiST indexes, uniqueness, 24 h rule, append-only guards.

-- Geography columns are filled from lat/lng by a trigger, so the API stays portable.
CREATE OR REPLACE FUNCTION set_geography_point() RETURNS trigger LANGUAGE plpgsql
SET search_path = public, extensions AS $$
BEGIN
  IF NEW.lat IS NOT NULL AND NEW.lng IS NOT NULL THEN
    NEW.location := extensions.ST_SetSRID(extensions.ST_MakePoint(NEW.lng, NEW.lat), 4326)::extensions.geography;
  ELSE
    NEW.location := NULL;
  END IF;
  RETURN NEW;
END
$$;

DO $$
DECLARE
  t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['households','collectors','scrap_yards','pickup_requests','transactions'] LOOP
    EXECUTE format('DROP TRIGGER IF EXISTS trg_%s_location ON %I', t, t);
    EXECUTE format('CREATE TRIGGER trg_%s_location BEFORE INSERT OR UPDATE OF lat, lng ON %I FOR EACH ROW EXECUTE FUNCTION set_geography_point()', t, t);
  END LOOP;
END
$$;

CREATE INDEX IF NOT EXISTS idx_households_location ON households USING gist (location);
CREATE INDEX IF NOT EXISTS idx_collectors_location ON collectors USING gist (location);
CREATE INDEX IF NOT EXISTS idx_scrap_yards_location ON scrap_yards USING gist (location);
CREATE INDEX IF NOT EXISTS idx_pickup_requests_location ON pickup_requests USING gist (location);
CREATE INDEX IF NOT EXISTS idx_transactions_location ON transactions USING gist (location);

CREATE INDEX IF NOT EXISTS idx_requests_household ON pickup_requests (household_id, local_date);
CREATE INDEX IF NOT EXISTS idx_requests_offered ON pickup_requests (offered_collector_id, status);
CREATE INDEX IF NOT EXISTS idx_requests_assigned ON pickup_requests (assigned_collector_id, status);
CREATE INDEX IF NOT EXISTS idx_codes_request ON verification_codes (request_id);
CREATE INDEX IF NOT EXISTS idx_codes_collector ON verification_codes (collector_id, issued_at);
CREATE INDEX IF NOT EXISTS idx_transactions_collector ON transactions (collector_id, captured_at);
CREATE INDEX IF NOT EXISTS idx_transactions_household ON transactions (household_id, captured_at);
CREATE INDEX IF NOT EXISTS idx_ledger_household ON points_ledger (household_id, created_at);
CREATE INDEX IF NOT EXISTS idx_prices_yard ON daily_prices (yard_id, waste_type_id, effective_date);
CREATE INDEX IF NOT EXISTS idx_vouchers_partner ON vouchers (partner_id, status);

-- Rule: one open or completed pickup request per household per local day (Asia/Colombo).
CREATE UNIQUE INDEX IF NOT EXISTS uq_household_request_day
  ON pickup_requests (household_id, local_date)
  WHERE status NOT IN ('cancelled','expired','rejected');

-- Rule: a collector cannot verify the same household twice in 24 hours (by capture time).
-- tstzrange is not IMMUTABLE, so wrap it in an IMMUTABLE function for the GiST exclusion.
CREATE OR REPLACE FUNCTION verification_window(captured_at timestamptz)
RETURNS tstzrange LANGUAGE sql IMMUTABLE AS $$
  SELECT tstzrange(captured_at - interval '24 hours', captured_at)
$$;

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'no_double_verify_24h') THEN
    ALTER TABLE transactions ADD CONSTRAINT no_double_verify_24h
      EXCLUDE USING gist (
        collector_id WITH =,
        household_id WITH =,
        verification_window(captured_at) WITH &&
      ) WHERE (status IN ('credited','held'));
  END IF;
END
$$;

-- Rule: the points ledger is append-only.
CREATE OR REPLACE FUNCTION points_ledger_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'points_ledger is append-only: % is not allowed', TG_OP;
END
$$;
DROP TRIGGER IF EXISTS trg_points_ledger_append_only ON points_ledger;
CREATE TRIGGER trg_points_ledger_append_only
  BEFORE UPDATE OR DELETE ON points_ledger
  FOR EACH ROW EXECUTE FUNCTION points_ledger_append_only();

CREATE OR REPLACE FUNCTION audit_log_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'audit_log is append-only: % is not allowed', TG_OP;
END
$$;
DROP TRIGGER IF EXISTS trg_audit_log_append_only ON audit_log;
CREATE TRIGGER trg_audit_log_append_only
  BEFORE UPDATE OR DELETE ON audit_log
  FOR EACH ROW EXECUTE FUNCTION audit_log_append_only();

INSERT INTO schema_migrations (version) VALUES ('0002') ON CONFLICT (version) DO NOTHING;
