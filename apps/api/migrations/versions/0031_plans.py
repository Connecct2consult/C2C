"""Plans as configuration, and which plan a company is on (backlog E8-1, E8-4, E8-6; spec Parts 13, 22).

Revision ID: 0031_plans
Revises: 0030_files
Create Date: 2026-12-24

* ``plans``: what C2C sells: price, one-time setup, AI credits a month and included features. Staff
  with ``platform.config.manage`` change it. The five plans and their prices are the ones already
  published on the pricing page. ``monthly_credits`` starts empty: the founder decides it, and a plan
  cannot be started until it is known (on the plan, or agreed for that one company).
* ``org_plans``: the plan a company is on, with a copy of the terms agreed that day. Changing a plan
  later never changes what an existing customer agreed. One open row per company; ended rows stay
  as history. Payment is by hand until Stripe (E8-2): nothing here moves money.

Credits: the first month's credits are posted when the plan starts, the next ones a month later, and
so on. There is no clock job: ``_plan_renew`` posts whatever is due whenever a request sets credits
aside, or somebody opens the credits page or the staff list. Each month has its own ledger key, so
it can never be given twice. If the plan says unused credits do not carry over, what is left of the
last month's credits is taken off with a new ledger kind, ``expire``. A company's other credits
(introductory, or added by staff) never expire, and credits set aside are never taken.

A company without a plan works exactly as before. Additive: ``credit_reserve_task``,
``_credit_post`` and ``_credit_mismatches`` are replaced by versions that do the same plus the above.
"""

from alembic import op

revision = "0031_plans"
down_revision = "0030_files"
branch_labels = None
depends_on = None

FEATURES = "'ai_requests', 'files', 'reports'"

TABLES = r"""
CREATE TABLE c2c.plans (
  key             text PRIMARY KEY CHECK (key ~ '^[a-z][a-z0-9_]{1,39}$'),
  name            text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 60),
  description     text NOT NULL DEFAULT '' CHECK (char_length(description) <= 300),
  monthly_cents   integer CHECK (monthly_cents BETWEEN 0 AND 100000000),
  setup_cents     integer CHECK (setup_cents BETWEEN 0 AND 100000000),
  monthly_credits numeric(12, 3) CHECK (monthly_credits BETWEEN 0 AND 100000),
  carry_over      boolean NOT NULL DEFAULT true,
  features        text[] NOT NULL DEFAULT ARRAY[{FEATURES}] CHECK (features <@ ARRAY[{FEATURES}]),
  available       boolean NOT NULL DEFAULT true,
  position        integer NOT NULL,
  updated_at      timestamptz NOT NULL DEFAULT now()
);
INSERT INTO c2c.plans (key, name, description, monthly_cents, setup_cents, position) VALUES
  ('platform', 'Platform', 'Core orchestration layer.', 29900, 49900, 1),
  ('foundation', 'Foundation', 'For small teams adopting AI.', 69900, NULL, 2),
  ('growth', 'Growth', 'Multi-function AI support.', 149900, NULL, 3),
  ('scale', 'Scale', 'Department-level orchestration.', 299900, NULL, 4),
  ('enterprise', 'Enterprise', 'Designed around complex organisations.', NULL, NULL, 5);

CREATE TABLE c2c.org_plans (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id          uuid NOT NULL REFERENCES c2c.organizations(id),
  plan_key        text NOT NULL REFERENCES c2c.plans(key),
  plan_name       text NOT NULL,
  monthly_cents   integer NOT NULL CHECK (monthly_cents >= 0),
  setup_cents     integer CHECK (setup_cents >= 0),
  monthly_credits numeric(12, 3) NOT NULL CHECK (monthly_credits >= 0),
  carry_over      boolean NOT NULL,
  features        text[] NOT NULL,
  note            text CHECK (char_length(note) <= 300),
  months_given    integer NOT NULL DEFAULT 0 CHECK (months_given >= 0),
  request_key     text NOT NULL UNIQUE,
  started_by      uuid REFERENCES c2c.users(id),
  started_at      timestamptz NOT NULL DEFAULT now(),
  ended_at        timestamptz,
  end_reason      text CHECK (char_length(end_reason) <= 300)
);
CREATE UNIQUE INDEX org_plans_one_open_idx ON c2c.org_plans (org_id) WHERE ended_at IS NULL;
CREATE INDEX org_plans_org_idx ON c2c.org_plans (org_id, started_at DESC);

ALTER TABLE c2c.plans ENABLE ROW LEVEL SECURITY;
ALTER TABLE c2c.org_plans ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON c2c.plans, c2c.org_plans FROM PUBLIC;
-- plans is read and changed only through the staff functions below. The staff note stays with staff.
GRANT SELECT (id, org_id, plan_key, plan_name, monthly_cents, setup_cents, monthly_credits, carry_over,
              features, months_given, started_at, ended_at) ON c2c.org_plans TO c2c_app;
CREATE POLICY org_plans_select ON c2c.org_plans FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'billing.read'));

ALTER TABLE c2c.credit_transactions DROP CONSTRAINT credit_transactions_kind_check;
ALTER TABLE c2c.credit_transactions ADD CONSTRAINT credit_transactions_kind_check
  CHECK (kind IN ('grant', 'adjust', 'reserve', 'release', 'commit', 'expire'));
""".replace("{FEATURES}", FEATURES)

