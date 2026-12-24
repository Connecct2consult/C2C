"""Credit reconciliation: does every wallet equal what its ledger adds up to? (backlog E8-7, risk R-09)

Revision ID: 0029_credit_reconciliation
Revises: 0028_agent_answer_checks
Create Date: 2026-12-24

``credit_wallets`` holds running totals; ``credit_transactions`` is the append-only truth. They are
written together, so they can only differ after a bug or a change made outside the functions.

* ``_credit_mismatches()``: the wallets that differ, with both sets of figures. Not granted to the
  runtime role; the nightly backup job runs it on the restored copy of the database.
* ``platform_credit_check()``: the same for C2C staff with ``platform.audit.read``, live.

It only reports. A wrong balance is corrected by a person, never automatically: which side is wrong
has to be understood first. Purely additive.
"""

from alembic import op

revision = "0029_credit_reconciliation"
down_revision = "0028_agent_answer_checks"
branch_labels = None
depends_on = None

SQL = r"""
CREATE FUNCTION c2c._credit_mismatches()
RETURNS TABLE (org_id uuid, balance numeric, ledger_balance numeric, reserved numeric, ledger_reserved numeric)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
  WITH ledger AS (
    SELECT ct.org_id,
           sum(CASE WHEN ct.kind IN ('grant', 'adjust') THEN ct.amount
                    WHEN ct.kind = 'commit' THEN -ct.amount ELSE 0 END) AS balance,
           sum(CASE ct.kind WHEN 'reserve' THEN ct.amount WHEN 'release' THEN -ct.amount ELSE 0 END) AS reserved
      FROM c2c.credit_transactions ct GROUP BY ct.org_id
  )
  SELECT coalesce(w.org_id, l.org_id), coalesce(w.balance, 0), coalesce(l.balance, 0),
         coalesce(w.reserved, 0), coalesce(l.reserved, 0)
    FROM c2c.credit_wallets w FULL JOIN ledger l ON l.org_id = w.org_id
   WHERE coalesce(w.balance, 0) <> coalesce(l.balance, 0) OR coalesce(w.reserved, 0) <> coalesce(l.reserved, 0)
$f$;

CREATE FUNCTION c2c.platform_credit_check()
RETURNS TABLE (org_id uuid, org_name text, balance numeric, ledger_balance numeric,
               reserved numeric, ledger_reserved numeric)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  IF NOT c2c.has_platform_permission('platform.audit.read') THEN
    RAISE EXCEPTION 'platform_permission_denied' USING ERRCODE = '42501';
  END IF;
  RETURN QUERY
    SELECT m.org_id, o.name::text, m.balance, m.ledger_balance, m.reserved, m.ledger_reserved
      FROM c2c._credit_mismatches() m JOIN c2c.organizations o ON o.id = m.org_id ORDER BY o.name;
END $f$;

REVOKE ALL ON FUNCTION c2c._credit_mismatches(), c2c.platform_credit_check() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION c2c.platform_credit_check() TO c2c_app;
"""


def upgrade() -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(SQL))


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS c2c.platform_credit_check()")
    op.execute("DROP FUNCTION IF EXISTS c2c._credit_mismatches()")
