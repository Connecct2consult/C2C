"""A company's own financial records: income and expenses (spec Part 9 ``finance.records.*``).

Revision ID: 0042_financial_records
Revises: 0041_task_attachments
Create Date: 2026-12-26

People with ``finance.records.write`` (owners, admins, finance managers) add the company's income
and expenses by hand. People with ``finance.records.read`` see them and their monthly totals,
and the Finance and FP&A AI can read them through the new tool ``finance.read_records``, but only
for people who hold that permission. Amounts are exact numbers (numeric), each in its own
currency; totals are never added across currencies. Both permissions already exist (migration
0001), so no roles change.

What applying it does (upgrade):

* ``CREATE TABLE c2c.financial_records``: one row per income or expense (date, income or
  expense, category, amount above zero with two decimals, three-letter currency, optional
  description, optional client and project of the same company, who added it, when).
  A client or project link must be to the same company: a composite foreign key, as in 0041.
  Deleting that client or project keeps the record and only empties the link
  (``ON DELETE SET NULL (client_id)`` / ``(project_id)``).
* Row Level Security, enabled and forced, with the permission checked once per query (as in
  0037): see with ``finance.records.read``; add, change and remove with
  ``finance.records.write``, and only in the person's current company. There is no
  support-access rule, so C2C staff never see these records, not even during time-limited
  support access.
* ``GRANT SELECT, INSERT, UPDATE, DELETE`` on the new table to ``c2c_app``.
* A new active version of Finance AI and FP&A AI (``c2c.agent_versions``), the same as before
  but with ``finance.read_records`` among their tools and one more tool call. This is an
  ``INSERT INTO c2c.agent_versions`` and an ``UPDATE c2c.agents`` of those two rows only
  (tools, tool calls, version number). Their instructions, model and answer length stay as
  they are.
* No existing table, column or rule is changed. No DROP, DELETE or TRUNCATE.

Undo (downgrade): puts Finance AI and FP&A AI back on the version that was active before the
upgrade, whose number the new version's note keeps (``UPDATE c2c.agents``, only if still on the
version this migration made; the version rows stay in the append-only history), then
``DROP TABLE c2c.financial_records``, which **deletes every financial record**.
Take a backup first.
"""

from alembic import op

revision = "0042_financial_records"
down_revision = "0041_task_attachments"
branch_labels = None
depends_on = None

NOTE = "Financial records: finance.read_records (migration 0042)"

SQL = rf"""
CREATE TABLE c2c.financial_records (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id       uuid NOT NULL REFERENCES c2c.organizations (id),
  entry_date   date NOT NULL CHECK (entry_date >= DATE '2000-01-01'),
  kind         text NOT NULL CHECK (kind IN ('income', 'expense')),
  category     text NOT NULL CHECK (char_length(category) BETWEEN 1 AND 80),
  amount       numeric(14, 2) NOT NULL CHECK (amount > 0 AND amount <> 'NaN'),
  currency     text NOT NULL CHECK (currency ~ '^[A-Z]{{3}}$'),
  description  text CHECK (char_length(description) <= 1000),
  client_id    uuid,
  project_id   uuid,
  created_by   uuid NOT NULL REFERENCES c2c.users (id),
  created_at   timestamptz NOT NULL DEFAULT now(),
  updated_at   timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (org_id, client_id) REFERENCES c2c.clients (org_id, id) ON DELETE SET NULL (client_id),
  FOREIGN KEY (org_id, project_id) REFERENCES c2c.projects (org_id, id) ON DELETE SET NULL (project_id)
);
CREATE INDEX financial_records_org_date_idx ON c2c.financial_records (org_id, entry_date DESC, created_at DESC, id);
CREATE INDEX financial_records_client_idx ON c2c.financial_records (client_id) WHERE client_id IS NOT NULL;
CREATE INDEX financial_records_project_idx ON c2c.financial_records (project_id) WHERE project_id IS NOT NULL;
CREATE TRIGGER trg_financial_records_touch BEFORE UPDATE ON c2c.financial_records
  FOR EACH ROW EXECUTE FUNCTION c2c.touch_updated_at();

ALTER TABLE c2c.financial_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE c2c.financial_records FORCE ROW LEVEL SECURITY;
REVOKE ALL ON c2c.financial_records FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE, DELETE ON c2c.financial_records TO c2c_app;

CREATE POLICY financial_records_select ON c2c.financial_records FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id()
         AND (SELECT c2c.has_org_permission(c2c.current_org_id(), 'finance.records.read')));
CREATE POLICY financial_records_insert ON c2c.financial_records FOR INSERT TO c2c_app
  WITH CHECK (org_id = c2c.current_org_id() AND created_by = c2c.current_user_id()
              AND (SELECT c2c.has_org_permission(c2c.current_org_id(), 'finance.records.write')));
CREATE POLICY financial_records_update ON c2c.financial_records FOR UPDATE TO c2c_app
  USING (org_id = c2c.current_org_id()
         AND (SELECT c2c.has_org_permission(c2c.current_org_id(), 'finance.records.write')))
  WITH CHECK (org_id = c2c.current_org_id());
CREATE POLICY financial_records_delete ON c2c.financial_records FOR DELETE TO c2c_app
  USING (org_id = c2c.current_org_id()
         AND (SELECT c2c.has_org_permission(c2c.current_org_id(), 'finance.records.write')));

INSERT INTO c2c.agent_versions (agent_key, version, system_prompt, model_tier, allowed_tools, max_tool_calls,
                                max_output_tokens, note)
SELECT a.key,
       greatest(a.prompt_version, (SELECT max(v.version) FROM c2c.agent_versions v WHERE v.agent_key = a.key)) + 1,
       a.system_prompt, a.model_tier,
       ARRAY(SELECT DISTINCT t FROM unnest(a.allowed_tools || ARRAY['finance.read_records']) AS t ORDER BY t),
       least(a.max_tool_calls + 1, 10), a.max_output_tokens, '{NOTE} from version ' || a.prompt_version
FROM c2c.agents a WHERE a.key IN ('finance', 'fpa');

UPDATE c2c.agents a
   SET allowed_tools = v.allowed_tools, max_tool_calls = v.max_tool_calls, prompt_version = v.version,
       updated_at = now()
  FROM c2c.agent_versions v
 WHERE v.agent_key = a.key AND v.note LIKE '{NOTE} from version %'
   AND v.version = (SELECT max(x.version) FROM c2c.agent_versions x WHERE x.agent_key = a.key);
"""

# The agents go back to the version that was active before the upgrade (its number is in the new
# version's note; the new rows stay, because the history is append-only), then the table goes, with
# every record in it.
DOWN = rf"""
UPDATE c2c.agents a
   SET system_prompt = p.system_prompt, model_tier = p.model_tier, allowed_tools = p.allowed_tools,
       max_tool_calls = p.max_tool_calls, max_output_tokens = p.max_output_tokens,
       prompt_version = p.version, updated_at = now()
  FROM c2c.agent_versions n
  JOIN c2c.agent_versions p ON p.agent_key = n.agent_key
   AND p.version = substring(n.note FROM ' from version ([0-9]+)$')::int
 WHERE n.agent_key = a.key AND n.note LIKE '{NOTE} from version %' AND a.prompt_version = n.version;

DROP TABLE c2c.financial_records;
"""


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(SQL)


def downgrade() -> None:
    _exec(DOWN)
