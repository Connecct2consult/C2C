"""Saved business reports (Phase 3 step 7, backlog E9-6).

Revision ID: 0011_business_reports
Revises: 0010_notifications
Create Date: 2026-12-17

A report is a snapshot: when someone creates one, the API counts the organisation's own records
for the chosen dates and stores the numbers together with the ids of the records behind them,
so every number keeps a link to its source (spec Part 15). Reports are never edited afterwards.
  * business.read   - see the organisation's reports;
  * business.write  - create a report (as yourself);
  * business.delete - delete one.
Rows are visible only inside their own organisation (Row Level Security on org_id = the verified
organisation of the request). No UPDATE is granted at all. Purely additive.
"""

from alembic import op

revision = "0011_business_reports"
down_revision = "0010_notifications"
branch_labels = None
depends_on = None

SQL = r"""
CREATE TABLE c2c.business_reports (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id       uuid NOT NULL REFERENCES c2c.organizations(id),
  title        text NOT NULL CHECK (char_length(title) BETWEEN 2 AND 200),
  period_start date NOT NULL,
  period_end   date NOT NULL,
  content      jsonb NOT NULL CHECK (jsonb_typeof(content) = 'object' AND pg_column_size(content) < 1000000),
  created_by   uuid NOT NULL REFERENCES c2c.users(id),
  created_at   timestamptz NOT NULL DEFAULT now(),
  CHECK (period_end >= period_start AND period_end - period_start <= 366)
);
CREATE INDEX business_reports_org_idx ON c2c.business_reports (org_id, created_at DESC);

ALTER TABLE c2c.business_reports ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON c2c.business_reports FROM PUBLIC;
GRANT SELECT, INSERT, DELETE ON c2c.business_reports TO c2c_app;
CREATE POLICY business_reports_select ON c2c.business_reports FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'business.read'));
CREATE POLICY business_reports_insert ON c2c.business_reports FOR INSERT TO c2c_app
  WITH CHECK (org_id = c2c.current_org_id() AND created_by = c2c.current_user_id()
              AND c2c.has_org_permission(org_id, 'business.write'));
CREATE POLICY business_reports_delete ON c2c.business_reports FOR DELETE TO c2c_app
  USING (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'business.delete'));
"""


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(SQL)


def downgrade() -> None:
    # Destructive: drops every saved report. Requires a backup and explicit approval.
    _exec("DROP TABLE IF EXISTS c2c.business_reports;")
