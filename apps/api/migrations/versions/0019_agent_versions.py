"""Prompt versions of the AI employees (backlog E4-4, spec Part 6 "Prompt management").

* ``agent_versions``: every version of an AI employee's instructions and settings (prompt,
  model size, allowed tools, limits), numbered per employee, with who added it and a note. Rows
  are never changed or deleted (trigger, for every role). Started with each employee's current
  version; version 1 of the first five is in migration 0012.
* ``agents`` keeps the active version (``prompt_version`` and the copied settings), which is what
  requests use. A request reads its employees once when it starts, so activating a version never
  changes a request halfway.
* ``task_steps.prompt_version``: which version did each step, so results can be traced back.

Staff with ``platform.agents.manage`` ("Manage AI employees, models and prompts") use three
functions: ``platform_agent_versions`` (list), ``platform_agent_version_add`` (new version, not yet
active) and ``platform_agent_version_activate`` (make a version active, including going back to an
earlier one). Clients cannot call them. Purely additive.
"""

from alembic import op

revision = "0019_agent_versions"
down_revision = "0018_task_dependencies"
branch_labels = None
depends_on = None

SQL = r"""
CREATE TABLE c2c.agent_versions (
  id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  agent_key         text NOT NULL REFERENCES c2c.agents(key),
  version           integer NOT NULL CHECK (version >= 1),
  system_prompt     text NOT NULL CHECK (char_length(system_prompt) BETWEEN 20 AND 8000),
  model_tier        text NOT NULL CHECK (model_tier IN ('large', 'small')),
  allowed_tools     text[] NOT NULL DEFAULT '{}',
  max_tool_calls    integer NOT NULL CHECK (max_tool_calls BETWEEN 0 AND 10),
  max_output_tokens integer NOT NULL CHECK (max_output_tokens BETWEEN 100 AND 8000),
  note              text NOT NULL CHECK (char_length(note) BETWEEN 3 AND 300),
  created_by        uuid REFERENCES c2c.users(id),
  created_at        timestamptz NOT NULL DEFAULT now(),
  UNIQUE (agent_key, version)
);

CREATE FUNCTION c2c.agent_versions_immutable() RETURNS trigger LANGUAGE plpgsql AS $f$
BEGIN
  RAISE EXCEPTION 'agent_versions_are_append_only' USING ERRCODE = '42501';
END $f$;
CREATE TRIGGER agent_versions_no_update BEFORE UPDATE OR DELETE ON c2c.agent_versions
  FOR EACH ROW EXECUTE FUNCTION c2c.agent_versions_immutable();
CREATE TRIGGER agent_versions_no_truncate BEFORE TRUNCATE ON c2c.agent_versions
  FOR EACH STATEMENT EXECUTE FUNCTION c2c.agent_versions_immutable();

ALTER TABLE c2c.agent_versions ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON c2c.agent_versions FROM PUBLIC;

INSERT INTO c2c.agent_versions (agent_key, version, system_prompt, model_tier, allowed_tools, max_tool_calls,
                                max_output_tokens, note)
  SELECT key, prompt_version, system_prompt, model_tier, allowed_tools, max_tool_calls, max_output_tokens,
         'Active when version history started (migration 0019)'
  FROM c2c.agents;

ALTER TABLE c2c.task_steps ADD COLUMN prompt_version integer CHECK (prompt_version >= 1);
GRANT UPDATE (prompt_version) ON c2c.task_steps TO c2c_app;

CREATE FUNCTION c2c._platform_agents_check() RETURNS void
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  IF NOT c2c.has_platform_permission('platform.agents.manage') THEN
    RAISE EXCEPTION 'platform_permission_denied' USING ERRCODE = '42501';
  END IF;
END $f$;

CREATE FUNCTION c2c.platform_agent_versions(p_agent text)
RETURNS TABLE (version integer, active boolean, system_prompt text, model_tier text, allowed_tools text[],
               max_tool_calls integer, max_output_tokens integer, note text, created_by uuid,
               created_at timestamptz)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  PERFORM c2c._platform_agents_check();
  IF NOT EXISTS (SELECT 1 FROM c2c.agents a WHERE a.key = p_agent) THEN
    RAISE EXCEPTION 'agent_not_found' USING ERRCODE = 'P0002';
  END IF;
  RETURN QUERY
    SELECT v.version, v.version = a.prompt_version, v.system_prompt, v.model_tier, v.allowed_tools,
           v.max_tool_calls, v.max_output_tokens, v.note, v.created_by, v.created_at
    FROM c2c.agent_versions v JOIN c2c.agents a ON a.key = v.agent_key
    WHERE v.agent_key = p_agent ORDER BY v.version DESC;
END $f$;

CREATE FUNCTION c2c.platform_agent_version_add(
  p_agent text, p_prompt text, p_tier text, p_tools text[], p_max_tool_calls integer,
  p_max_output_tokens integer, p_note text
) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
DECLARE
  v_next integer;
BEGIN
  PERFORM c2c._platform_agents_check();
  PERFORM 1 FROM c2c.agents a WHERE a.key = p_agent FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'agent_not_found' USING ERRCODE = 'P0002';
  END IF;
  SELECT coalesce(max(v.version), 0) + 1 INTO v_next FROM c2c.agent_versions v WHERE v.agent_key = p_agent;
  v_next := greatest(v_next, (SELECT a.prompt_version + 1 FROM c2c.agents a WHERE a.key = p_agent));
  INSERT INTO c2c.agent_versions (agent_key, version, system_prompt, model_tier, allowed_tools, max_tool_calls,
                                  max_output_tokens, note, created_by)
    VALUES (p_agent, v_next, p_prompt, p_tier, coalesce(p_tools, '{}'), p_max_tool_calls, p_max_output_tokens,
            p_note, c2c.current_user_id());
  RETURN v_next;
END $f$;

CREATE FUNCTION c2c.platform_agent_version_activate(p_agent text, p_version integer) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
DECLARE
  v c2c.agent_versions%ROWTYPE;
BEGIN
  PERFORM c2c._platform_agents_check();
  SELECT * INTO v FROM c2c.agent_versions x WHERE x.agent_key = p_agent AND x.version = p_version;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'agent_version_not_found' USING ERRCODE = 'P0002';
  END IF;
  UPDATE c2c.agents a
     SET system_prompt = v.system_prompt, model_tier = v.model_tier, allowed_tools = v.allowed_tools,
         max_tool_calls = v.max_tool_calls, max_output_tokens = v.max_output_tokens,
         prompt_version = v.version, updated_at = now()
   WHERE a.key = p_agent;
END $f$;

REVOKE ALL ON FUNCTION c2c._platform_agents_check() FROM PUBLIC;
REVOKE ALL ON FUNCTION c2c.platform_agent_versions(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION c2c.platform_agent_version_add(text, text, text, text[], integer, integer, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION c2c.platform_agent_version_activate(text, integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION c2c._platform_agents_check() TO c2c_app;
GRANT EXECUTE ON FUNCTION c2c.platform_agent_versions(text) TO c2c_app;
GRANT EXECUTE ON FUNCTION c2c.platform_agent_version_add(text, text, text, text[], integer, integer, text) TO c2c_app;
GRANT EXECUTE ON FUNCTION c2c.platform_agent_version_activate(text, integer) TO c2c_app;
"""


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(SQL)


def downgrade() -> None:
    # Drops the version history (the active prompts stay in c2c.agents).
    _exec(
        """
        DROP FUNCTION IF EXISTS c2c.platform_agent_version_activate(text, integer);
        DROP FUNCTION IF EXISTS c2c.platform_agent_version_add(text, text, text, text[], integer, integer, text);
        DROP FUNCTION IF EXISTS c2c.platform_agent_versions(text);
        DROP FUNCTION IF EXISTS c2c._platform_agents_check();
        ALTER TABLE c2c.task_steps DROP COLUMN IF EXISTS prompt_version;
        DROP TABLE IF EXISTS c2c.agent_versions;
        DROP FUNCTION IF EXISTS c2c.agent_versions_immutable();
        """
    )
