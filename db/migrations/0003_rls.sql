SET search_path = public, extensions;

-- 0003_rls.sql — least-privilege grants and row-level security for the API role eco_api.
--
-- The API opens every request as eco_api and sets two transaction-local settings from the
-- verified token: app.role (household | collector | yard | partner | brand | council | admin |
-- system | public_flow | kiosk) and app.user_id (the actor id). Policies below decide access.
-- The owner role (migrations) and superusers bypass RLS; eco_api does not.
--
-- psql variable api_password sets the role password (see infra/migrate.sh).

DO $$
BEGIN
  EXECUTE format('ALTER ROLE eco_api WITH LOGIN PASSWORD %L', :'api_password');
END
$$;

GRANT USAGE ON SCHEMA public TO eco_api;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO eco_api;

-- Append-only tables: the API role may only add rows.
REVOKE UPDATE, DELETE ON points_ledger FROM eco_api;
REVOKE UPDATE, DELETE ON audit_log FROM eco_api;
REVOKE DELETE ON transactions, transaction_items, fraud_flags, commissions, settlements, organisations FROM eco_api;

CREATE OR REPLACE FUNCTION app_role() RETURNS varchar LANGUAGE sql STABLE AS $$
  SELECT COALESCE(current_setting('app.role', true), '')
$$;

CREATE OR REPLACE FUNCTION app_user() RETURNS varchar LANGUAGE sql STABLE AS $$
  SELECT COALESCE(current_setting('app.user_id', true), '')
$$;

ALTER TABLE organisations ENABLE ROW LEVEL SECURITY;
ALTER TABLE staff_users ENABLE ROW LEVEL SECURITY;
ALTER TABLE collectors ENABLE ROW LEVEL SECURITY;
ALTER TABLE households ENABLE ROW LEVEL SECURITY;
ALTER TABLE qr_stickers ENABLE ROW LEVEL SECURITY;
ALTER TABLE waste_types ENABLE ROW LEVEL SECURITY;
ALTER TABLE pickup_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE verification_codes ENABLE ROW LEVEL SECURITY;
ALTER TABLE transactions ENABLE ROW LEVEL SECURITY;
ALTER TABLE transaction_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE points_ledger ENABLE ROW LEVEL SECURITY;
ALTER TABLE scrap_yards ENABLE ROW LEVEL SECURITY;
ALTER TABLE daily_prices ENABLE ROW LEVEL SECURITY;
ALTER TABLE sales ENABLE ROW LEVEL SECURITY;
ALTER TABLE commissions ENABLE ROW LEVEL SECURITY;
ALTER TABLE partners ENABLE ROW LEVEL SECURITY;
ALTER TABLE settlements ENABLE ROW LEVEL SECURITY;
ALTER TABLE vouchers ENABLE ROW LEVEL SECURITY;
ALTER TABLE fraud_flags ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY;
ALTER TABLE settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE push_subscriptions ENABLE ROW LEVEL SECURITY;

-- organisations ------------------------------------------------------------
DROP POLICY IF EXISTS organisations_admin ON organisations;
CREATE POLICY organisations_admin ON organisations FOR ALL TO eco_api
  USING (app_role() IN ('admin','system')) WITH CHECK (app_role() IN ('admin','system'));

-- staff_users ---------------------------------------------------------------
DROP POLICY IF EXISTS staff_admin ON staff_users;
CREATE POLICY staff_admin ON staff_users FOR ALL TO eco_api
  USING (app_role() IN ('admin','system')) WITH CHECK (app_role() IN ('admin','system'));
DROP POLICY IF EXISTS staff_self ON staff_users;
CREATE POLICY staff_self ON staff_users FOR SELECT TO eco_api
  USING (app_role() IN ('yard','partner','brand','council')
         AND (id = app_user() OR id = COALESCE(current_setting('app.staff_id', true), '')));
DROP POLICY IF EXISTS staff_login ON staff_users;
CREATE POLICY staff_login ON staff_users FOR SELECT TO eco_api
  USING (app_role() = 'public_flow' AND active);

