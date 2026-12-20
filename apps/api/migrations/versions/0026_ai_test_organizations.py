"""Companies that hold made-up data only, the only ones free trial AI services may serve (D-09).

The AI gateway may fall back to free trial services (NVIDIA, Cerebras, Groq) when Cloudflare's
free allowance is used up. Their terms allow testing only, or let them keep or learn from prompts,
so they must never see a real client's data. A company is treated as real unless it is listed here.

* ``c2c.ai_test_organizations`` - one row per made-up-data company (test link, evals).
* The app can only read its own company's row; it can never add or remove one. Operators list a
  company with plain SQL as the database owner (see DECISION_LOG D-09).
"""

from alembic import op

revision = "0026_ai_test_organizations"
down_revision = "0025_credit_floor"
branch_labels = None
depends_on = None

UPGRADE_SQL = """
CREATE TABLE c2c.ai_test_organizations (
  org_id     uuid PRIMARY KEY REFERENCES c2c.organizations(id) ON DELETE CASCADE,
  note       text NOT NULL DEFAULT '',
  marked_at  timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE c2c.ai_test_organizations ENABLE ROW LEVEL SECURITY;
CREATE POLICY ai_test_orgs_select ON c2c.ai_test_organizations FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id());
GRANT SELECT ON c2c.ai_test_organizations TO c2c_app;
"""

DOWNGRADE_SQL = """
DROP TABLE IF EXISTS c2c.ai_test_organizations;
"""


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(UPGRADE_SQL)


def downgrade() -> None:
    _exec(DOWNGRADE_SQL)
