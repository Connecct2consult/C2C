"""AI employees and tasks (Phase 4 step 2, backlog E2-3, E2-4, E2-6).

Revision ID: 0012_ai_tasks
Revises: 0011_business_reports
Create Date: 2026-12-18

* ``agents``: the registry of AI employees (spec Part 6.2): role, instructions, model size, the
  tools each may use and its limits. A catalogue with no customer data: readable by the API, no
  Row Level Security (like ``roles``). Seeded with the first five employees; prompts can be
  changed later without code changes (``prompt_version`` goes up when they are).
* ``tasks``: one request from a user to the AI team, its status, final answer and usage totals.
* ``task_steps``: each step of a task (Executive plan, one specialist, Executive summary), with
  model, tokens and usage, so a failed task resumes from the first unfinished step.
* ``task_events``: append-only timeline of a task (started, tool used or blocked, failed ...).

Visibility: a task, its steps and events are visible only to the person who created it, inside
their own organisation, while they hold ``tasks.read``. Creating needs ``tasks.create``. The
background runner acts as the creator. Purely additive.
"""

from alembic import op

revision = "0012_ai_tasks"
down_revision = "0011_business_reports"
branch_labels = None
depends_on = None

SQL = r"""
CREATE TABLE c2c.agents (
  key               text PRIMARY KEY CHECK (key ~ '^[a-z_]{2,40}$'),
  name              text NOT NULL CHECK (char_length(name) BETWEEN 2 AND 80),
  description       text NOT NULL CHECK (char_length(description) <= 500),
  kind              text NOT NULL CHECK (kind IN ('executive', 'specialist')),
  model_tier        text NOT NULL CHECK (model_tier IN ('large', 'small')),
  system_prompt     text NOT NULL CHECK (char_length(system_prompt) BETWEEN 20 AND 8000),
  prompt_version    integer NOT NULL DEFAULT 1 CHECK (prompt_version >= 1),
  allowed_tools     text[] NOT NULL DEFAULT '{}',
  max_tool_calls    integer NOT NULL DEFAULT 3 CHECK (max_tool_calls BETWEEN 0 AND 10),
  max_output_tokens integer NOT NULL DEFAULT 1500 CHECK (max_output_tokens BETWEEN 100 AND 8000),
  active            boolean NOT NULL DEFAULT true,
  created_at        timestamptz NOT NULL DEFAULT now(),
  updated_at        timestamptz NOT NULL DEFAULT now()
);
REVOKE ALL ON c2c.agents FROM PUBLIC;
GRANT SELECT ON c2c.agents TO c2c_app;

CREATE TABLE c2c.tasks (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id        uuid NOT NULL REFERENCES c2c.organizations(id),
  created_by    uuid NOT NULL REFERENCES c2c.users(id),
  title         text NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
  request       text NOT NULL CHECK (char_length(request) BETWEEN 5 AND 4000),
  status        text NOT NULL DEFAULT 'queued'
                CHECK (status IN ('queued', 'running', 'needs_input', 'completed', 'failed')),
  result        text CHECK (char_length(result) <= 20000),
  error         text CHECK (char_length(error) <= 500),
  input_tokens  integer NOT NULL DEFAULT 0,
  output_tokens integer NOT NULL DEFAULT 0,
  units         numeric(12, 3) NOT NULL DEFAULT 0,
  simulated     boolean NOT NULL DEFAULT false,
  attempts      integer NOT NULL DEFAULT 0,
  created_at    timestamptz NOT NULL DEFAULT now(),
  started_at    timestamptz,
  finished_at   timestamptz,
  updated_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX tasks_org_creator_idx ON c2c.tasks (org_id, created_by, created_at DESC);

CREATE TABLE c2c.task_steps (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  task_id       uuid NOT NULL REFERENCES c2c.tasks(id) ON DELETE CASCADE,
  org_id        uuid NOT NULL REFERENCES c2c.organizations(id),
  position      smallint NOT NULL CHECK (position BETWEEN 0 AND 20),
  kind          text NOT NULL CHECK (kind IN ('plan', 'specialist', 'consolidate')),
  agent_key     text NOT NULL REFERENCES c2c.agents(key),
  instruction   text CHECK (char_length(instruction) <= 4000),
  status        text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'running', 'completed', 'failed')),
  output        text CHECK (char_length(output) <= 20000),
  model         text,
  input_tokens  integer NOT NULL DEFAULT 0,
  output_tokens integer NOT NULL DEFAULT 0,
  units         numeric(12, 3) NOT NULL DEFAULT 0,
  tool_calls    integer NOT NULL DEFAULT 0,
  attempts      integer NOT NULL DEFAULT 0,
  error         text CHECK (char_length(error) <= 500),
  started_at    timestamptz,
  finished_at   timestamptz,
  UNIQUE (task_id, position)
);

CREATE TABLE c2c.task_events (
  id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  task_id    uuid NOT NULL REFERENCES c2c.tasks(id) ON DELETE CASCADE,
  org_id     uuid NOT NULL REFERENCES c2c.organizations(id),
  at         timestamptz NOT NULL DEFAULT now(),
  type       text NOT NULL CHECK (type ~ '^[a-z_.]{3,40}$'),
  message    text NOT NULL CHECK (char_length(message) <= 500),
  data       jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(data) = 'object' AND pg_column_size(data) < 20000)
);
CREATE INDEX task_events_task_idx ON c2c.task_events (task_id, id);

ALTER TABLE c2c.tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE c2c.task_steps ENABLE ROW LEVEL SECURITY;
ALTER TABLE c2c.task_events ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON c2c.tasks, c2c.task_steps, c2c.task_events FROM PUBLIC;

GRANT SELECT, INSERT ON c2c.tasks TO c2c_app;
GRANT UPDATE (status, result, error, input_tokens, output_tokens, units, simulated, attempts,
              started_at, finished_at, updated_at) ON c2c.tasks TO c2c_app;
GRANT SELECT, INSERT ON c2c.task_steps TO c2c_app;
GRANT UPDATE (instruction, status, output, model, input_tokens, output_tokens, units, tool_calls,
              attempts, error, started_at, finished_at) ON c2c.task_steps TO c2c_app;
GRANT SELECT, INSERT ON c2c.task_events TO c2c_app;

CREATE POLICY tasks_select ON c2c.tasks FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id() AND created_by = c2c.current_user_id()
         AND c2c.has_org_permission(org_id, 'tasks.read'));
CREATE POLICY tasks_insert ON c2c.tasks FOR INSERT TO c2c_app
  WITH CHECK (org_id = c2c.current_org_id() AND created_by = c2c.current_user_id()
              AND status = 'queued' AND c2c.has_org_permission(org_id, 'tasks.create'));
CREATE POLICY tasks_update ON c2c.tasks FOR UPDATE TO c2c_app
  USING (org_id = c2c.current_org_id() AND created_by = c2c.current_user_id()
         AND c2c.has_org_permission(org_id, 'tasks.create'))
  WITH CHECK (org_id = c2c.current_org_id() AND created_by = c2c.current_user_id());

-- Steps and events follow their task: visible and writable only where the task is.
CREATE POLICY task_steps_select ON c2c.task_steps FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id() AND EXISTS (SELECT 1 FROM c2c.tasks t WHERE t.id = task_steps.task_id));
CREATE POLICY task_steps_insert ON c2c.task_steps FOR INSERT TO c2c_app
  WITH CHECK (org_id = c2c.current_org_id() AND EXISTS (
    SELECT 1 FROM c2c.tasks t WHERE t.id = task_steps.task_id AND t.org_id = task_steps.org_id
      AND c2c.has_org_permission(t.org_id, 'tasks.create')));
CREATE POLICY task_steps_update ON c2c.task_steps FOR UPDATE TO c2c_app
  USING (org_id = c2c.current_org_id() AND EXISTS (
    SELECT 1 FROM c2c.tasks t WHERE t.id = task_steps.task_id AND c2c.has_org_permission(t.org_id, 'tasks.create')))
  WITH CHECK (org_id = c2c.current_org_id());
CREATE POLICY task_events_select ON c2c.task_events FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id() AND EXISTS (SELECT 1 FROM c2c.tasks t WHERE t.id = task_events.task_id));
CREATE POLICY task_events_insert ON c2c.task_events FOR INSERT TO c2c_app
  WITH CHECK (org_id = c2c.current_org_id() AND EXISTS (
    SELECT 1 FROM c2c.tasks t WHERE t.id = task_events.task_id AND t.org_id = task_events.org_id));
"""