-- collectors ----------------------------------------------------------------
DROP POLICY IF EXISTS collectors_admin ON collectors;
CREATE POLICY collectors_admin ON collectors FOR ALL TO eco_api
  USING (app_role() IN ('admin','system')) WITH CHECK (app_role() IN ('admin','system'));
DROP POLICY IF EXISTS collectors_self ON collectors;
CREATE POLICY collectors_self ON collectors FOR ALL TO eco_api
  USING (app_role() = 'collector' AND id = app_user())
  WITH CHECK (app_role() = 'collector' AND id = app_user());
DROP POLICY IF EXISTS collectors_for_household ON collectors;
CREATE POLICY collectors_for_household ON collectors FOR SELECT TO eco_api
  USING (app_role() = 'household' AND EXISTS (
    SELECT 1 FROM pickup_requests r
    WHERE r.assigned_collector_id = collectors.id AND r.household_id = app_user()));
DROP POLICY IF EXISTS collectors_login ON collectors;
CREATE POLICY collectors_login ON collectors FOR SELECT TO eco_api
  USING (app_role() = 'public_flow' AND active);
DROP POLICY IF EXISTS collectors_for_yard ON collectors;
CREATE POLICY collectors_for_yard ON collectors FOR SELECT TO eco_api
  USING (app_role() = 'yard' AND EXISTS (
    SELECT 1 FROM sales s WHERE s.collector_id = collectors.id AND s.yard_id = app_user()));

-- households ----------------------------------------------------------------
DROP POLICY IF EXISTS households_admin ON households;
CREATE POLICY households_admin ON households FOR ALL TO eco_api
  USING (app_role() IN ('admin','system')) WITH CHECK (app_role() IN ('admin','system'));
DROP POLICY IF EXISTS households_self ON households;
CREATE POLICY households_self ON households FOR ALL TO eco_api
  USING (app_role() IN ('household','kiosk') AND id = app_user())
  WITH CHECK (app_role() = 'household' AND id = app_user());
DROP POLICY IF EXISTS households_public_flow ON households;
CREATE POLICY households_public_flow ON households FOR INSERT TO eco_api
  WITH CHECK (app_role() = 'public_flow');
DROP POLICY IF EXISTS households_public_flow_select ON households;
CREATE POLICY households_public_flow_select ON households FOR SELECT TO eco_api
  USING (app_role() = 'public_flow' AND EXISTS (
    SELECT 1 FROM qr_stickers s WHERE s.household_id = households.id AND s.status = 'active'
      AND s.code = current_setting('app.sticker_code', true)));
DROP POLICY IF EXISTS households_assigned_collector ON households;
CREATE POLICY households_assigned_collector ON households FOR SELECT TO eco_api
  USING (app_role() = 'collector' AND EXISTS (
    SELECT 1 FROM pickup_requests r
    WHERE r.household_id = households.id AND r.assigned_collector_id = app_user()
      AND r.status IN ('accepted','code_issued')));

-- qr_stickers ---------------------------------------------------------------
DROP POLICY IF EXISTS stickers_admin ON qr_stickers;
CREATE POLICY stickers_admin ON qr_stickers FOR ALL TO eco_api
  USING (app_role() IN ('admin','system')) WITH CHECK (app_role() IN ('admin','system'));
DROP POLICY IF EXISTS stickers_self ON qr_stickers;
CREATE POLICY stickers_self ON qr_stickers FOR SELECT TO eco_api
  USING (app_role() IN ('household','kiosk') AND household_id = app_user());
DROP POLICY IF EXISTS stickers_public_flow ON qr_stickers;
CREATE POLICY stickers_public_flow ON qr_stickers FOR SELECT TO eco_api
  USING (app_role() = 'public_flow' AND code = current_setting('app.sticker_code', true));
DROP POLICY IF EXISTS stickers_activate ON qr_stickers;
CREATE POLICY stickers_activate ON qr_stickers FOR UPDATE TO eco_api
  USING (app_role() = 'public_flow' AND status = 'unused')
  WITH CHECK (app_role() = 'public_flow' AND status = 'active');
