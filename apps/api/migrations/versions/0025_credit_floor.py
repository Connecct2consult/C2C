"""Credits never go below zero (fix found while testing E6-2).

Before: a request set aside what the company had left (as little as 0.5 credits), ran until the
fixed per-request limit, and was then charged its full cost, so a company could go negative.

Now:

* ``c2c.credit_task_budget(task)`` - what this request may cost in total right now: what it was
  already charged on earlier attempts plus what it has set aside. The runner stops a request
  once its finished work reaches this (as well as the fixed per-request limit).
* ``c2c.credit_settle_task`` charges at most what the company can cover without touching other
  requests' reservations. Anything beyond (at most the last step's overrun) is not charged and
  is written in the ledger entry's details as ``waived``.

Same permissions as 0013 (the request's creator, with ``tasks.create``). No table changes.
"""

from alembic import op

revision = "0025_credit_floor"
down_revision = "0024_task_follow_ups"
branch_labels = None
depends_on = None

UPGRADE_SQL = r"""
CREATE FUNCTION c2c.credit_task_budget(p_task uuid) RETURNS numeric
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
DECLARE
  v_org uuid := c2c._credit_task_org(p_task);
  v_total numeric;
BEGIN
  SELECT coalesce(sum(ct.amount) FILTER (WHERE ct.kind = 'commit'), 0)
         + coalesce(sum(ct.amount) FILTER (WHERE ct.kind = 'reserve'), 0)
         - coalesce(sum(ct.amount) FILTER (WHERE ct.kind = 'release'), 0)
    INTO v_total
    FROM c2c.credit_transactions ct WHERE ct.task_id = p_task AND ct.org_id = v_org;
  RETURN greatest(v_total, 0);
END $f$;

CREATE OR REPLACE FUNCTION c2c.credit_settle_task(p_task uuid, p_total numeric, p_key text, p_details jsonb)
RETURNS numeric
LANGUAGE plpgsql SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
DECLARE
  v_org uuid := c2c._credit_task_org(p_task);
  v_balance numeric;
  v_reserved numeric;
  v_charged numeric;
  v_open numeric;
  v_due numeric := 0;
  v_delta numeric := 0;
  v_cover numeric;
BEGIN
  IF p_total < 0 THEN
    RAISE EXCEPTION 'credit_invalid_amount' USING ERRCODE = '22023';
  END IF;
  INSERT INTO c2c.credit_wallets AS cw (org_id) VALUES (v_org) ON CONFLICT ON CONSTRAINT credit_wallets_pkey DO NOTHING;
  SELECT cw.balance, cw.reserved INTO v_balance, v_reserved FROM c2c.credit_wallets cw WHERE cw.org_id = v_org FOR UPDATE;
  SELECT coalesce(sum(ct.amount) FILTER (WHERE ct.kind = 'commit'), 0),
         coalesce(sum(ct.amount) FILTER (WHERE ct.kind = 'reserve'), 0)
           - coalesce(sum(ct.amount) FILTER (WHERE ct.kind = 'release'), 0)
    INTO v_charged, v_open
    FROM c2c.credit_transactions ct WHERE ct.task_id = p_task;
  IF p_total > v_charged THEN
    v_due := p_total - v_charged;
    -- What the company can pay without going below zero or using other requests' reservations.
    v_cover := greatest(v_balance - (v_reserved - greatest(v_open, 0)), 0);
    v_delta := least(v_due, v_cover);
    IF v_delta > 0 THEN
      PERFORM c2c._credit_post(v_org, 'commit', v_delta, p_key || ':commit', p_task, NULL,
        CASE WHEN v_due > v_delta THEN p_details || jsonb_build_object('waived', v_due - v_delta) ELSE p_details END);
    END IF;
  END IF;
  IF v_open > 0 THEN
    PERFORM c2c._credit_post(v_org, 'release', v_open, p_key || ':release', p_task, NULL, '{}'::jsonb);
  END IF;
  RETURN v_delta;
END $f$;

REVOKE ALL ON FUNCTION c2c.credit_task_budget(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION c2c.credit_task_budget(uuid) TO c2c_app;
"""

# The settle function as migration 0013 created it.
DOWNGRADE_SQL = r"""
DROP FUNCTION IF EXISTS c2c.credit_task_budget(uuid);

CREATE OR REPLACE FUNCTION c2c.credit_settle_task(p_task uuid, p_total numeric, p_key text, p_details jsonb)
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
"""


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(UPGRADE_SQL)


def downgrade() -> None:
    _exec(DOWNGRADE_SQL)