# {MINUS} is "p_kind = 'commit'" before this migration and also covers 'expire' after it.
CREDIT_POST = r"""
CREATE OR REPLACE FUNCTION c2c._credit_post(
  p_org uuid, p_kind text, p_amount numeric, p_key text, p_task uuid, p_reason text, p_details jsonb)
RETURNS TABLE (tx_id bigint, applied boolean, new_balance numeric, new_reserved numeric)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
DECLARE
  v_balance numeric;
  v_reserved numeric;
  v_id bigint;
BEGIN
  INSERT INTO c2c.credit_wallets AS cw (org_id) VALUES (p_org) ON CONFLICT ON CONSTRAINT credit_wallets_pkey DO NOTHING;
  SELECT cw.balance, cw.reserved INTO v_balance, v_reserved
    FROM c2c.credit_wallets cw WHERE cw.org_id = p_org FOR UPDATE;
  SELECT ct.id INTO v_id FROM c2c.credit_transactions ct WHERE ct.org_id = p_org AND ct.idempotency_key = p_key;
  IF FOUND THEN
    RETURN QUERY SELECT v_id, false, v_balance, v_reserved;
    RETURN;
  END IF;
  IF p_kind IN ('grant', 'adjust') THEN
    v_balance := v_balance + p_amount;
  ELSIF p_kind = 'reserve' THEN
    v_reserved := v_reserved + p_amount;
  ELSIF p_kind = 'release' THEN
    v_reserved := greatest(v_reserved - p_amount, 0);
  ELSIF {MINUS} THEN
    v_balance := v_balance - p_amount;
  END IF;
  UPDATE c2c.credit_wallets cw SET balance = v_balance, reserved = v_reserved, updated_at = now()
    WHERE cw.org_id = p_org;
  INSERT INTO c2c.credit_transactions
    (org_id, kind, amount, balance_after, reserved_after, task_id, idempotency_key, reason, details, actor_id)
  VALUES (p_org, p_kind, p_amount, v_balance, v_reserved, p_task, p_key, p_reason,
          coalesce(p_details, '{}'::jsonb), c2c.current_user_id())
  RETURNING c2c.credit_transactions.id INTO v_id;
  RETURN QUERY SELECT v_id, true, v_balance, v_reserved;
END $f$;

CREATE OR REPLACE FUNCTION c2c._credit_mismatches()
RETURNS TABLE (org_id uuid, balance numeric, ledger_balance numeric, reserved numeric, ledger_reserved numeric)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
  WITH ledger AS (
    SELECT ct.org_id,
           sum(CASE WHEN ct.kind IN ('grant', 'adjust') THEN ct.amount
                    WHEN {LEDGER_MINUS} THEN -ct.amount ELSE 0 END) AS balance,
           sum(CASE ct.kind WHEN 'reserve' THEN ct.amount WHEN 'release' THEN -ct.amount ELSE 0 END) AS reserved
      FROM c2c.credit_transactions ct GROUP BY ct.org_id
  )
  SELECT coalesce(w.org_id, l.org_id), coalesce(w.balance, 0), coalesce(l.balance, 0),
         coalesce(w.reserved, 0), coalesce(l.reserved, 0)
    FROM c2c.credit_wallets w FULL JOIN ledger l ON l.org_id = w.org_id
   WHERE coalesce(w.balance, 0) <> coalesce(l.balance, 0) OR coalesce(w.reserved, 0) <> coalesce(l.reserved, 0)
$f$;
"""