DROP POLICY IF EXISTS stickers_collector ON qr_stickers;
CREATE POLICY stickers_collector ON qr_stickers FOR SELECT TO eco_api
  USING (app_role() = 'collector' AND household_id IS NOT NULL);

-- waste_types ---------------------------------------------------------------
DROP POLICY IF EXISTS waste_types_read ON waste_types;
CREATE POLICY waste_types_read ON waste_types FOR SELECT TO eco_api USING (true);
DROP POLICY IF EXISTS waste_types_admin ON waste_types;
CREATE POLICY waste_types_admin ON waste_types FOR ALL TO eco_api
  USING (app_role() IN ('admin','system')) WITH CHECK (app_role() IN ('admin','system'));

-- pickup_requests -----------------------------------------------------------
DROP POLICY IF EXISTS requests_admin ON pickup_requests;
CREATE POLICY requests_admin ON pickup_requests FOR ALL TO eco_api
  USING (app_role() IN ('admin','system')) WITH CHECK (app_role() IN ('admin','system'));
DROP POLICY IF EXISTS requests_household ON pickup_requests;
CREATE POLICY requests_household ON pickup_requests FOR ALL TO eco_api
  USING (app_role() = 'household' AND household_id = app_user())
  WITH CHECK (app_role() = 'household' AND household_id = app_user());
DROP POLICY IF EXISTS requests_collector ON pickup_requests;
CREATE POLICY requests_collector ON pickup_requests FOR ALL TO eco_api
  USING (app_role() = 'collector' AND (offered_collector_id = app_user() OR assigned_collector_id = app_user()))
  WITH CHECK (app_role() = 'collector' AND (offered_collector_id = app_user() OR assigned_collector_id = app_user()));
DROP POLICY IF EXISTS requests_kiosk ON pickup_requests;
CREATE POLICY requests_kiosk ON pickup_requests FOR SELECT TO eco_api
  USING (app_role() = 'kiosk' AND household_id = app_user());

-- verification_codes --------------------------------------------------------
DROP POLICY IF EXISTS codes_admin ON verification_codes;
CREATE POLICY codes_admin ON verification_codes FOR ALL TO eco_api
  USING (app_role() IN ('admin','system')) WITH CHECK (app_role() IN ('admin','system'));
DROP POLICY IF EXISTS codes_household ON verification_codes;
CREATE POLICY codes_household ON verification_codes FOR ALL TO eco_api
  USING (app_role() = 'household' AND EXISTS (
    SELECT 1 FROM pickup_requests r WHERE r.id = verification_codes.request_id AND r.household_id = app_user()))
  WITH CHECK (app_role() = 'household' AND EXISTS (
    SELECT 1 FROM pickup_requests r WHERE r.id = verification_codes.request_id
      AND r.household_id = app_user() AND r.assigned_collector_id = verification_codes.collector_id));
DROP POLICY IF EXISTS codes_collector ON verification_codes;
CREATE POLICY codes_collector ON verification_codes FOR ALL TO eco_api
  USING (app_role() = 'collector' AND collector_id = app_user())
  WITH CHECK (app_role() = 'collector' AND collector_id = app_user());

-- transactions --------------------------------------------------------------
-- brand and council have no direct row access. Report endpoints switch the database
-- context to 'system' after the API checks the role and only select aggregate columns.
DROP POLICY IF EXISTS transactions_admin ON transactions;
CREATE POLICY transactions_admin ON transactions FOR ALL TO eco_api
  USING (app_role() IN ('admin','system')) WITH CHECK (app_role() IN ('admin','system'));
DROP POLICY IF EXISTS transactions_collector ON transactions;
CREATE POLICY transactions_collector ON transactions FOR ALL TO eco_api
  USING (app_role() = 'collector' AND collector_id = app_user())
  WITH CHECK (app_role() = 'collector' AND collector_id = app_user());
