"""When work was finished, so reports can say whether it was on time (backlog E9-6).

Adds ``completed_at`` to projects, service requests and deliverables. A trigger sets it when the
status becomes a finished one (projects: completed; requests: completed or closed; deliverables:
delivered or accepted), keeps it while the record stays finished, and clears it when the work is
reopened. Nobody can set it by hand: the trigger decides on every insert and update. Records that
were already finished before this migration keep it empty (the day is not known), and reports
count them as "finished, day not known" rather than guessing. Additive.
"""

from alembic import op

revision = "0036_finished_dates"
down_revision = "0035_agents_read_files"
branch_labels = None
depends_on = None

FINISHED = {
    "projects": "('completed')",
    "service_requests": "('completed', 'closed')",
    "deliverables": "('delivered', 'accepted')",
}


def _sql() -> str:
    parts = []
    for table, statuses in FINISHED.items():
        parts.append(
            f"""
ALTER TABLE c2c.{table} ADD COLUMN completed_at timestamptz;

CREATE FUNCTION c2c.{table}_completed_at() RETURNS trigger
LANGUAGE plpgsql SET search_path = c2c, pg_temp
AS $f$
BEGIN
  IF NEW.status NOT IN {statuses} THEN
    NEW.completed_at := NULL;
  ELSIF TG_OP = 'UPDATE' AND OLD.status IN {statuses} THEN
    NEW.completed_at := OLD.completed_at;  -- still finished: the day it was finished stays
  ELSE
    NEW.completed_at := now();
  END IF;
  RETURN NEW;
END $f$;

CREATE TRIGGER trg_{table}_completed_at BEFORE INSERT OR UPDATE ON c2c.{table}
  FOR EACH ROW EXECUTE FUNCTION c2c.{table}_completed_at();
"""
        )
    return "\n".join(parts)


def _down() -> str:
    return "\n".join(
        f"DROP TRIGGER trg_{t}_completed_at ON c2c.{t};\nDROP FUNCTION c2c.{t}_completed_at();\n"
        f"ALTER TABLE c2c.{t} DROP COLUMN completed_at;"
        for t in FINISHED
    )


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(_sql())


def downgrade() -> None:
    _exec(_down())
