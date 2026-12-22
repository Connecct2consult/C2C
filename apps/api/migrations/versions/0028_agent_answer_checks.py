"""Answer checks for Finance AI, FP&A AI and Marketing AI (backlog E5-1, E5-3, E5-4).

The AI employee tests (tests/evals) found answers that broke the rules below; each new instruction
fixes one of them. Adds a new version of each of the three AI employees (``agent_versions``, E4-4)
that keeps everything the same except one added paragraph, and makes it active:

* Finance AI: a bank reconciliation adjusts the bank side for outstanding cheques and deposits in
  transit, not the books (case fin-reconcile); every total is checked against its parts.
* FP&A AI: a growth forecast applies the growth once for each forecast month (fpa-leak), and every
  total is checked against its parts and repeated the same in the summary (fpa-budget).
* Marketing AI: a plan over several weeks is grouped by week (mkt-calendar); a request for
  information it cannot get (such as what other companies posted online) is answered by saying so
  first and giving a method or template, not by asking for more details (mkt-browse).

Staff can go back to the earlier version at any time (POST .../versions/{n}/activate). Additive.
"""

from alembic import op

revision = "0028_agent_answer_checks"
down_revision = "0027_session_check"
branch_labels = None
depends_on = None

NOTE = "Answer checks: reconciliation, totals, growth months, weekly plans, cannot look up (migration 0028)"

CALC = "Use the calc.evaluate tool for every calculation with more than one step."
PLACEHOLDER = "where a figure would help, write a placeholder such as [add your figure]."

ADDED = {
    "finance": (
        CALC,
        " In a bank reconciliation, adjust the bank statement balance for outstanding cheques and deposits"
        " in transit; adjust the book balance only for items the bank has recorded and the books have not"
        " (such as bank charges or interest). The unexplained difference is the adjusted bank balance"
        " compared with the adjusted book balance. Before answering, check that every total equals the"
        " sum of its parts.",
    ),
    "fpa": (
        CALC,
        " A forecast that grows by a rate for a number of months starts from the figure given and applies"
        " the growth once for each forecast month, so the first forecast month already includes one"
        " month of growth. Before answering, check that every total equals the sum of its parts and that"
        " the summary gives the same totals as the table.",
    ),
    "marketing": (
        PLACEHOLDER,
        " Group a calendar or plan that covers several weeks by week, with the headings Week 1, Week 2 and"
        " so on. If a request needs information you cannot get, such as what other companies posted"
        " online, say so in the first sentence, then give a method or template the person can fill in"
        " themselves; do not ask them for more details instead.",
    ),
}


def _q(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _sql() -> str:
    rows = ",\n         ".join(f"({_q(key)}, {_q(anchor)}, {_q(extra)})" for key, (anchor, extra) in ADDED.items())
    return rf"""
DO $$
BEGIN
  IF (SELECT count(*) FROM c2c.agents a
       WHERE (a.key = 'marketing' AND position({_q(PLACEHOLDER)} IN a.system_prompt) > 0)
          OR (a.key IN ('finance', 'fpa') AND position({_q(CALC)} IN a.system_prompt) > 0)) <> 3 THEN
    RAISE EXCEPTION 'migration 0028: an AI employee instruction is not the expected text';
  END IF;
END $$;

WITH added(agent_key, anchor, extra) AS (
  VALUES {rows}
)
INSERT INTO c2c.agent_versions (agent_key, version, system_prompt, model_tier, allowed_tools, max_tool_calls,
                                max_output_tokens, note)
SELECT a.key,
       greatest(a.prompt_version, (SELECT max(v.version) FROM c2c.agent_versions v WHERE v.agent_key = a.key)) + 1,
       replace(a.system_prompt, d.anchor, d.anchor || d.extra), a.model_tier, a.allowed_tools,
       a.max_tool_calls, a.max_output_tokens, '{NOTE}'
FROM c2c.agents a JOIN added d ON d.agent_key = a.key;

UPDATE c2c.agents a
   SET system_prompt = v.system_prompt, prompt_version = v.version, updated_at = now()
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
    _exec(_sql())


def downgrade() -> None:
    # Goes back to the previous versions; the new rows stay in the history (it is append-only).
    _exec(DOWN)
