"""Staff activity log for C2C staff.

Revision ID: 0004_platform_audit
Revises: 0003_mfa
Create Date: 2026-12-13

Staff never receive tenant rows. This SECURITY DEFINER function returns only *platform-level* audit
events (org_id IS NULL: staff role grants and revokes, staff tool use), never customer activity, and
only to holders of platform.audit.read. IP addresses and user agents are left out.
"""

from alembic import op

revision = "0004_platform_audit"
down_revision = "0003_mfa"
branch_labels = None
depends_on = None

SQL = r"""
CREATE FUNCTION c2c.platform_audit_log(p_limit integer DEFAULT 100)
RETURNS TABLE (id bigint, created_at timestamptz, action text, actor_email text,
               target_type text, target_email text, metadata jsonb)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  IF NOT c2c.has_platform_permission('platform.audit.read') THEN
    RAISE EXCEPTION 'platform_permission_denied' USING ERRCODE = '42501';
  END IF;
  RETURN QUERY
    SELECT a.id, a.created_at, a.action::text, actor.email::text, a.target_type::text,
           CASE WHEN a.target_type = 'user' THEN target.email::text END, a.metadata
    FROM c2c.audit_logs a
    LEFT JOIN c2c.users actor ON actor.id = a.actor_user_id
    LEFT JOIN c2c.users target ON a.target_type = 'user' AND target.id::text = a.target_id
    WHERE a.org_id IS NULL AND a.action LIKE 'platform.%'
    ORDER BY a.created_at DESC, a.id DESC
    LIMIT least(greatest(coalesce(p_limit, 100), 1), 500);
END $f$;

REVOKE ALL ON FUNCTION c2c.platform_audit_log(integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION c2c.platform_audit_log(integer) TO c2c_app;
"""


def upgrade() -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(SQL))


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS c2c.platform_audit_log(integer)")