# {RENEW}: the only new line; empty when going back.
RESERVE = r"""
CREATE OR REPLACE FUNCTION c2c.credit_reserve_task(p_task uuid, p_amount numeric, p_min numeric, p_key text)
RETURNS numeric
LANGUAGE plpgsql SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
DECLARE
  v_org uuid := c2c._credit_task_org(p_task);
  v_available numeric;
  v_amount numeric;
BEGIN
  IF p_amount <= 0 OR p_min < 0 THEN
    RAISE EXCEPTION 'credit_invalid_amount' USING ERRCODE = '22023';
  END IF;
  {RENEW}
  INSERT INTO c2c.credit_wallets AS cw (org_id) VALUES (v_org) ON CONFLICT ON CONSTRAINT credit_wallets_pkey DO NOTHING;
  SELECT cw.balance - cw.reserved INTO v_available FROM c2c.credit_wallets cw WHERE cw.org_id = v_org FOR UPDATE;
  SELECT ct.amount INTO v_amount FROM c2c.credit_transactions ct
    WHERE ct.org_id = v_org AND ct.idempotency_key = p_key;
  IF FOUND THEN
    RETURN v_amount;
  END IF;
  IF v_available < greatest(p_min, 0.001) THEN
    RAISE EXCEPTION 'credits_insufficient' USING ERRCODE = 'P0001';
  END IF;
  v_amount := least(p_amount, v_available);
  PERFORM c2c._credit_post(v_org, 'reserve', v_amount, p_key, p_task, NULL, '{}'::jsonb);
  RETURN v_amount;
END $f$;
"""

