"""Tool library v1 for the AI employees (backlog E5-6).

Adds a new version of Finance AI, FP&A AI and Business Analyst AI (``agent_versions``, E4-4) that
keeps everything the same except the allowed tools, and makes it active:

* ``business.records`` - names or titles, statuses and due dates of the company's records;
* ``reports.latest`` - the numbers in the newest saved business report;
* FP&A AI also gets ``business.summary``, which the other two already have.

All are read-only and limited by the requester's own permissions and RLS (see ``ai/tools.py``).
Staff can go back to the earlier version at any time (POST .../versions/{n}/activate). Additive.
"""

from alembic import op

revision = "0021_tool_library_v1"
down_revision = "0020_agent_notes"
branch_labels = None
depends_on = None

NOTE = "Tool library v1: business.records and reports.latest (migration 0021)"

SQL = rf"""
WITH grants(agent_key, extra) AS (
  VALUES ('finance', ARRAY['business.records', 'reports.latest']),
         ('fpa', ARRAY['business.summary', 'business.records', 'reports.latest']),
         ('business_analyst', ARRAY['business.records', 'reports.latest'])
)
INSERT INTO c2c.agent_versions (agent_key, version, system_prompt, model_tier, allowed_tools, max_tool_calls,
                                max_output_tokens, note)
SELECT a.key,
       greatest(a.prompt_version, (SELECT max(v.version) FROM c2c.agent_versions v WHERE v.agent_key = a.key)) + 1,
       a.system_prompt, a.model_tier,
       ARRAY(SELECT DISTINCT t FROM unnest(a.allowed_tools || g.extra) AS t ORDER BY t),
       a.max_tool_calls, a.max_output_tokens, '{NOTE}'
FROM c2c.agents a JOIN grants g ON g.agent_key = a.key;

UPDATE c2c.agents a
   SET allowed_tools = v.allowed_tools, prompt_version = v.version, updated_at = now()
  FROM c2c.agent_versions v
 WHERE v.agent_key = a.key AND v.note = '{NOTE}'
   AND v.version = (SELECT max(x.version) FROM c2c.agent_versions x WHERE x.agent_key = a.key);
"""

DOWN = rf"""
UPDATE c2c.agents a
   SET system_prompt = p.system_prompt, model_tier = p.model_tier, allowed_tools = p.allowed_tools,
       max_tool_calls = p.max_tool_calls, max_output_tokens = p.max_output_tokens,
       prompt_version = p.version, updated_at = now()
  FROM c2c.agent_versions n
  JOIN c2c.agent_versions p ON p.agent_key = n.agent_key AND p.version = (
    SELECT max(x.version) FROM c2c.agent_versions x WHERE x.agent_key = n.agent_key AND x.version < n.version)
 WHERE n.agent_key = a.key AND n.note = '{NOTE}' AND a.prompt_version = n.version;
"""


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(SQL)


def downgrade() -> None:
    # Goes back to the previous versions; the v1 rows stay in the history (it is append-only).
    _exec(DOWN)
