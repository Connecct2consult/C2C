"""Execution log for C2C staff (backlog E4-8, spec Part 6 "Execution logs").

Staff with ``platform.audit.read`` ("Read platform audit and security logs") can look into AI
requests across organisations to find out what ran, which step stopped and why, and what it used:

* ``platform_ai_runs``: one row per request (organisation, status, failure kind, attempts,
  number of steps, AI calls, units, credits, times), filtered by days, status, failure kind and
  organisation, or one request by its id.
* ``platform_ai_run_steps``: a request's steps (kind, AI employee, status, model, tokens, units,
  tool calls, attempts, the system's error message).
* ``platform_ai_run_events``: its timeline as event types with the tool or limit involved.
* ``platform_ai_run_calls``: its AI calls (purpose, model, outcome, tokens, units, time taken).

Never returned: the request, its title, the AI's answers or questions, instructions, work, or the
wording of timeline entries. Client text stays visible only to the person who made the request
(RLS, migration 0012). Read-only and purely additive.
"""

from alembic import op

revision = "0017_platform_ai_runs"
down_revision = "0016_task_failures"
branch_labels = None
depends_on = None

SQL = r"""
CREATE FUNCTION c2c._platform_ai_log_check() RETURNS void
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  IF NOT c2c.has_platform_permission('platform.audit.read') THEN
    RAISE EXCEPTION 'platform_permission_denied' USING ERRCODE = '42501';
  END IF;
END $f$;

CREATE FUNCTION c2c.platform_ai_runs(
  p_days integer, p_status text, p_failure_kind text, p_org uuid, p_task uuid, p_limit integer
)
RETURNS TABLE (task_id uuid, org_id uuid, org_name text, status text, failure_kind text, error text,
               attempts integer, simulated boolean, steps bigint, calls bigint, failed_calls bigint,
               units numeric, credits numeric, created_at timestamptz, started_at timestamptz,
               finished_at timestamptz, updated_at timestamptz)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  PERFORM c2c._platform_ai_log_check();
  RETURN QUERY
    SELECT t.id, t.org_id, o.name::text, t.status::text, t.failure_kind::text, t.error::text, t.attempts, t.simulated,
           (SELECT count(*) FROM c2c.task_steps s WHERE s.task_id = t.id),
           (SELECT count(*) FROM c2c.usage_records u WHERE u.task_id = t.id),
           (SELECT count(*) FROM c2c.usage_records u WHERE u.task_id = t.id AND u.outcome <> 'ok'),
           t.units, t.credits, t.created_at, t.started_at, t.finished_at, t.updated_at
    FROM c2c.tasks t JOIN c2c.organizations o ON o.id = t.org_id
    WHERE (p_task IS NOT NULL OR t.created_at >= now() - make_interval(days => greatest(1, least(p_days, 366))))
      AND (p_task IS NULL OR t.id = p_task)
      AND (p_status IS NULL OR t.status = p_status)
      AND (p_failure_kind IS NULL OR t.failure_kind = p_failure_kind)
      AND (p_org IS NULL OR t.org_id = p_org)
    ORDER BY t.created_at DESC
    LIMIT greatest(1, least(p_limit, 500));
END $f$;

CREATE FUNCTION c2c.platform_ai_run_steps(p_task uuid)
RETURNS TABLE (task_position integer, kind text, agent_key text, status text, model text,
               input_tokens integer, output_tokens integer, units numeric, tool_calls integer,
               attempts integer, error text, started_at timestamptz, finished_at timestamptz)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  PERFORM c2c._platform_ai_log_check();
  RETURN QUERY
    SELECT s.position::integer, s.kind::text, s.agent_key::text, s.status::text, s.model::text, s.input_tokens,
           s.output_tokens, s.units, s.tool_calls, s.attempts, s.error::text, s.started_at, s.finished_at
    FROM c2c.task_steps s WHERE s.task_id = p_task ORDER BY s.position;
END $f$;

CREATE FUNCTION c2c.platform_ai_run_events(p_task uuid)
RETURNS TABLE (id bigint, type text, tool text, limit_kind text, at timestamptz)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  PERFORM c2c._platform_ai_log_check();
  RETURN QUERY
    SELECT e.id, e.type::text, e.data->>'tool', e.data->>'limit', e.at
    FROM c2c.task_events e WHERE e.task_id = p_task ORDER BY e.id LIMIT 500;
END $f$;

CREATE FUNCTION c2c.platform_ai_run_calls(p_task uuid)
RETURNS TABLE (id bigint, agent_key text, purpose text, model text, outcome text, error_kind text,
               input_tokens integer, output_tokens integer, units numeric, latency_ms integer,
               simulated boolean, created_at timestamptz)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  PERFORM c2c._platform_ai_log_check();
  RETURN QUERY
    SELECT u.id, u.agent_key::text, u.purpose::text, u.model::text, u.outcome::text, u.error_kind::text, u.input_tokens,
           u.output_tokens, u.units, u.latency_ms, u.simulated, u.created_at
    FROM c2c.usage_records u WHERE u.task_id = p_task ORDER BY u.id LIMIT 500;
END $f$;

REVOKE ALL ON FUNCTION c2c._platform_ai_log_check() FROM PUBLIC;
REVOKE ALL ON FUNCTION c2c.platform_ai_runs(integer, text, text, uuid, uuid, integer) FROM PUBLIC;
REVOKE ALL ON FUNCTION c2c.platform_ai_run_steps(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION c2c.platform_ai_run_events(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION c2c.platform_ai_run_calls(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION c2c._platform_ai_log_check() TO c2c_app;
GRANT EXECUTE ON FUNCTION c2c.platform_ai_runs(integer, text, text, uuid, uuid, integer) TO c2c_app;
GRANT EXECUTE ON FUNCTION c2c.platform_ai_run_steps(uuid) TO c2c_app;
GRANT EXECUTE ON FUNCTION c2c.platform_ai_run_events(uuid) TO c2c_app;
GRANT EXECUTE ON FUNCTION c2c.platform_ai_run_calls(uuid) TO c2c_app;
"""


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(SQL)


def downgrade() -> None:
    _exec(
        """
        DROP FUNCTION IF EXISTS c2c.platform_ai_run_calls(uuid);
        DROP FUNCTION IF EXISTS c2c.platform_ai_run_events(uuid);
        DROP FUNCTION IF EXISTS c2c.platform_ai_run_steps(uuid);
        DROP FUNCTION IF EXISTS c2c.platform_ai_runs(integer, text, text, uuid, uuid, integer);
        DROP FUNCTION IF EXISTS c2c._platform_ai_log_check();
        """
    )