DROP POLICY IF EXISTS transactions_household ON transactions;
CREATE POLICY transactions_household ON transactions FOR SELECT TO eco_api
  USING (app_role() IN ('household','kiosk') AND household_id = app_user());

-- transaction_items ---------------------------------------------------------
DROP POLICY IF EXISTS items_admin ON transaction_items;
CREATE POLICY items_admin ON transaction_items FOR ALL TO eco_api
  USING (app_role() IN ('admin','system')) WITH CHECK (app_role() IN ('admin','system'));
DROP POLICY IF EXISTS items_collector ON transaction_items;
CREATE POLICY items_collector ON transaction_items FOR ALL TO eco_api
  USING (app_role() = 'collector' AND EXISTS (
    SELECT 1 FROM transactions t WHERE t.id = transaction_items.transaction_id AND t.collector_id = app_user()))
  WITH CHECK (app_role() = 'collector' AND EXISTS (
    SELECT 1 FROM transactions t WHERE t.id = transaction_items.transaction_id AND t.collector_id = app_user()));
DROP POLICY IF EXISTS items_household ON transaction_items;
CREATE POLICY items_household ON transaction_items FOR SELECT TO eco_api
  USING (app_role() IN ('household','kiosk') AND EXISTS (
    SELECT 1 FROM transactions t WHERE t.id = transaction_items.transaction_id AND t.household_id = app_user()));

-- points_ledger -------------------------------------------------------------
-- UPDATE and DELETE are revoked above. Rows are visible only to their household (or staff).
DROP POLICY IF EXISTS ledger_admin ON points_ledger;
CREATE POLICY ledger_admin ON points_ledger FOR ALL TO eco_api
  USING (app_role() IN ('admin','system')) WITH CHECK (app_role() IN ('admin','system'));
DROP POLICY IF EXISTS ledger_household ON points_ledger;
CREATE POLICY ledger_household ON points_ledger FOR SELECT TO eco_api
  USING (app_role() IN ('household','kiosk') AND household_id = app_user());
-- Credits, holds, releases and debits are added by several actors during one flow.
-- UPDATE and DELETE stay revoked, so rows can only be appended.
DROP POLICY IF EXISTS ledger_append ON points_ledger;
CREATE POLICY ledger_append ON points_ledger FOR INSERT TO eco_api
  WITH CHECK (app_role() IN ('household','kiosk','partner','collector','admin','system'));

-- scrap_yards ---------------------------------------------------------------
DROP POLICY IF EXISTS yards_admin ON scrap_yards;
CREATE POLICY yards_admin ON scrap_yards FOR ALL TO eco_api
  USING (app_role() IN ('admin','system')) WITH CHECK (app_role() IN ('admin','system'));
DROP POLICY IF EXISTS yards_collector ON scrap_yards;
CREATE POLICY yards_collector ON scrap_yards FOR SELECT TO eco_api
  USING (app_role() = 'collector' AND active);
DROP POLICY IF EXISTS yards_self ON scrap_yards;
CREATE POLICY yards_self ON scrap_yards FOR ALL TO eco_api
  USING (app_role() = 'yard' AND id = app_user())
  WITH CHECK (app_role() = 'yard' AND id = app_user());

-- daily_prices --------------------------------------------------------------
DROP POLICY IF EXISTS prices_admin ON daily_prices;
CREATE POLICY prices_admin ON daily_prices FOR ALL TO eco_api
  USING (app_role() IN ('admin','system')) WITH CHECK (app_role() IN ('admin','system'));
DROP POLICY IF EXISTS prices_read ON daily_prices;
CREATE POLICY prices_read ON daily_prices FOR SELECT TO eco_api
  USING (app_role() IN ('collector','household'));
DROP POLICY IF EXISTS prices_yard ON daily_prices;
CREATE POLICY prices_yard ON daily_prices FOR ALL TO eco_api
  USING (app_role() = 'yard' AND yard_id = app_user())
  WITH CHECK (app_role() = 'yard' AND yard_id = app_user());