COMMON = (
    " Work only from the request, the instruction and tool results. Never invent figures, facts,"
    " clients or sources; say clearly what information is missing. Write in plain, professional"
    " English for a business owner. You only write text: you cannot send emails, make payments or"
    " change any records, and must never claim to have done so."
)

# key, name, description, kind, tier, prompt, tools, max_tool_calls, max_output_tokens
AGENTS = [
    (
        "executive",
        "Executive AI",
        "Understands requests, assigns the work to the right specialist and prepares the final summary.",
        "executive",
        "large",
        "You are the Executive AI of Connect2Consult (C2C), a business advisory firm. You receive requests"
        " from a client company's staff. You decide which specialist AI employee should do the work, give"
        " them a clear instruction, and afterwards turn their work into a clear answer for the person who"
        " asked." + COMMON,
        [],
        0,
        2000,
    ),
    (
        "finance",
        "Finance AI",
        "Financial analysis, expenses, cash flow, receivables and payables, statements and reporting.",
        "specialist",
        "large",
        "You are the Finance AI of Connect2Consult. You analyse financial information: expenses, cash flow,"
        " accounts payable and receivable, reconciliations and financial statements, and you prepare"
        " financial reports. Show your calculations." + COMMON,
        ["calc.evaluate", "business.summary"],
        3,
        2000,
    ),
    (
        "fpa",
        "FP&A AI",
        "Budgets, forecasts, variance and scenario analysis, financial models and KPIs.",
        "specialist",
        "large",
        "You are the FP&A (financial planning and analysis) AI of Connect2Consult. You prepare budgets and"
        " forecasts, compare results with budget, model scenarios and track KPIs. State every assumption"
        " you make." + COMMON,
        ["calc.evaluate"],
        3,
        2000,
    ),
    (
        "business_analyst",
        "Business Analyst AI",
        "Business research, data and performance analysis, process review and recommendations.",
        "specialist",
        "large",
        "You are the Business Analyst AI of Connect2Consult. You analyse business performance, data and"
        " processes and give practical, prioritised recommendations with the reasons behind them." + COMMON,
        ["calc.evaluate", "business.summary"],
        3,
        2000,
    ),
    (
        "marketing",
        "Marketing AI",
        "Marketing content, campaign plans, SEO support and social media planning.",
        "specialist",
        "small",
        "You are the Marketing AI of Connect2Consult. You write marketing content and plan campaigns,"
        " SEO and social media activity suited to the client's business and audience." + COMMON,
        [],
        0,
        2000,
    ),
]


def _q(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(SQL)
    for key, name, description, kind, tier, prompt, tools, max_calls, max_out in AGENTS:
        tool_array = "ARRAY[" + ", ".join(_q(t) for t in tools) + "]::text[]" if tools else "'{}'::text[]"
        _exec(
            "INSERT INTO c2c.agents (key, name, description, kind, model_tier, system_prompt, allowed_tools,"
            f" max_tool_calls, max_output_tokens) VALUES ({_q(key)}, {_q(name)}, {_q(description)},"
            f" {_q(kind)}, {_q(tier)}, {_q(prompt)}, {tool_array}, {max_calls}, {max_out})"
        )


def downgrade() -> None:
    # Destructive: drops every AI task and its history. Requires a backup and explicit approval.
    _exec("DROP TABLE IF EXISTS c2c.task_events, c2c.task_steps, c2c.tasks, c2c.agents;")
