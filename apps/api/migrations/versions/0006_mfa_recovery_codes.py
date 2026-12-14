"""Two-factor recovery codes (lost phone).

Revision ID: 0006_mfa_recovery_codes
Revises: 0005_website_enquiries
Create Date: 2026-12-14

Each person can hold up to 10 one-time recovery codes. Only a SHA-256 hash of each code is stored
(codes carry 80 random bits, so the hash cannot be reversed by guessing). Row-level security limits
every row to its owner: the API can only ever see or use the signed-in person's own codes.
"""

from alembic import op

revision = "0006_mfa_recovery_codes"
down_revision = "0005_website_enquiries"
branch_labels = None
depends_on = None

SQL = r"""
CREATE TABLE c2c.mfa_recovery_codes (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     uuid NOT NULL REFERENCES c2c.users(id) ON DELETE CASCADE,
  code_hash   bytea NOT NULL UNIQUE CHECK (octet_length(code_hash) = 32),
  used_at     timestamptz,
  created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX mfa_recovery_codes_user_idx ON c2c.mfa_recovery_codes (user_id);

ALTER TABLE c2c.mfa_recovery_codes ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON c2c.mfa_recovery_codes FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE, DELETE ON c2c.mfa_recovery_codes TO c2c_app;

CREATE POLICY mfa_codes_own ON c2c.mfa_recovery_codes FOR ALL TO c2c_app
  USING (user_id = c2c.current_user_id()) WITH CHECK (user_id = c2c.current_user_id());
"""


def upgrade() -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(SQL))


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS c2c.mfa_recovery_codes")
