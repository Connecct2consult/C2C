"""Follow-up requests: a request can continue an earlier one (backlog E6-2, conversation history).

* ``c2c.tasks.follows_task_id`` - the earlier request this one follows. Set once, when the request
  is made (the app may not update it: no column grant), and cleared if the earlier one is deleted.
* A trigger refuses a follow-up of a request the person cannot see. It reads the earlier request
  with the caller's rights, so row-level security (0012: only its creator, in that company) makes
  another person's request, or one from another company, look missing. Only a finished
  (``completed``) request can be followed.

The orchestrator gives the AI team the earlier questions and answers of the conversation as
context. Purely additive.
"""

from alembic import op

revision = "0024_task_follow_ups"
down_revision = "0023_approval_notifications"
branch_labels = None
depends_on = None

UPGRADE_SQL = r"""
ALTER TABLE c2c.tasks ADD COLUMN follows_task_id uuid REFERENCES c2c.tasks(id) ON DELETE SET NULL;
CREATE INDEX tasks_follows_idx ON c2c.tasks (follows_task_id) WHERE follows_task_id IS NOT NULL;

CREATE FUNCTION c2c.tasks_check_follow_up() RETURNS trigger
LANGUAGE plpgsql SET search_path = c2c, pg_temp
AS $f$
BEGIN
  IF NEW.follows_task_id IS NULL THEN
    RETURN NEW;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM c2c.tasks t
                 WHERE t.id = NEW.follows_task_id AND t.org_id = NEW.org_id
                   AND t.created_by = NEW.created_by AND t.status = 'completed') THEN
    RAISE EXCEPTION 'follow_up_not_allowed' USING ERRCODE = '42501';
  END IF;
  RETURN NEW;
END $f$;

CREATE TRIGGER tasks_check_follow_up BEFORE INSERT ON c2c.tasks
  FOR EACH ROW EXECUTE FUNCTION c2c.tasks_check_follow_up();
"""

DOWNGRADE_SQL = r"""
DROP TRIGGER IF EXISTS tasks_check_follow_up ON c2c.tasks;
DROP FUNCTION IF EXISTS c2c.tasks_check_follow_up();
DROP INDEX IF EXISTS c2c.tasks_follows_idx;
ALTER TABLE c2c.tasks DROP COLUMN IF EXISTS follows_task_id;
"""


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(UPGRADE_SQL)


def downgrade() -> None:
    _exec(DOWNGRADE_SQL)