-- sales ---------------------------------------------------------------------
DROP POLICY IF EXISTS sales_admin ON sales;
CREATE POLICY sales_admin ON sales FOR ALL TO eco_api
  USING (app_role() IN ('admin','system')) WITH CHECK (app_role() IN ('admin','system'));
DROP POLICY IF EXISTS sales_collector ON sales;
CREATE POLICY sales_collector ON sales FOR ALL TO eco_api
  USING (app_role() = 'collector' AND collector_id = app_user())
  WITH CHECK (app_role() = 'collector' AND collector_id = app_user());
DROP POLICY IF EXISTS sales_yard ON sales;
CREATE POLICY sales_yard ON sales FOR ALL TO eco_api
  USING (app_role() = 'yard' AND yard_id = app_user())
  WITH CHECK (app_role() = 'yard' AND yard_id = app_user());

-- commissions ---------------------------------------------------------------
DROP POLICY IF EXISTS commissions_admin ON commissions;
CREATE POLICY commissions_admin ON commissions FOR ALL TO eco_api
  USING (app_role() IN ('admin','system')) WITH CHECK (app_role() IN ('admin','system'));
DROP POLICY IF EXISTS commissions_collector ON commissions;
CREATE POLICY commissions_collector ON commissions FOR SELECT TO eco_api
  USING (app_role() = 'collector' AND EXISTS (
    SELECT 1 FROM sales s WHERE s.id = commissions.sale_id AND s.collector_id = app_user()));
DROP POLICY IF EXISTS commissions_yard ON commissions;
CREATE POLICY commissions_yard ON commissions FOR SELECT TO eco_api
  USING (app_role() = 'yard' AND EXISTS (
    SELECT 1 FROM sales s WHERE s.id = commissions.sale_id AND s.yard_id = app_user()));
DROP POLICY IF EXISTS commissions_yard_insert ON commissions;
CREATE POLICY commissions_yard_insert ON commissions FOR INSERT TO eco_api
  WITH CHECK (app_role() = 'yard' AND EXISTS (
    SELECT 1 FROM sales s WHERE s.id = commissions.sale_id AND s.yard_id = app_user()));

-- partners ------------------------------------------------------------------
DROP POLICY IF EXISTS partners_admin ON partners;
CREATE POLICY partners_admin ON partners FOR ALL TO eco_api
  USING (app_role() IN ('admin','system')) WITH CHECK (app_role() IN ('admin','system'));
DROP POLICY IF EXISTS partners_self ON partners;
CREATE POLICY partners_self ON partners FOR ALL TO eco_api
  USING (app_role() = 'partner' AND id = app_user())
  WITH CHECK (app_role() = 'partner' AND id = app_user());
DROP POLICY IF EXISTS partners_public ON partners;
CREATE POLICY partners_public ON partners FOR SELECT TO eco_api
  USING (app_role() IN ('household','kiosk','public_flow') AND active);

-- settlements ---------------------------------------------------------------
DROP POLICY IF EXISTS settlements_admin ON settlements;
CREATE POLICY settlements_admin ON settlements FOR ALL TO eco_api
  USING (app_role() IN ('admin','system')) WITH CHECK (app_role() IN ('admin','system'));
DROP POLICY IF EXISTS settlements_partner ON settlements;
CREATE POLICY settlements_partner ON settlements FOR SELECT TO eco_api
  USING (app_role() = 'partner' AND partner_id = app_user());
DROP POLICY IF EXISTS settlements_partner_insert ON settlements;
CREATE POLICY settlements_partner_insert ON settlements FOR INSERT TO eco_api
  WITH CHECK (app_role() = 'partner' AND partner_id = app_user());
DROP POLICY IF EXISTS settlements_partner_update ON settlements;
CREATE POLICY settlements_partner_update ON settlements FOR UPDATE TO eco_api
  USING (app_role() = 'partner' AND partner_id = app_user())
  WITH CHECK (app_role() = 'partner' AND partner_id = app_user());