FUNCTIONS = r"""
-- Posts the credits of every month that has begun and was not given yet. Internal.
CREATE FUNCTION c2c._plan_renew(p_org uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
DECLARE
  v c2c.org_plans%ROWTYPE;
  v_n integer;
  v_last bigint;
  v_unused numeric;
BEGIN
  -- Nearly always nothing is due: look first, lock only when something is.
  PERFORM 1 FROM c2c.org_plans p WHERE p.org_id = p_org AND p.ended_at IS NULL
     AND p.started_at + make_interval(months => p.months_given) <= now();
  IF NOT FOUND THEN RETURN; END IF;
  SELECT * INTO v FROM c2c.org_plans p WHERE p.org_id = p_org AND p.ended_at IS NULL FOR UPDATE;
  IF NOT FOUND THEN RETURN; END IF;
  v_n := v.months_given;
  WHILE v.started_at + make_interval(months => v_n) <= now() LOOP
    IF v_n > 0 AND NOT v.carry_over THEN
      SELECT ct.id INTO v_last FROM c2c.credit_transactions ct
        WHERE ct.org_id = p_org AND ct.idempotency_key = 'plan:' || v.id || ':' || (v_n - 1);
      IF FOUND THEN
        PERFORM 1 FROM c2c.credit_wallets w WHERE w.org_id = p_org FOR UPDATE;
        -- Requests use the month's credits first, so other credits are the last to go.
        SELECT least(v.monthly_credits - coalesce(sum(ct.amount), 0),
                     (SELECT w.balance - w.reserved FROM c2c.credit_wallets w WHERE w.org_id = p_org))
          INTO v_unused FROM c2c.credit_transactions ct
          WHERE ct.org_id = p_org AND ct.kind = 'commit' AND ct.id > v_last;
        IF v_unused > 0 THEN
          PERFORM c2c._credit_post(p_org, 'expire', v_unused, 'plan:' || v.id || ':' || (v_n - 1) || ':expire', NULL,
            v.plan_name || ' plan: unused credits of the last month', '{}'::jsonb);
        END IF;
      END IF;
    END IF;
    IF v.monthly_credits > 0 THEN
      PERFORM c2c._credit_post(p_org, 'grant', v.monthly_credits, 'plan:' || v.id || ':' || v_n, NULL,
        v.plan_name || ' plan: credits for the month from '
          || to_char((v.started_at + make_interval(months => v_n)) AT TIME ZONE 'UTC', 'YYYY-MM-DD'),
        jsonb_build_object('plan', v.plan_key, 'month', v_n + 1));
    END IF;
    v_n := v_n + 1;
  END LOOP;
  UPDATE c2c.org_plans p SET months_given = v_n WHERE p.id = v.id;
END $f$;

-- The same for the company the person is working in, before its balance is shown.
CREATE FUNCTION c2c.plan_refresh() RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
DECLARE v_org uuid := c2c.current_org_id();
BEGIN
  IF v_org IS NULL OR NOT (c2c.has_org_permission(v_org, 'tasks.read') OR c2c.has_org_permission(v_org, 'billing.read')) THEN
    RAISE EXCEPTION 'plan_permission_denied' USING ERRCODE = '42501';
  END IF;
  PERFORM c2c._plan_renew(v_org);
END $f$;

-- Is this feature in the current company's plan? Without a plan, everything is.
CREATE FUNCTION c2c.plan_allows(p_feature text) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
  SELECT coalesce((SELECT p_feature = ANY (p.features) FROM c2c.org_plans p
                    WHERE p.org_id = c2c.current_org_id() AND p.ended_at IS NULL), true)
$f$;

CREATE FUNCTION c2c._plan_staff() RETURNS void
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  IF NOT c2c.has_platform_permission('platform.config.manage') THEN
    RAISE EXCEPTION 'platform_permission_denied' USING ERRCODE = '42501';
  END IF;
END $f$;

CREATE FUNCTION c2c.platform_plans()
RETURNS TABLE (key text, name text, description text, monthly_cents integer, setup_cents integer,
               monthly_credits numeric, carry_over boolean, features text[], available boolean,
               updated_at timestamptz, companies bigint)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  PERFORM c2c._plan_staff();
  RETURN QUERY
    SELECT p.key, p.name, p.description, p.monthly_cents, p.setup_cents, p.monthly_credits, p.carry_over,
           p.features, p.available, p.updated_at,
           (SELECT count(*) FROM c2c.org_plans op JOIN c2c.organizations o ON o.id = op.org_id
             WHERE op.plan_key = p.key AND op.ended_at IS NULL AND o.deleted_at IS NULL)
      FROM c2c.plans p ORDER BY p.position;
END $f$;

-- Changes a plan for companies that start it from now on.
CREATE FUNCTION c2c.platform_plan_save(
  p_key text, p_name text, p_description text, p_monthly_cents integer, p_setup_cents integer,
  p_monthly_credits numeric, p_carry_over boolean, p_features text[], p_available boolean)
RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  PERFORM c2c._plan_staff();
  UPDATE c2c.plans p SET name = trim(p_name), description = trim(p_description), monthly_cents = p_monthly_cents,
         setup_cents = p_setup_cents, monthly_credits = p_monthly_credits, carry_over = p_carry_over,
         features = p_features, available = p_available, updated_at = now()
   WHERE p.key = p_key;
  RETURN FOUND;
END $f$;

-- Puts a company on a plan, ending the one it had, and gives the first month's credits. Price and
-- credits can be agreed for this company alone (left empty: the plan's own). The same key twice
-- changes nothing the second time.
CREATE FUNCTION c2c.platform_plan_start(
  p_org uuid, p_plan text, p_monthly_cents integer, p_monthly_credits numeric, p_note text, p_key text)
RETURNS TABLE (id uuid, applied boolean)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
#variable_conflict use_column
DECLARE
  v_plan c2c.plans%ROWTYPE;
  v_id uuid;
  v_org uuid;
BEGIN
  PERFORM c2c._plan_staff();
  PERFORM pg_advisory_xact_lock(hashtextextended('c2c.org_plan:' || p_org, 0));
  SELECT op.id, op.org_id INTO v_id, v_org FROM c2c.org_plans op WHERE op.request_key = p_key;
  IF FOUND THEN
    IF v_org <> p_org THEN RAISE EXCEPTION 'plan_key_reused' USING ERRCODE = '22023'; END IF;
    RETURN QUERY SELECT v_id, false;
    RETURN;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM c2c.organizations o WHERE o.id = p_org AND o.deleted_at IS NULL) THEN
    RAISE EXCEPTION 'plan_org_not_found' USING ERRCODE = 'P0002';
  END IF;
  SELECT * INTO v_plan FROM c2c.plans p WHERE p.key = p_plan;
  IF NOT FOUND OR NOT v_plan.available THEN
    RAISE EXCEPTION 'plan_not_available' USING ERRCODE = '22023';
  END IF;
  IF coalesce(p_monthly_cents, v_plan.monthly_cents) IS NULL THEN
    RAISE EXCEPTION 'plan_price_missing' USING ERRCODE = '22023';
  END IF;
  IF coalesce(p_monthly_credits, v_plan.monthly_credits) IS NULL THEN
    RAISE EXCEPTION 'plan_credits_missing' USING ERRCODE = '22023';
  END IF;
  PERFORM c2c._plan_renew(p_org);  -- months already begun belong to the old plan
  UPDATE c2c.org_plans op SET ended_at = now(), end_reason = 'Moved to the plan ' || v_plan.name
    WHERE op.org_id = p_org AND op.ended_at IS NULL;
  INSERT INTO c2c.org_plans (org_id, plan_key, plan_name, monthly_cents, setup_cents, monthly_credits,
                             carry_over, features, note, request_key, started_by)
  VALUES (p_org, v_plan.key, v_plan.name, coalesce(p_monthly_cents, v_plan.monthly_cents), v_plan.setup_cents,
          coalesce(p_monthly_credits, v_plan.monthly_credits), v_plan.carry_over, v_plan.features,
          nullif(trim(p_note), ''), p_key, c2c.current_user_id())
  RETURNING c2c.org_plans.id INTO v_id;
  PERFORM c2c._plan_renew(p_org);
  RETURN QUERY SELECT v_id, true;
END $f$;

-- Ends a company's plan. The credits it already has stay. Returns the plan's name, or NULL if none.
CREATE FUNCTION c2c.platform_plan_end(p_org uuid, p_reason text) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
DECLARE v_name text;
BEGIN
  PERFORM c2c._plan_staff();
  IF coalesce(char_length(trim(p_reason)), 0) < 3 THEN
    RAISE EXCEPTION 'plan_reason_missing' USING ERRCODE = '22023';
  END IF;
  PERFORM pg_advisory_xact_lock(hashtextextended('c2c.org_plan:' || p_org, 0));
  PERFORM c2c._plan_renew(p_org);
  UPDATE c2c.org_plans op SET ended_at = now(), end_reason = trim(p_reason)
    WHERE op.org_id = p_org AND op.ended_at IS NULL RETURNING op.plan_name INTO v_name;
  RETURN v_name;
END $f$;

-- Which plan each company is on, for the staff list. Gives due credits first, so the balances
-- read after it are current.
CREATE FUNCTION c2c.platform_org_plans()
RETURNS TABLE (org_id uuid, plan_key text, plan_name text, monthly_credits numeric, next_credits_at timestamptz)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
#variable_conflict use_column
DECLARE v_org uuid;
BEGIN
  IF NOT c2c.has_platform_permission('platform.orgs.read') THEN
    RAISE EXCEPTION 'platform_permission_denied' USING ERRCODE = '42501';
  END IF;
  FOR v_org IN SELECT p.org_id FROM c2c.org_plans p JOIN c2c.organizations o ON o.id = p.org_id
                WHERE p.ended_at IS NULL AND o.deleted_at IS NULL
                  AND p.started_at + make_interval(months => p.months_given) <= now() ORDER BY p.org_id LOOP
    PERFORM c2c._plan_renew(v_org);
  END LOOP;
  RETURN QUERY
    SELECT p.org_id, p.plan_key, p.plan_name, p.monthly_credits,
           p.started_at + make_interval(months => p.months_given)
      FROM c2c.org_plans p WHERE p.ended_at IS NULL;
END $f$;

REVOKE ALL ON FUNCTION c2c._plan_renew(uuid), c2c.plan_refresh(), c2c.plan_allows(text), c2c._plan_staff(),
  c2c.platform_plans(),
  c2c.platform_plan_save(text, text, text, integer, integer, numeric, boolean, text[], boolean),
  c2c.platform_plan_start(uuid, text, integer, numeric, text, text),
  c2c.platform_plan_end(uuid, text), c2c.platform_org_plans() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION c2c.plan_refresh(), c2c.plan_allows(text), c2c.platform_plans(),
  c2c.platform_plan_save(text, text, text, integer, integer, numeric, boolean, text[], boolean),
  c2c.platform_plan_start(uuid, text, integer, numeric, text, text),
  c2c.platform_plan_end(uuid, text), c2c.platform_org_plans() TO c2c_app;
"""


