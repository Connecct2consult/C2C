"""A company's own names and faces for its AI employees.

Revision ID: 0043_agent_profiles
Revises: 0042_financial_records
Create Date: 2026-12-28

``c2c.agents`` is one list shared by every company, so a company's own choices need their own
table. The default names (Adam, Maya, Sarah, David, Omar, Emma) are in the app's code
(``modules/team/names.py``): a company without a row here simply sees those. The AI is never given
these names; they are put in when an answer is shown.

What applying it does (upgrade):

* ``CREATE TABLE c2c.agent_profiles``: at most one row per company and AI employee, with the name
  (2 to 30 characters, no line breaks or < >) and the face it chose. Empty = the default.
* Row Level Security, enabled and forced, with the permission checked once per query (as in 0037):
  members with ``tasks.read`` see their own company's rows; people with ``settings.manage`` (owners
  and admins) add and change them. No DELETE: going back to the default empties the field.
* ``GRANT SELECT, INSERT, UPDATE`` on the new table to ``c2c_app``.
* ``CREATE FUNCTION c2c.team_activity()``: for the My team page. Requests are private to the person
  who made them (``tasks_select``), so this function gives other members of the same company only,
  per AI employee: whether it is working on, about to work on or has finished a colleague's newest
  request, and when that request was made; and how many requests it finished in the last 7 days.
  Never a title, a text, an id or a person. It answers only a member with ``tasks.read``, for the
  company they are in.
* ``CREATE FUNCTION c2c.notification_agents(uuid[])``: which AI employee an approval notification is
  about, with the name and face that company gave it. Only for the signed-in person's own notifications, in
  companies they are still a member of.
* Two indexes on ``c2c.tasks`` so that function stays quick. Building them blocks new requests for
  a moment (the table is small).
* No existing column, rule or row is changed. No DROP, DELETE, UPDATE or TRUNCATE.

Undo (downgrade): drops the two functions, the two indexes and the table, which removes the names and faces companies
chose. Everyone then sees the default names again.
"""

from alembic import op

revision = "0043_agent_profiles"
down_revision = "0042_financial_records"
branch_labels = None
depends_on = None

