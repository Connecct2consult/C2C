"""AI and approval figures for the founder overview (backlog E9-2, spec Part 11).

Staff with ``platform.audit.read`` see exact counts on the founder overview, where the AI
execution log (migration 0017) returns at most 500 rows and would undercount:

* ``platform_ai_summary(p_days)``: AI requests by status and the credits they used, for the
  last ``p_days`` days ("current") and the ``p_days`` days before that ("previous").
* ``platform_approval_summary()``: approval requests still waiting for a decision across all
  organisations: how many, how many have waited over two days, in how many companies, and
  since when the oldest has waited.

Numbers and times only: never a request, title, answer, approval summary or payload.
Read-only: two new functions and their grants; no DROP, UPDATE or DELETE, and no data changes.
"""

from alembic import op

revision = "0036_founder_ai_figures"
down_revision = "0035_company_features"
branch_labels = None
depends_on = None

SQL = r"""
CREATE FUNCTION c2c.platform_ai_summary(p_days integer)
RETURNS TABLE (period text, status text, requests bigint, credits numeric)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
DECLARE
  d interval := make_interval(days => greatest(1, least(p_days, 183)));
BEGIN
  PERFORM c2c._platform_ai_log_check();
  RETURN QUERY
    SELECT CASE WHEN t.created_at >= now() - d THEN 'current' ELSE 'previous' END,
           t.status::text, count(*), coalesce(sum(t.credits), 0)
    FROM c2c.tasks t
    WHERE t.created_at >= now() - 2 * d
    GROUP BY 1, 2
    ORDER BY 1, 2;
END $f$;

CREATE FUNCTION c2c.platform_approval_summary()
RETURNS TABLE (pending bigint, pending_over_2_days bigint, companies bigint, oldest_pending_at timestamptz)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  PERFORM c2c._platform_ai_log_check();
  RETURN QUERY
    SELECT count(*),
           count(*) FILTER (WHERE a.created_at < now() - interval '2 days'),
           count(DISTINCT a.org_id),
           min(a.created_at)
    FROM c2c.approval_requests a
    WHERE a.status = 'pending';
END $f$;

REVOKE ALL ON FUNCTION c2c.platform_ai_summary(integer) FROM PUBLIC;
REVOKE ALL ON FUNCTION c2c.platform_approval_summary() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION c2c.platform_ai_summary(integer) TO c2c_app;
GRANT EXECUTE ON FUNCTION c2c.platform_approval_summary() TO c2c_app;
"""


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(SQL)


def downgrade() -> None:
    _exec(
        """
        DROP FUNCTION IF EXISTS c2c.platform_approval_summary();
        DROP FUNCTION IF EXISTS c2c.platform_ai_summary(integer);
        """
    )
