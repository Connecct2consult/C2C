"""Notes the AI team keeps in mind: agent memory (backlog E4-5, spec "Agent memory and task context",
table ``agent_memories``; called notes in the app).

A note is a short piece of context a person asked the AI team to remember, for example "Our
financial year starts in July". Notes are only ever added on purpose, never taken from requests.

* Company notes (``user_id`` empty): added and removed by members with ``settings.manage``; used
  for everyone's requests in that organisation and visible to members who can read AI tasks.
* Personal notes (``user_id`` = the author): added by members with ``tasks.create``; used only for
  that person's own requests and visible only to them, so private requests stay private.
* ``agent_key`` empty = for every AI employee, otherwise for that one.

Memory policy (applied when a request starts, as its creator, so RLS decides what it may read):
company notes and the creator's own notes meant for the employee, newest first, at most 20 notes
and 3,000 characters; given as material to keep in mind, never as instructions. Purely additive.
"""

from alembic import op

revision = "0020_agent_notes"
down_revision = "0019_agent_versions"
branch_labels = None
depends_on = None

SQL = r"""
CREATE TABLE c2c.agent_memories (
  id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id     uuid NOT NULL REFERENCES c2c.organizations(id),
  user_id    uuid REFERENCES c2c.users(id),
  agent_key  text REFERENCES c2c.agents(key),
  content    text NOT NULL CHECK (char_length(content) BETWEEN 3 AND 500),
  created_by uuid NOT NULL REFERENCES c2c.users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK (user_id IS NULL OR user_id = created_by)
);
CREATE INDEX agent_memories_org_idx ON c2c.agent_memories (org_id, created_at DESC);

ALTER TABLE c2c.agent_memories ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON c2c.agent_memories FROM PUBLIC;
GRANT SELECT, INSERT, DELETE ON c2c.agent_memories TO c2c_app;

CREATE POLICY agent_memories_select ON c2c.agent_memories FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'tasks.read')
         AND (user_id IS NULL OR user_id = c2c.current_user_id()));
CREATE POLICY agent_memories_insert ON c2c.agent_memories FOR INSERT TO c2c_app
  WITH CHECK (org_id = c2c.current_org_id() AND created_by = c2c.current_user_id() AND (
    (user_id IS NULL AND c2c.has_org_permission(org_id, 'settings.manage'))
    OR (user_id = c2c.current_user_id() AND c2c.has_org_permission(org_id, 'tasks.create'))));
CREATE POLICY agent_memories_delete ON c2c.agent_memories FOR DELETE TO c2c_app
  USING (org_id = c2c.current_org_id() AND (
    (user_id IS NULL AND c2c.has_org_permission(org_id, 'settings.manage'))
    OR user_id = c2c.current_user_id()));
"""


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(SQL)


def downgrade() -> None:
    # Drops the saved notes. Requires a backup and explicit approval.
    _exec("DROP TABLE IF EXISTS c2c.agent_memories;")