SQL = r"""
CREATE TABLE c2c.agent_profiles (
  org_id      uuid NOT NULL REFERENCES c2c.organizations (id),
  agent_key   text NOT NULL REFERENCES c2c.agents (key),
  name        text CHECK (char_length(name) BETWEEN 2 AND 30 AND name = btrim(name) AND name !~ '[[:cntrl:]<>]'),
  face        text CHECK (face ~ '^[a-z0-9-]{1,30}$'),
  updated_by  uuid NOT NULL REFERENCES c2c.users (id),
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (org_id, agent_key)
);
CREATE TRIGGER trg_agent_profiles_touch BEFORE UPDATE ON c2c.agent_profiles
  FOR EACH ROW EXECUTE FUNCTION c2c.touch_updated_at();

ALTER TABLE c2c.agent_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE c2c.agent_profiles FORCE ROW LEVEL SECURITY;
REVOKE ALL ON c2c.agent_profiles FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE ON c2c.agent_profiles TO c2c_app;

CREATE POLICY agent_profiles_select ON c2c.agent_profiles FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id()
         AND (SELECT c2c.has_org_permission(c2c.current_org_id(), 'tasks.read')));
CREATE POLICY agent_profiles_insert ON c2c.agent_profiles FOR INSERT TO c2c_app
  WITH CHECK (org_id = c2c.current_org_id() AND updated_by = c2c.current_user_id()
              AND (SELECT c2c.has_org_permission(c2c.current_org_id(), 'settings.manage')));
CREATE POLICY agent_profiles_update ON c2c.agent_profiles FOR UPDATE TO c2c_app
  USING (org_id = c2c.current_org_id()
         AND (SELECT c2c.has_org_permission(c2c.current_org_id(), 'settings.manage')))
  WITH CHECK (org_id = c2c.current_org_id() AND updated_by = c2c.current_user_id());

-- So the function below reads recent and open requests only, not every request ever made.
CREATE INDEX tasks_org_finished_idx ON c2c.tasks (org_id, finished_at);
CREATE INDEX tasks_org_open_idx ON c2c.tasks (org_id) WHERE status IN ('queued', 'running');

CREATE FUNCTION c2c.team_activity()
RETURNS TABLE (agent_key text, finished_this_week bigint, colleague_state text, colleague_asked_at timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
  WITH allowed AS (
    SELECT c2c.current_org_id() AS org_id, c2c.current_user_id() AS user_id
     WHERE c2c.has_org_permission(c2c.current_org_id(), 'tasks.read')
  ),
  work AS (  -- one row per request and AI employee that has a part in it
    SELECT s.agent_key, t.id, t.status, t.created_by, t.created_at, t.finished_at, t.updated_at,
           bool_or(s.status = 'running') AS running,
           bool_or(s.status = 'pending') AS pending,
           bool_or(s.status = 'completed') AS completed
      FROM allowed a
      JOIN c2c.tasks t ON t.org_id = a.org_id
      JOIN c2c.task_steps s ON s.task_id = t.id
     WHERE t.finished_at >= now() - interval '30 days' OR t.status IN ('queued', 'running')
     GROUP BY s.agent_key, t.id
  ),
  colleague AS (
    SELECT DISTINCT ON (x.agent_key) x.agent_key, x.state, x.created_at
      FROM (SELECT w.agent_key, w.created_at,
                   CASE WHEN w.status IN ('queued', 'running') THEN
                          -- A run that stopped (10 minutes without a sign of life) is nobody's work.
                          CASE WHEN w.updated_at <= now() - interval '10 minutes' THEN NULL
                               WHEN w.running THEN 'working'
                               WHEN w.pending THEN 'next'
                               WHEN w.completed THEN 'done' END
                        WHEN w.status = 'completed' AND w.completed THEN 'done' END AS state
              FROM work w, allowed a WHERE w.created_by <> a.user_id) x
     WHERE x.state IS NOT NULL
     ORDER BY x.agent_key, array_position(ARRAY['working', 'next', 'done'], x.state), x.created_at DESC
  )
  SELECT w.agent_key,
         count(*) FILTER (WHERE w.status = 'completed' AND w.completed AND w.finished_at >= now() - interval '7 days'),
         max(c.state), max(c.created_at)
    FROM work w LEFT JOIN colleague c ON c.agent_key = w.agent_key
   GROUP BY w.agent_key
$f$;
REVOKE ALL ON FUNCTION c2c.team_activity() FROM PUBLIC;

CREATE FUNCTION c2c.notification_agents(p_ids uuid[])
RETURNS TABLE (notification_id uuid, agent_key text, agent_title text, agent_name text, agent_face text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
  SELECT n.id, a.key, a.name, p.name, p.face
    FROM c2c.notifications n
    JOIN c2c.approval_requests r ON r.id = n.entity_id AND r.org_id = n.org_id
    JOIN c2c.agents a ON a.key = r.agent_key
    LEFT JOIN c2c.agent_profiles p ON p.org_id = n.org_id AND p.agent_key = a.key
   WHERE n.id = ANY (p_ids) AND n.user_id = c2c.current_user_id() AND n.kind IN ('approval.requested', 'approval.decided')
     AND c2c.is_active_member(n.org_id)
$f$;
REVOKE ALL ON FUNCTION c2c.notification_agents(uuid[]) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION c2c.notification_agents(uuid[]) TO c2c_app;
GRANT EXECUTE ON FUNCTION c2c.team_activity() TO c2c_app;
"""

DOWN = """
DROP INDEX c2c.tasks_org_open_idx;
DROP INDEX c2c.tasks_org_finished_idx;
DROP FUNCTION c2c.notification_agents(uuid[]);
DROP FUNCTION c2c.team_activity();
DROP TABLE c2c.agent_profiles;
"""


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(SQL)


def downgrade() -> None:
    _exec(DOWN)