def _credit_functions(*, plans: bool) -> str:
    post = CREDIT_POST.replace("{MINUS}", "p_kind IN ('commit', 'expire')" if plans else "p_kind = 'commit'")
    post = post.replace("{LEDGER_MINUS}", "ct.kind IN ('commit', 'expire')" if plans else "ct.kind = 'commit'")
    return post + RESERVE.replace("{RENEW}", "PERFORM c2c._plan_renew(v_org);" if plans else "")


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(TABLES + _credit_functions(plans=True) + FUNCTIONS)


def downgrade() -> None:
    # Destructive: drops every company's plan history. Needs a backup and explicit approval. Refuses
    # (check constraint) if credits have expired, because the ledger cannot lose those entries.
    _exec(
        """
        ALTER TABLE c2c.credit_transactions DROP CONSTRAINT credit_transactions_kind_check;
        ALTER TABLE c2c.credit_transactions ADD CONSTRAINT credit_transactions_kind_check
          CHECK (kind IN ('grant', 'adjust', 'reserve', 'release', 'commit'));
        """
        + _credit_functions(plans=False)
        + """
        DROP FUNCTION c2c.platform_org_plans(), c2c.platform_plan_end(uuid, text),
          c2c.platform_plan_start(uuid, text, integer, numeric, text, text),
          c2c.platform_plan_save(text, text, text, integer, integer, numeric, boolean, text[], boolean),
          c2c.platform_plans(), c2c._plan_staff(), c2c.plan_allows(text), c2c.plan_refresh(), c2c._plan_renew(uuid);
        DROP TABLE c2c.org_plans, c2c.plans;
        """
    )
