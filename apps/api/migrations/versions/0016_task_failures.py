"""Failure states for AI requests (backlog E4-3).

``tasks.failure_kind`` says why a failed request stopped, so the app can tell whether trying again
can help:

* ``provider``: the AI service did not answer properly (try again).
* ``allowance``: today's free AI allowance is used up (try again after 00:00 UTC).
* ``limit``: the request reached its time or AI-call limit (try again).
* ``credit_cap``: the request reached its credit limit (trying again cannot help).
* ``setup``: the AI team is not set up (trying again cannot help; contact C2C).
* ``step``: a step could not be completed, for example a specialist did not finish (try again).
* ``interrupted``: the server stopped while the request was running, more than once (try again).
* ``internal``: an unexpected error (try again).

Empty for requests that did not fail. Purely additive.
"""

from alembic import op

revision = "0016_task_failures"
down_revision = "0015_usage_records"
branch_labels = None
depends_on = None

SQL = """
ALTER TABLE c2c.tasks ADD COLUMN failure_kind text
  CHECK (failure_kind IN ('provider', 'allowance', 'limit', 'credit_cap', 'setup', 'step', 'interrupted', 'internal'));
GRANT UPDATE (failure_kind) ON c2c.tasks TO c2c_app;
"""


def upgrade() -> None:
    # asyncpg runs one statement at a time.
    for statement in SQL.split(";"):
        if statement.strip():
            op.execute(statement)


def downgrade() -> None:
    op.execute("ALTER TABLE c2c.tasks DROP COLUMN failure_kind")
