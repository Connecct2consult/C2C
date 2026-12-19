"""Notifications about approvals (backlog E6-5, approval notifications).

Adds two kinds to ``c2c.notification_kind`` (migration 0010):

* ``approval.requested`` - an AI employee asked for an action that waits for approval; sent to
  the company's members with ``approvals.decide`` (never to the person who asked).
* ``approval.decided`` - the action from your request was approved and carried out, not carried
  out, rejected or sent back for changes; sent only to the person who asked.

Recipients, preferences and privacy stay as in 0010 (``c2c.notify_org``). Purely additive.
"""

from alembic import op

revision = "0023_approval_notifications"
down_revision = "0022_approvals"
branch_labels = None
depends_on = None

KINDS_0010 = (
    "'request.created', 'request.status', 'deliverable.delivered', 'member.role', 'support.granted',"
    " 'support.ended', 'support.viewed', 'staff.enquiry', 'staff.lead_assigned'"
)


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(
        "ALTER DOMAIN c2c.notification_kind DROP CONSTRAINT notification_kind_check;"
        " ALTER DOMAIN c2c.notification_kind ADD CONSTRAINT notification_kind_check CHECK (VALUE IN ("
        f"{KINDS_0010}, 'approval.requested', 'approval.decided'));"
    )


def downgrade() -> None:
    # Removes the approval notifications and preferences first (they would no longer be valid).
    _exec(
        "DELETE FROM c2c.notifications WHERE kind IN ('approval.requested', 'approval.decided');"
        " DELETE FROM c2c.notification_preferences WHERE kind IN ('approval.requested', 'approval.decided');"
        " ALTER DOMAIN c2c.notification_kind DROP CONSTRAINT notification_kind_check;"
        f" ALTER DOMAIN c2c.notification_kind ADD CONSTRAINT notification_kind_check CHECK (VALUE IN ({KINDS_0010}));"
    )
