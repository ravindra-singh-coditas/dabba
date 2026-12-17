-- Amounts are whole paise. Dates are IST calendar dates.
CREATE TABLE IF NOT EXISTS settings (key text PRIMARY KEY, value jsonb NOT NULL);

CREATE TABLE IF NOT EXISTS users (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  role text NOT NULL CHECK (role IN ('customer','cook','rider','ops','finance')),
  name text NOT NULL, phone_hash text NOT NULL UNIQUE, phone_enc text NOT NULL,
  referral_code text UNIQUE, referred_by bigint REFERENCES users, referral_paid_at timestamptz,
  created_at timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS otps (
  phone_hash text PRIMARY KEY, code_hash text NOT NULL, expires_at timestamptz NOT NULL,
  attempts int NOT NULL DEFAULT 0, sent_at timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash text PRIMARY KEY, user_id bigint NOT NULL REFERENCES users, expires_at timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS idempotency (
  user_id bigint NOT NULL, key text NOT NULL, fingerprint text NOT NULL, response jsonb,
  created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (user_id, key));

CREATE TABLE IF NOT EXISTS households (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, payer_id bigint NOT NULL UNIQUE REFERENCES users);
CREATE TABLE IF NOT EXISTS members (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, household_id bigint NOT NULL REFERENCES households,
  name text NOT NULL, diet_enc text NOT NULL);
CREATE TABLE IF NOT EXISTS addresses (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, household_id bigint NOT NULL REFERENCES households,
  label text NOT NULL, text_enc text NOT NULL, text_hash text NOT NULL,
  lat float8 NOT NULL, lon float8 NOT NULL, deliverable boolean NOT NULL);

CREATE TABLE IF NOT EXISTS cooks (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, user_id bigint NOT NULL UNIQUE REFERENCES users,
  kitchen text NOT NULL, status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','suspended')),
  lat float8 NOT NULL, lon float8 NOT NULL, licence_no text, licence_expiry date,
  default_limit int NOT NULL DEFAULT 0, default_standby int NOT NULL DEFAULT 0,
  CHECK (default_standby BETWEEN 0 AND default_limit));
CREATE TABLE IF NOT EXISTS cook_prices (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, cook_id bigint NOT NULL REFERENCES cooks,
  price_paise bigint NOT NULL CHECK (price_paise > 0), effective_at timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS dishes (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, cook_id bigint NOT NULL REFERENCES cooks,
  date date NOT NULL, name text NOT NULL, allergens text[] NOT NULL, jain boolean NOT NULL,
  active boolean NOT NULL DEFAULT true, UNIQUE (cook_id, date, name));
-- reserved: sold meals. freed: skipped meals, usable only by backup. standby: agreed extra.
CREATE TABLE IF NOT EXISTS cook_days (
  cook_id bigint NOT NULL REFERENCES cooks, date date NOT NULL,
  "limit" int NOT NULL CHECK ("limit" >= 0), reserved int NOT NULL DEFAULT 0 CHECK (reserved >= 0),
  standby int NOT NULL DEFAULT 0 CHECK (standby >= 0), freed int NOT NULL DEFAULT 0 CHECK (freed >= 0),
  out boolean NOT NULL DEFAULT false, confirmed_at timestamptz, ready_at timestamptz,
  PRIMARY KEY (cook_id, date), CONSTRAINT never_over_limit CHECK (reserved + standby + freed <= "limit"));

CREATE TABLE IF NOT EXISTS subscriptions (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, household_id bigint NOT NULL REFERENCES households,
  cook_id bigint NOT NULL REFERENCES cooks, address_id bigint NOT NULL REFERENCES addresses,
  price_paise bigint NOT NULL, status text NOT NULL
    CHECK (status IN ('pending_payment','active','expired','cancelled','ended')),
  start_date date NOT NULL, end_date date NOT NULL, total_paise bigint NOT NULL, credit_used_paise bigint NOT NULL,
  member_ids bigint[] NOT NULL, hold_expires_at timestamptz, created_at timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS holidays (date date PRIMARY KEY, name text NOT NULL);
CREATE TABLE IF NOT EXISTS late_skips (
  household_id bigint NOT NULL REFERENCES households, date date NOT NULL, PRIMARY KEY (household_id, date));

CREATE TABLE IF NOT EXISTS routes (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, rider_id bigint NOT NULL REFERENCES users, date date NOT NULL,
  last_seen_at timestamptz);
CREATE TABLE IF NOT EXISTS stops (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, route_id bigint NOT NULL REFERENCES routes, seq int NOT NULL,
  kind text NOT NULL CHECK (kind IN ('pickup','drop')), cook_id bigint REFERENCES cooks,
  address_id bigint REFERENCES addresses, planned_at timestamptz NOT NULL,
  arrived_at timestamptz, done_at timestamptz);

CREATE TABLE IF NOT EXISTS meals (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, subscription_id bigint REFERENCES subscriptions,
  kind text NOT NULL DEFAULT 'paid' CHECK (kind IN ('paid','trial')),
  household_id bigint NOT NULL REFERENCES households, member_id bigint NOT NULL REFERENCES members,
  date date NOT NULL, cook_id bigint NOT NULL REFERENCES cooks, address_id bigint NOT NULL REFERENCES addresses,
  dish_id bigint REFERENCES dishes, sub_price_paise bigint NOT NULL, price_paise bigint NOT NULL,
  cook_price_paise bigint NOT NULL,
  status text NOT NULL CHECK (status IN ('held','planned','confirmed','ready','picked_up','delivered',
    'skipped','needs_backup','unfulfilled','missing','cancelled')),
  route_id bigint REFERENCES routes, slot_at timestamptz, planned_travel_min int,
  ready_at timestamptz, rider_arrived_at timestamptz, handed_over_at timestamptz,
  delivered_at timestamptz, time_adjusted boolean NOT NULL DEFAULT false, left_at text);
-- One lunch per person per day, whatever happens above this line.
CREATE UNIQUE INDEX IF NOT EXISTS one_meal_per_day ON meals (member_id, date) WHERE status <> 'cancelled';
CREATE INDEX IF NOT EXISTS meals_date_cook ON meals (date, cook_id);
CREATE INDEX IF NOT EXISTS meals_household ON meals (household_id, date);
CREATE INDEX IF NOT EXISTS meals_sub ON meals (subscription_id);
CREATE INDEX IF NOT EXISTS meals_route ON meals (route_id);
CREATE TABLE IF NOT EXISTS meal_moves (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, meal_id bigint NOT NULL REFERENCES meals,
  from_cook bigint NOT NULL REFERENCES cooks, to_cook bigint REFERENCES cooks,
  reason text NOT NULL, at timestamptz NOT NULL);
CREATE INDEX IF NOT EXISTS moves_meal ON meal_moves (meal_id);

CREATE TABLE IF NOT EXISTS delivery_events (
  event_id uuid PRIMARY KEY, rider_id bigint NOT NULL REFERENCES users, type text NOT NULL,
  device_time timestamptz NOT NULL, event_time timestamptz NOT NULL, adjusted boolean NOT NULL,
  received_at timestamptz NOT NULL, result jsonb NOT NULL);
CREATE TABLE IF NOT EXISTS boxes (
  code text PRIMARY KEY, holder_type text NOT NULL CHECK (holder_type IN ('depot','kitchen','rider','customer')),
  holder_id bigint, since timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS box_moves (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, code text NOT NULL REFERENCES boxes,
  to_type text NOT NULL, to_id bigint, at timestamptz NOT NULL);

CREATE TABLE IF NOT EXISTS payments (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, subscription_id bigint NOT NULL REFERENCES subscriptions,
  household_id bigint NOT NULL REFERENCES households, amount_paise bigint NOT NULL CHECK (amount_paise >= 0),
  status text NOT NULL CHECK (status IN ('created','captured','failed')), provider_ref text UNIQUE,
  method_fp text, captured_at timestamptz, settled_at timestamptz);
CREATE TABLE IF NOT EXISTS refunds (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, payment_id bigint NOT NULL REFERENCES payments,
  household_id bigint NOT NULL REFERENCES households, amount_paise bigint NOT NULL CHECK (amount_paise > 0),
  provider_ref text UNIQUE, settled_at timestamptz, created_at timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS payouts (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, cook_id bigint NOT NULL REFERENCES cooks,
  week_end date NOT NULL, amount_paise bigint NOT NULL CHECK (amount_paise >= 0),
  carried_paise bigint NOT NULL DEFAULT 0, created_at timestamptz NOT NULL, UNIQUE (cook_id, week_end));
CREATE TABLE IF NOT EXISTS recon_exceptions (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, kind text NOT NULL, provider_ref text NOT NULL,
  amount_paise bigint NOT NULL, fee_paise bigint NOT NULL DEFAULT 0, status text NOT NULL DEFAULT 'open',
  note text, created_at timestamptz NOT NULL, UNIQUE (kind, provider_ref));
CREATE TABLE IF NOT EXISTS periods (month date PRIMARY KEY, closed_at timestamptz NOT NULL, closed_by bigint NOT NULL);

CREATE TABLE IF NOT EXISTS journal (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, ref text NOT NULL UNIQUE, kind text NOT NULL,
  entry_date date NOT NULL, created_at timestamptz NOT NULL, reverses bigint UNIQUE REFERENCES journal,
  txid xid8 NOT NULL DEFAULT pg_current_xact_id());
CREATE TABLE IF NOT EXISTS journal_lines (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, journal_id bigint NOT NULL REFERENCES journal,
  account text NOT NULL CHECK (account IN ('customer_advance','cook_payable','rider_recoverable','commission',
    'goodwill','promotion','gateway_clearing','gateway_fees','bank','opening_balance')),
  party bigint, amount_paise bigint NOT NULL CHECK (amount_paise <> 0)); -- debit > 0, credit < 0
CREATE INDEX IF NOT EXISTS lines_account ON journal_lines (account, party);
CREATE INDEX IF NOT EXISTS lines_journal ON journal_lines (journal_id);

CREATE OR REPLACE FUNCTION ledger_frozen() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'ledger entries are never edited; post a reversal'; END $$;
CREATE OR REPLACE FUNCTION journal_open_period() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM periods WHERE month = date_trunc('month', NEW.entry_date)::date) THEN
    RAISE EXCEPTION 'period closed' USING ERRCODE = 'DB001'; END IF;
  RETURN NEW; END $$;
CREATE OR REPLACE FUNCTION line_same_tx() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF (SELECT txid FROM journal WHERE id = NEW.journal_id) <> pg_current_xact_id() THEN
    RAISE EXCEPTION 'ledger entries are never edited; post a reversal'; END IF;
  RETURN NEW; END $$;
CREATE OR REPLACE FUNCTION journal_balanced() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE s numeric; n int;
BEGIN
  SELECT coalesce(sum(amount_paise),0), count(*) INTO s, n FROM journal_lines WHERE journal_id = NEW.id;
  IF s <> 0 OR n < 2 THEN RAISE EXCEPTION 'journal % does not balance (%)', NEW.ref, s; END IF;
  RETURN NULL; END $$;
CREATE OR REPLACE TRIGGER frozen BEFORE UPDATE OR DELETE ON journal FOR EACH ROW EXECUTE FUNCTION ledger_frozen();
CREATE OR REPLACE TRIGGER frozen BEFORE UPDATE OR DELETE ON journal_lines FOR EACH ROW EXECUTE FUNCTION ledger_frozen();
CREATE OR REPLACE TRIGGER open_period BEFORE INSERT ON journal FOR EACH ROW EXECUTE FUNCTION journal_open_period();
CREATE OR REPLACE TRIGGER same_tx BEFORE INSERT ON journal_lines FOR EACH ROW EXECUTE FUNCTION line_same_tx();
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'balanced') THEN
    CREATE CONSTRAINT TRIGGER balanced AFTER INSERT ON journal DEFERRABLE INITIALLY DEFERRED
      FOR EACH ROW EXECUTE FUNCTION journal_balanced();
  END IF; END $$;

CREATE TABLE IF NOT EXISTS ratings (
  meal_id bigint PRIMARY KEY REFERENCES meals, cook_id bigint NOT NULL REFERENCES cooks,
  food int CHECK (food BETWEEN 1 AND 5), delivery int CHECK (delivery BETWEEN 1 AND 5),
  at timestamptz NOT NULL, CHECK (food IS NOT NULL OR delivery IS NOT NULL));
CREATE TABLE IF NOT EXISTS trial_claims (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, user_id bigint REFERENCES users,
  phone_hash text NOT NULL, method_fp text, address_hash text,
  status text NOT NULL CHECK (status IN ('granted','review','refused')),
  cook_id bigint REFERENCES cooks, member_id bigint REFERENCES members, address_id bigint REFERENCES addresses,
  date date, meal_id bigint REFERENCES meals, created_at timestamptz NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS trial_phone ON trial_claims (phone_hash) WHERE status <> 'refused';
CREATE UNIQUE INDEX IF NOT EXISTS trial_method ON trial_claims (method_fp) WHERE status <> 'refused';
CREATE TABLE IF NOT EXISTS incidents (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, meal_id bigint NOT NULL UNIQUE REFERENCES meals,
  kind text NOT NULL CHECK (kind IN ('late','wrong','missing')), critical boolean NOT NULL DEFAULT false,
  credit_paise bigint NOT NULL, cook_share_paise bigint NOT NULL, rider_share_paise bigint NOT NULL,
  dabba_share_paise bigint NOT NULL, journal_ref text, explanation text NOT NULL, at timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS disputes (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, incident_id bigint NOT NULL UNIQUE REFERENCES incidents,
  raised_by bigint NOT NULL REFERENCES users, reason text NOT NULL,
  status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','upheld','rejected')), at timestamptz NOT NULL);

CREATE TABLE IF NOT EXISTS alerts (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, dedupe text NOT NULL UNIQUE, kind text NOT NULL,
  date date NOT NULL, act_by timestamptz, title text NOT NULL, meals int NOT NULL DEFAULT 0,
  details jsonb NOT NULL DEFAULT '{}', status text NOT NULL DEFAULT 'open', created_at timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS notifications (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, dedupe text NOT NULL UNIQUE,
  user_id bigint NOT NULL REFERENCES users, text text NOT NULL, created_at timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS audit_log (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, actor_id bigint NOT NULL REFERENCES users,
  action text NOT NULL, target text NOT NULL, reason text NOT NULL, amount_paise bigint, at timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS job_runs (
  job text NOT NULL, key text NOT NULL, finished_at timestamptz NOT NULL, result jsonb NOT NULL, PRIMARY KEY (job, key));