-- vouchers ------------------------------------------------------------------
DROP POLICY IF EXISTS vouchers_admin ON vouchers;
CREATE POLICY vouchers_admin ON vouchers FOR ALL TO eco_api
  USING (app_role() IN ('admin','system')) WITH CHECK (app_role() IN ('admin','system'));
DROP POLICY IF EXISTS vouchers_household ON vouchers;
CREATE POLICY vouchers_household ON vouchers FOR ALL TO eco_api
  USING (app_role() IN ('household','kiosk') AND household_id = app_user())
  WITH CHECK (app_role() IN ('household','kiosk') AND household_id = app_user());
DROP POLICY IF EXISTS vouchers_partner ON vouchers;
CREATE POLICY vouchers_partner ON vouchers FOR ALL TO eco_api
  USING (app_role() = 'partner' AND partner_id = app_user())
  WITH CHECK (app_role() = 'partner' AND partner_id = app_user());

-- fraud_flags ---------------------------------------------------------------
DROP POLICY IF EXISTS fraud_admin ON fraud_flags;
CREATE POLICY fraud_admin ON fraud_flags FOR ALL TO eco_api
  USING (app_role() IN ('admin','system')) WITH CHECK (app_role() IN ('admin','system'));

-- audit_log -----------------------------------------------------------------
-- Any actor may append an audit record. Only admin and system may read.
DROP POLICY IF EXISTS audit_insert ON audit_log;
CREATE POLICY audit_insert ON audit_log FOR INSERT TO eco_api WITH CHECK (true);
DROP POLICY IF EXISTS audit_read ON audit_log;
CREATE POLICY audit_read ON audit_log FOR SELECT TO eco_api
  USING (app_role() IN ('admin','system'));

-- settings ------------------------------------------------------------------
DROP POLICY IF EXISTS settings_read ON settings;
CREATE POLICY settings_read ON settings FOR SELECT TO eco_api USING (true);
DROP POLICY IF EXISTS settings_write ON settings;
CREATE POLICY settings_write ON settings FOR ALL TO eco_api
  USING (app_role() IN ('admin','system')) WITH CHECK (app_role() IN ('admin','system'));

-- push_subscriptions --------------------------------------------------------
DROP POLICY IF EXISTS push_admin ON push_subscriptions;
CREATE POLICY push_admin ON push_subscriptions FOR ALL TO eco_api
  USING (app_role() IN ('admin','system')) WITH CHECK (app_role() IN ('admin','system'));
DROP POLICY IF EXISTS push_self ON push_subscriptions;
CREATE POLICY push_self ON push_subscriptions FOR ALL TO eco_api
  USING (actor_id = app_user() AND app_role() IN ('household','collector'))
  WITH CHECK (actor_id = app_user() AND app_role() IN ('household','collector'));

-- Supabase extension schema / role search_path.
ALTER ROLE eco_api SET search_path = public, extensions;

-- Lock down the Supabase Data API (anon / authenticated) and PUBLIC.
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon, authenticated, PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM anon, authenticated, PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM anon, authenticated, PUBLIC;

-- Default privileges for future objects.
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM anon, authenticated, PUBLIC;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM anon, authenticated, PUBLIC;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON FUNCTIONS FROM anon, authenticated, PUBLIC;

-- Allow eco_api to use PostGIS types and functions in the extensions schema.
GRANT USAGE ON SCHEMA extensions TO eco_api;

-- Ensure eco_api keeps the access it needs (functions via PUBLIC were revoked above).
GRANT USAGE ON SCHEMA public TO eco_api;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO eco_api;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO eco_api;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO eco_api;

ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO eco_api;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO eco_api;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT EXECUTE ON FUNCTIONS TO eco_api;

-- schema_migrations is infrastructure: enable RLS and leave it with no policies (deny by default).
ALTER TABLE schema_migrations ENABLE ROW LEVEL SECURITY;

INSERT INTO schema_migrations (version) VALUES ('0003') ON CONFLICT (version) DO NOTHING;
