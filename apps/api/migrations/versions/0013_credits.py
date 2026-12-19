"""AI credits: a wallet per organisation and an append-only ledger (spec Part 12 "Credit engine",
backlog E2-7).

* ``credit_wallets``: one row per organisation: ``balance`` (credits owned) and ``reserved``
  (credits set aside for requests still running). Available = balance - reserved.
* ``credit_transactions``: the ledger. Every change to a wallet is one row here, written in the
  same transaction, with the balance afterwards. Rows can never be changed or deleted (trigger,
  for every database role). Each row has an idempotency key that is unique per organisation, so
  the same reservation or charge can never be posted twice, even when a step is retried.

Kinds: ``grant`` (credits given: introductory or bought), ``adjust`` (staff correction, with a
reason), ``reserve`` / ``release`` (set aside when a request starts, freed when it ends) and
``commit`` (the actual charge for a request's finished work).

Nobody writes the tables directly. The API calls these functions, which check permissions:
* ``credit_reserve_task`` / ``credit_settle_task``: the task's creator (the runner acts as them),
  with ``tasks.create``. Settling charges what the finished steps used, minus what this task was
  already charged, and frees whatever it still has reserved, so running it twice charges nothing
  more.
* ``credit_adjust``: C2C staff with ``platform.config.manage``; a reason is required.
* ``platform_credit_wallets``: staff with ``platform.orgs.read`` see balances (numbers only).

Every organisation gets 5 introductory credits (spec Part 12: 3 to 5 for new prospects): new ones
through a trigger, existing ones below. ``tasks.credits`` keeps what each request was charged.

Visibility: the balance is visible to members who can read AI tasks or billing; the ledger to
members with ``billing.read``. Purely additive.
"""

from alembic import op

revision = "0013_credits"
down_revision = "0012_ai_tasks"
branch_labels = None
depends_on = None

INTRO_CREDITS = "5"

