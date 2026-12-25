"""Marketing AI: longer plans go by month, not by week (backlog E5-5, D-09).

Asked for a 3-month campaign, it followed migration 0028 ("group a plan that covers several weeks by
week") and wrote twelve weeks (eval mkt-campaign, 2026-12-25). That is harder to use, and long answers
are the ones cut off at the length limit. Adds a new active version of the Marketing AI
(``c2c.agent_versions``) that is the same except for that sentence. Staff can go back to the earlier
version at any time. Additive.
"""

from alembic import op

revision = "0033_marketing_months"
down_revision = "0032_unusable_answers"
branch_labels = None
depends_on = None

NOTE = "Plans longer than six weeks are grouped by month (migration 0033)"
OLD = (
    "Group a calendar or plan that covers several weeks by week, with the headings Week 1, Week 2 and so on."
)  # fmt: skip
NEW = (
    "Group a calendar or plan of up to six weeks by week, with the headings Week 1, Week 2 and so on. Group a"
    " longer one by month, with the headings Month 1, Month 2 and so on and at most five points a month."
)


def _sql() -> str:
    return rf"""
DO $$
BEGIN
  IF (SELECT count(*) FROM c2c.agents a WHERE a.key = 'marketing' AND position('{OLD}' IN a.system_prompt) > 0) <> 1 THEN
    RAISE EXCEPTION 'migration 0033: the Marketing AI instruction is not the expected text';
  END IF;
END $$;

INSERT INTO c2c.agent_versions (agent_key, version, system_prompt, model_tier, allowed_tools, max_tool_calls,
                                max_output_tokens, note)
SELECT a.key,
       greatest(a.prompt_version, (SELECT max(v.version) FROM c2c.agent_versions v WHERE v.agent_key = a.key)) + 1,
       replace(a.system_prompt, '{OLD}', '{NEW}'), a.model_tier, a.allowed_tools, a.max_tool_calls,
       a.max_output_tokens, '{NOTE}'
FROM c2c.agents a WHERE a.key = 'marketing';

UPDATE c2c.agents a
   SET system_prompt = v.system_prompt, prompt_version = v.version, updated_at = now()
  FROM c2c.agent_versions v
 WHERE a.key = 'marketing' AND v.agent_key = a.key AND v.note = '{NOTE}'
   AND v.version = (SELECT max(x.version) FROM c2c.agent_versions x WHERE x.agent_key = a.key);
"""


# Goes back to the version before; the new row stays in the history (it is append-only).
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
    _exec(_sql())


def downgrade() -> None:
    _exec(DOWN)
