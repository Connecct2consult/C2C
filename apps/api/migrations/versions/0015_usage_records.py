"""AI usage metering: one permanent record per model call (backlog E4-6, Phase 4 "Usage is
measured").

``usage_records``: who (organisation, request, step, AI employee), what (purpose, provider, model),
how it went (``ok``, ``invalid_answer`` when the answer had the wrong form, ``provider_error``) and
what it used (input and output tokens, provider units, the credit value of those units at the
rate of the day, time taken). A record is written for every call, including failed ones and
answers that were then rejected: usage is measured as it happened. Prompt and answer text are
never stored here.

Rows can never be changed or deleted (trigger, for every database role). The AI runner writes
them as the request's creator, only for that person's own requests (RLS). Members with
``billing.read`` see their organisation's records; others see only the records of their own
requests. C2C staff with ``platform.orgs.read`` see totals per organisation through
``platform_ai_usage`` (numbers only).

Records start with this migration: earlier calls exist only as totals on each step. Purely
additive.
"""

from alembic import op

revision = "0015_usage_records"
down_revision = "0014_agent_prompts_v2"
branch_labels = None
depends_on = None

SQL = r"""
CREATE TABLE c2c.usage_records (
  id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  org_id        uuid NOT NULL REFERENCES c2c.organizations(id),
  task_id       uuid NOT NULL REFERENCES c2c.tasks(id),
  step_id       uuid NOT NULL REFERENCES c2c.task_steps(id),
  agent_key     text NOT NULL REFERENCES c2c.agents(key),
  purpose       text NOT NULL CHECK (char_length(purpose) BETWEEN 1 AND 60),
  provider      text NOT NULL CHECK (char_length(provider) BETWEEN 1 AND 40),
  model         text NOT NULL CHECK (char_length(model) BETWEEN 1 AND 120),
  outcome       text NOT NULL CHECK (outcome IN ('ok', 'invalid_answer', 'provider_error')),
  error_kind    text CHECK (char_length(error_kind) <= 80),
  input_tokens  integer NOT NULL DEFAULT 0 CHECK (input_tokens >= 0),
  output_tokens integer NOT NULL DEFAULT 0 CHECK (output_tokens >= 0),
  units         numeric(12, 3) NOT NULL DEFAULT 0 CHECK (units >= 0),
  credits       numeric(12, 4) NOT NULL DEFAULT 0 CHECK (credits >= 0),
  latency_ms    integer NOT NULL DEFAULT 0 CHECK (latency_ms >= 0),
  simulated     boolean NOT NULL DEFAULT false,
  created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX usage_records_org_idx ON c2c.usage_records (org_id, created_at DESC);
CREATE INDEX usage_records_task_idx ON c2c.usage_records (task_id);

-- Append-only for everyone, the owner included.
CREATE FUNCTION c2c.usage_records_immutable() RETURNS trigger LANGUAGE plpgsql AS $f$
BEGIN
  RAISE EXCEPTION 'usage_records_are_append_only' USING ERRCODE = '42501';
END $f$;
CREATE TRIGGER trg_usage_records_immutable BEFORE UPDATE OR DELETE ON c2c.usage_records
  FOR EACH ROW EXECUTE FUNCTION c2c.usage_records_immutable();
CREATE TRIGGER trg_usage_records_no_truncate BEFORE TRUNCATE ON c2c.usage_records
  FOR EACH STATEMENT EXECUTE FUNCTION c2c.usage_records_immutable();

ALTER TABLE c2c.usage_records ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON c2c.usage_records FROM PUBLIC;
GRANT SELECT, INSERT ON c2c.usage_records TO c2c_app;

CREATE POLICY usage_records_select ON c2c.usage_records FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id()
         AND (c2c.has_org_permission(org_id, 'billing.read')
              OR EXISTS (SELECT 1 FROM c2c.tasks t WHERE t.id = usage_records.task_id)));
-- Written by the runner acting as the request's creator: their own request, its own step.
CREATE POLICY usage_records_insert ON c2c.usage_records FOR INSERT TO c2c_app
  WITH CHECK (org_id = c2c.current_org_id() AND EXISTS (
    SELECT 1 FROM c2c.tasks t JOIN c2c.task_steps s ON s.task_id = t.id
    WHERE t.id = usage_records.task_id AND s.id = usage_records.step_id AND t.org_id = usage_records.org_id
      AND t.created_by = c2c.current_user_id() AND c2c.has_org_permission(t.org_id, 'tasks.create')));

CREATE FUNCTION c2c.platform_ai_usage(p_days integer)
RETURNS TABLE (org_id uuid, calls bigint, failed_calls bigint, units numeric, input_tokens bigint,
               output_tokens bigint, last_at timestamptz)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  IF NOT c2c.has_platform_permission('platform.orgs.read') THEN
    RAISE EXCEPTION 'platform_permission_denied' USING ERRCODE = '42501';
  END IF;
  RETURN QUERY
    SELECT u.org_id, count(*), count(*) FILTER (WHERE u.outcome <> 'ok'), sum(u.units),
           sum(u.input_tokens)::bigint, sum(u.output_tokens)::bigint, max(u.created_at)
    FROM c2c.usage_records u
    WHERE u.created_at >= now() - make_interval(days => greatest(1, least(p_days, 366)))
    GROUP BY u.org_id;
END $f$;

REVOKE ALL ON FUNCTION c2c.usage_records_immutable(), c2c.platform_ai_usage(integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION c2c.platform_ai_usage(integer) TO c2c_app;
"""


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(SQL)


def downgrade() -> None:
    # Destructive: drops the usage history. Requires a backup and explicit approval.
    _exec(
        """
        DROP FUNCTION IF EXISTS c2c.platform_ai_usage(integer);
        DROP TABLE IF EXISTS c2c.usage_records;
        DROP FUNCTION IF EXISTS c2c.usage_records_immutable();
        """
    )
