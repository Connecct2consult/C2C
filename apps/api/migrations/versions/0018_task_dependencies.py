"""Work shared between several specialists (backlog E4-1).

The Executive AI may give one request to up to three specialists. ``task_dependencies`` records
which specialist step waits for which: step ``step_position`` starts only when step ``depends_on``
has finished, and receives its work. A step can only wait for an earlier one
(``depends_on < step_position``), so the plan can never go round in a circle. Steps with nothing
to wait for run at the same time.

Rows follow their request, like its steps: visible and writable only by the person who made it
(RLS as in migration 0012). Never changed after they are written. Purely additive.
"""

from alembic import op

revision = "0018_task_dependencies"
down_revision = "0017_platform_ai_runs"
branch_labels = None
depends_on = None

SQL = r"""
CREATE TABLE c2c.task_dependencies (
  task_id       uuid NOT NULL REFERENCES c2c.tasks(id) ON DELETE CASCADE,
  org_id        uuid NOT NULL REFERENCES c2c.organizations(id),
  step_position smallint NOT NULL CHECK (step_position BETWEEN 1 AND 20),
  depends_on    smallint NOT NULL CHECK (depends_on BETWEEN 1 AND 20),
  created_at    timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (task_id, step_position, depends_on),
  CHECK (depends_on < step_position)
);

ALTER TABLE c2c.task_dependencies ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON c2c.task_dependencies FROM PUBLIC;
GRANT SELECT, INSERT ON c2c.task_dependencies TO c2c_app;

CREATE POLICY task_dependencies_select ON c2c.task_dependencies FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id()
         AND EXISTS (SELECT 1 FROM c2c.tasks t WHERE t.id = task_dependencies.task_id));
CREATE POLICY task_dependencies_insert ON c2c.task_dependencies FOR INSERT TO c2c_app
  WITH CHECK (org_id = c2c.current_org_id() AND EXISTS (
    SELECT 1 FROM c2c.tasks t WHERE t.id = task_dependencies.task_id AND t.org_id = task_dependencies.org_id
      AND c2c.has_org_permission(t.org_id, 'tasks.create')));
"""


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(SQL)


def downgrade() -> None:
    _exec("DROP TABLE IF EXISTS c2c.task_dependencies;")