SQL = r"""
CREATE TABLE c2c.credit_wallets (
  org_id     uuid PRIMARY KEY REFERENCES c2c.organizations(id),
  balance    numeric(14, 3) NOT NULL DEFAULT 0,
  reserved   numeric(14, 3) NOT NULL DEFAULT 0 CHECK (reserved >= 0),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE c2c.credit_transactions (
  id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  org_id          uuid NOT NULL REFERENCES c2c.organizations(id),
  kind            text NOT NULL CHECK (kind IN ('grant', 'adjust', 'reserve', 'release', 'commit')),
  amount          numeric(14, 3) NOT NULL,
  balance_after   numeric(14, 3) NOT NULL,
  reserved_after  numeric(14, 3) NOT NULL,
  task_id         uuid REFERENCES c2c.tasks(id),
  idempotency_key text NOT NULL CHECK (char_length(idempotency_key) BETWEEN 3 AND 200),
  reason          text CHECK (char_length(reason) <= 300),
  details         jsonb NOT NULL DEFAULT '{}'::jsonb
                  CHECK (jsonb_typeof(details) = 'object' AND pg_column_size(details) < 4000),
  actor_id        uuid REFERENCES c2c.users(id),
  created_at      timestamptz NOT NULL DEFAULT now(),
  UNIQUE (org_id, idempotency_key),
  CHECK (CASE kind WHEN 'adjust' THEN amount <> 0 ELSE amount > 0 END),
  CHECK (kind NOT IN ('reserve', 'release', 'commit') OR task_id IS NOT NULL),
  CHECK (kind <> 'adjust' OR reason IS NOT NULL)
);
CREATE INDEX credit_transactions_org_idx ON c2c.credit_transactions (org_id, id DESC);
CREATE INDEX credit_transactions_task_idx ON c2c.credit_transactions (task_id) WHERE task_id IS NOT NULL;

ALTER TABLE c2c.tasks ADD COLUMN credits numeric(12, 3) NOT NULL DEFAULT 0;
GRANT UPDATE (credits) ON c2c.tasks TO c2c_app;

-- The ledger is append-only for everyone, the owner included.
CREATE FUNCTION c2c.credit_ledger_immutable() RETURNS trigger LANGUAGE plpgsql AS $f$
BEGIN
  RAISE EXCEPTION 'credit_ledger_is_append_only' USING ERRCODE = '42501';
END $f$;
CREATE TRIGGER trg_credit_ledger_immutable BEFORE UPDATE OR DELETE ON c2c.credit_transactions
  FOR EACH ROW EXECUTE FUNCTION c2c.credit_ledger_immutable();
CREATE TRIGGER trg_credit_ledger_no_truncate BEFORE TRUNCATE ON c2c.credit_transactions
  FOR EACH STATEMENT EXECUTE FUNCTION c2c.credit_ledger_immutable();

ALTER TABLE c2c.credit_wallets ENABLE ROW LEVEL SECURITY;
ALTER TABLE c2c.credit_transactions ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON c2c.credit_wallets, c2c.credit_transactions FROM PUBLIC;
GRANT SELECT ON c2c.credit_wallets, c2c.credit_transactions TO c2c_app;

CREATE POLICY credit_wallets_select ON c2c.credit_wallets FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id()
         AND (c2c.has_org_permission(org_id, 'tasks.read') OR c2c.has_org_permission(org_id, 'billing.read')));
CREATE POLICY credit_transactions_select ON c2c.credit_transactions FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'billing.read'));

-- Posts one ledger row and updates the wallet, unless this key was already posted (then returns
-- the earlier row with applied = false). Internal: callers check permissions first.
CREATE FUNCTION c2c._credit_post(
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
  ELSIF p_kind = 'commit' THEN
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

-- The task must be the current person's own, in the current organisation, and they must be
-- allowed to create tasks there. Returns the task's organisation.
CREATE FUNCTION c2c._credit_task_org(p_task uuid) RETURNS uuid
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
DECLARE v_org uuid;
BEGIN
  SELECT t.org_id INTO v_org FROM c2c.tasks t
    WHERE t.id = p_task AND t.org_id = c2c.current_org_id() AND t.created_by = c2c.current_user_id();
  IF v_org IS NULL OR NOT c2c.has_org_permission(v_org, 'tasks.create') THEN
    RAISE EXCEPTION 'credit_permission_denied' USING ERRCODE = '42501';
  END IF;
  RETURN v_org;
END $f$;

-- Sets credits aside for a request: p_amount, or what is available if less, but at least p_min
-- must be available (else 'credits_insufficient'). Returns the amount reserved under this key.
CREATE FUNCTION c2c.credit_reserve_task(p_task uuid, p_amount numeric, p_min numeric, p_key text)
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

-- Ends a request's use of credits: charges p_total (what its finished work cost) minus what this
-- task was already charged, and frees everything it still has reserved. Safe to call again:
-- nothing more is charged. Returns the amount charged by this call.
CREATE FUNCTION c2c.credit_settle_task(p_task uuid, p_total numeric, p_key text, p_details jsonb)
RETURNS numeric
LANGUAGE plpgsql SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
DECLARE
  v_org uuid := c2c._credit_task_org(p_task);
  v_charged numeric;
  v_open numeric;
  v_delta numeric := 0;
BEGIN
  IF p_total < 0 THEN
    RAISE EXCEPTION 'credit_invalid_amount' USING ERRCODE = '22023';
  END IF;
  INSERT INTO c2c.credit_wallets AS cw (org_id) VALUES (v_org) ON CONFLICT ON CONSTRAINT credit_wallets_pkey DO NOTHING;
  PERFORM 1 FROM c2c.credit_wallets cw WHERE cw.org_id = v_org FOR UPDATE;
  SELECT coalesce(sum(ct.amount) FILTER (WHERE ct.kind = 'commit'), 0),
         coalesce(sum(ct.amount) FILTER (WHERE ct.kind = 'reserve'), 0)
           - coalesce(sum(ct.amount) FILTER (WHERE ct.kind = 'release'), 0)
    INTO v_charged, v_open
    FROM c2c.credit_transactions ct WHERE ct.task_id = p_task;
  IF p_total > v_charged THEN
    v_delta := p_total - v_charged;
    PERFORM c2c._credit_post(v_org, 'commit', v_delta, p_key || ':commit', p_task, NULL, p_details);
  END IF;
  IF v_open > 0 THEN
    PERFORM c2c._credit_post(v_org, 'release', v_open, p_key || ':release', p_task, NULL, '{}'::jsonb);
  END IF;
  RETURN v_delta;
END $f$;

-- Staff: add (positive) or remove (negative) credits, with a reason.
CREATE FUNCTION c2c.credit_adjust(p_org uuid, p_amount numeric, p_reason text, p_key text)
RETURNS TABLE (tx_id bigint, applied boolean, new_balance numeric, new_reserved numeric)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  IF NOT c2c.has_platform_permission('platform.config.manage') THEN
    RAISE EXCEPTION 'platform_permission_denied' USING ERRCODE = '42501';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM c2c.organizations o WHERE o.id = p_org AND o.deleted_at IS NULL) THEN
    RAISE EXCEPTION 'credit_org_not_found' USING ERRCODE = 'P0002';
  END IF;
  IF p_amount = 0 OR abs(p_amount) > 100000 OR coalesce(char_length(trim(p_reason)), 0) < 3 THEN
    RAISE EXCEPTION 'credit_invalid_amount' USING ERRCODE = '22023';
  END IF;
  RETURN QUERY SELECT * FROM c2c._credit_post(p_org, 'adjust', p_amount, p_key, NULL, trim(p_reason), '{}'::jsonb);
END $f$;

CREATE FUNCTION c2c.platform_credit_wallets()
RETURNS TABLE (org_id uuid, balance numeric, reserved numeric, updated_at timestamptz)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  IF NOT c2c.has_platform_permission('platform.orgs.read') THEN
    RAISE EXCEPTION 'platform_permission_denied' USING ERRCODE = '42501';
  END IF;
  RETURN QUERY SELECT w.org_id, w.balance, w.reserved, w.updated_at FROM c2c.credit_wallets w;
END $f$;

-- Introductory credits for every new organisation.
CREATE FUNCTION c2c.credit_intro_grant() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  PERFORM c2c._credit_post(NEW.id, 'grant', {INTRO}, 'intro', NULL, 'Introductory credits', '{}'::jsonb);
  RETURN NEW;
END $f$;
CREATE TRIGGER trg_credit_intro_grant AFTER INSERT ON c2c.organizations
  FOR EACH ROW EXECUTE FUNCTION c2c.credit_intro_grant();

REVOKE ALL ON FUNCTION c2c.credit_ledger_immutable(), c2c._credit_post(uuid, text, numeric, text, uuid, text, jsonb),
  c2c._credit_task_org(uuid), c2c.credit_reserve_task(uuid, numeric, numeric, text),
  c2c.credit_settle_task(uuid, numeric, text, jsonb), c2c.credit_adjust(uuid, numeric, text, text),
  c2c.platform_credit_wallets(), c2c.credit_intro_grant() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION c2c.credit_reserve_task(uuid, numeric, numeric, text),
  c2c.credit_settle_task(uuid, numeric, text, jsonb), c2c.credit_adjust(uuid, numeric, text, text),
  c2c.platform_credit_wallets() TO c2c_app;

-- Existing organisations get the same introductory credits.
SELECT c2c._credit_post(o.id, 'grant', {INTRO}, 'intro', NULL, 'Introductory credits', '{}'::jsonb)
  FROM c2c.organizations o WHERE o.deleted_at IS NULL;
""".replace("{INTRO}", INTRO_CREDITS)


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(SQL)


def downgrade() -> None:
    # Destructive: drops every organisation's credit balance and history. Requires a backup and
    # explicit approval.
    _exec(
        """
        DROP TRIGGER IF EXISTS trg_credit_intro_grant ON c2c.organizations;
        DROP FUNCTION IF EXISTS c2c.credit_intro_grant(), c2c.platform_credit_wallets(),
          c2c.credit_adjust(uuid, numeric, text, text), c2c.credit_settle_task(uuid, numeric, text, jsonb),
          c2c.credit_reserve_task(uuid, numeric, numeric, text), c2c._credit_task_org(uuid),
          c2c._credit_post(uuid, text, numeric, text, uuid, text, jsonb);
        DROP TABLE IF EXISTS c2c.credit_transactions, c2c.credit_wallets;
        DROP FUNCTION IF EXISTS c2c.credit_ledger_immutable();
        ALTER TABLE c2c.tasks DROP COLUMN IF EXISTS credits;
        """
    )
