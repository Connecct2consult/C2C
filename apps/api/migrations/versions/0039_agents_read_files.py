"""The AI employees may search the company's own files (backlog E7-4, E7-6).

Adds a new active version of Finance AI, FP&A AI, Business Analyst AI and Marketing AI
(``c2c.agent_versions``) that is the same except that ``knowledge.search`` is among its tools.
Marketing AI had no tools, so it may now make up to two tool calls; the others get one more
call. The tool reads only files the person who asked may see (``ai/tools.py``), and its results
tell the AI to cite each passage as [file, place]. Instructions are unchanged. Staff can go back
to the earlier version at any time.

What applying it does (upgrade):

* ``INSERT INTO c2c.agent_versions``: one new version row for each of the four AI employees,
  a copy of its current settings with ``knowledge.search`` added to its tools and one more tool
  call (two for Marketing AI, which had none).
* ``UPDATE c2c.agents``: changes existing rows. For those four AI employees only, it sets the
  tools, the number of tool calls and the version number to the new version's. Their
  instructions, model and answer length stay as they are. Other AI employees are not touched.
* No DROP and no DELETE.

Undo (downgrade): ``UPDATE c2c.agents`` puts each of the four back to the version before (its
instructions, model, tools, tool calls and answer length), but only if it is still on the version
this migration made; one that staff changed since is left alone. The new version rows stay in the
history, which is never deleted from.
"""

from alembic import op

revision = "0039_agents_read_files"
down_revision = "0038_knowledge_search"
branch_labels = None
depends_on = None

NOTE = "Company files: knowledge.search (migration 0039)"

SQL = rf"""
INSERT INTO c2c.agent_versions (agent_key, version, system_prompt, model_tier, allowed_tools, max_tool_calls,
                                max_output_tokens, note)
SELECT a.key,
       greatest(a.prompt_version, (SELECT max(v.version) FROM c2c.agent_versions v WHERE v.agent_key = a.key)) + 1,
       a.system_prompt, a.model_tier,
       ARRAY(SELECT DISTINCT t FROM unnest(a.allowed_tools || ARRAY['knowledge.search']) AS t ORDER BY t),
       CASE WHEN a.max_tool_calls = 0 THEN 2 ELSE least(a.max_tool_calls + 1, 10) END, a.max_output_tokens,
       '{NOTE}'
FROM c2c.agents a WHERE a.key IN ('finance', 'fpa', 'business_analyst', 'marketing');

UPDATE c2c.agents a
   SET allowed_tools = v.allowed_tools, max_tool_calls = v.max_tool_calls, prompt_version = v.version,
       updated_at = now()
  FROM c2c.agent_versions v
 WHERE v.agent_key = a.key AND v.note = '{NOTE}'
   AND v.version = (SELECT max(x.version) FROM c2c.agent_versions x WHERE x.agent_key = a.key);
"""

# Goes back to the version before; the new rows stay in the history (it is append-only).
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
    _exec(DOWN)
