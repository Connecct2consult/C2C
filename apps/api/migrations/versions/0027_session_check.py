"""Signed-out sessions stop working at once (Part 18 / E10-1 sign-out gap).

Revision ID: 0027_session_check
Revises: 0026_ai_test_organizations
Create Date: 2026-12-22

A Supabase access token stays cryptographically valid until it expires (1 hour by default), even
after the person signs out. Sign-out deletes the row in auth.sessions, and every token carries its
session id, so the API asks the database whether that session still exists.

The runtime role cannot read auth.sessions. This narrow SECURITY DEFINER function answers only for
the *current* user (from the request context): a session id belonging to someone else is reported
as not active, so nobody can probe other accounts.

Outside Supabase (plain PostgreSQL in tests) auth.sessions may not exist; the function then returns
true, because there is nothing to check against.
"""

from alembic import op

revision = "0027_session_check"
down_revision = "0026_ai_test_organizations"
branch_labels = None
depends_on = None

SQL = r"""
CREATE FUNCTION c2c.current_session_is_active(sid uuid) RETURNS boolean
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
DECLARE
  uid uuid := c2c.current_user_id();
BEGIN
  IF to_regclass('auth.sessions') IS NULL THEN
    RETURN true;
  END IF;
  IF uid IS NULL OR sid IS NULL THEN
    RETURN false;
  END IF;
  RETURN EXISTS (
    SELECT 1 FROM auth.sessions s
    WHERE s.id = sid AND s.user_id = uid AND (s.not_after IS NULL OR s.not_after > now())
  );
END $f$;

REVOKE ALL ON FUNCTION c2c.current_session_is_active(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION c2c.current_session_is_active(uuid) TO c2c_app;
"""


def upgrade() -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(SQL))


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS c2c.current_session_is_active(uuid)")
