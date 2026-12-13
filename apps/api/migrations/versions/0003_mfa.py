"""Two-factor sign-in (MFA) support.

Revision ID: 0003_mfa
Revises: 0002_org_lifecycle_platform
Create Date: 2026-12-13

Supabase Auth keeps factors in auth.mfa_factors, which the runtime role cannot read. This narrow
SECURITY DEFINER function answers one question about the *current* user only (from the request
context, never a parameter, so nobody can probe other accounts): has this person switched on
two-factor sign-in? The API then refuses password-only sessions for them (DECISION_LOG D-27).

Outside Supabase (plain PostgreSQL in tests) auth.mfa_factors may not exist; the function then
returns false.
"""

from alembic import op

revision = "0003_mfa"
down_revision = "0002_org_lifecycle_platform"
branch_labels = None
depends_on = None

SQL = r"""
CREATE FUNCTION c2c.current_user_has_mfa() RETURNS boolean
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
DECLARE
  uid uuid := c2c.current_user_id();
BEGIN
  IF uid IS NULL OR to_regclass('auth.mfa_factors') IS NULL THEN
    RETURN false;
  END IF;
  RETURN EXISTS (SELECT 1 FROM auth.mfa_factors f WHERE f.user_id = uid AND f.status::text = 'verified');
END $f$;

REVOKE ALL ON FUNCTION c2c.current_user_has_mfa() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION c2c.current_user_has_mfa() TO c2c_app;
"""


def upgrade() -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(SQL))


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS c2c.current_user_has_mfa()")
