"""What a request's unusable AI answers used (D-09, founder 2026-12-25).

Revision ID: 0032_unusable_answers
Revises: 0031_plans
Create Date: 2026-12-25

``c2c.task_unusable_units(task)``: the measured units of this request's answers that could not be
used (``usage_records.outcome = 'invalid_answer'``). The runner leaves them out when it checks what
the company can still afford, so a bad answer cannot stop the request before another try; they
still count towards the fixed limit per request. Usage records are only visible to billing people
(0015), so the runner needs this function; same permissions as ``credit_task_budget`` (the
request's creator, with ``tasks.create``). Additive: no table changes.
"""

from alembic import op

revision = "0032_unusable_answers"
down_revision = "0031_plans"
branch_labels = None
depends_on = None

UPGRADE_SQL = r"""
CREATE FUNCTION c2c.task_unusable_units(p_task uuid) RETURNS numeric
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
DECLARE
  v_org uuid := c2c._credit_task_org(p_task);
BEGIN
  RETURN (SELECT coalesce(sum(u.units), 0) FROM c2c.usage_records u
           WHERE u.task_id = p_task AND u.org_id = v_org AND u.outcome = 'invalid_answer');
END $f$;
REVOKE ALL ON FUNCTION c2c.task_unusable_units(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION c2c.task_unusable_units(uuid) TO c2c_app;
"""


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(UPGRADE_SQL)


def downgrade() -> None:
    _exec("DROP FUNCTION c2c.task_unusable_units(uuid);")
