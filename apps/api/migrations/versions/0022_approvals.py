"""Human approval of AI actions (backlog E6-3, spec Part 6.4 "Human approval architecture").

* ``approval_requests``: an action an AI employee asked to take on a request (task): who asked
  (the task's creator), the organisation, the AI employee, the action, the data, its level, its
  status, who decided, when, and the result of carrying it out.
  - Level 2 (approval required, e.g. record changes) waits as ``pending`` until someone decides.
  - Level 3 (restricted: payments, bank transfers, tax, legal, payroll) is recorded as
    ``restricted`` and can never be approved or carried out by C2C.
* ``approval_decisions``: every decision (approve, reject, request changes) with an optional
  comment. Never changed or deleted.
* ``approval_policies``: per organisation and action, whether the person who asked may approve
  their own action (default: no).

RLS: a request is visible to the person who asked and to members with ``approvals.decide``.
Deciding needs ``approvals.decide``, a pending level-2 request, and someone other than the
person who asked unless the organisation's policy allows it, all checked here in the database as
well as in the API, so the rules cannot be bypassed. Purely additive.
"""

from alembic import op

revision = "0022_approvals"
down_revision = "0021_tool_library_v1"
branch_labels = None
depends_on = None

SQL = r"""
CREATE TABLE c2c.approval_policies (
  org_id              uuid NOT NULL REFERENCES c2c.organizations(id),
  action_type         text NOT NULL CHECK (action_type ~ '^[a-z_]+\.[a-z_]+$'),
  allow_self_approval boolean NOT NULL DEFAULT false,
  updated_by          uuid NOT NULL REFERENCES c2c.users(id),
  updated_at          timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (org_id, action_type)
);

CREATE TABLE c2c.approval_requests (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id           uuid NOT NULL REFERENCES c2c.organizations(id),
  task_id          uuid REFERENCES c2c.tasks(id),
  step_position    integer CHECK (step_position BETWEEN 0 AND 20),
  agent_key        text REFERENCES c2c.agents(key),
  requested_by     uuid NOT NULL REFERENCES c2c.users(id),
  action_type      text NOT NULL CHECK (action_type ~ '^[a-z_]+\.[a-z_]+$'),
  level            smallint NOT NULL CHECK (level IN (2, 3)),
  summary          text NOT NULL CHECK (char_length(summary) BETWEEN 3 AND 300),
  payload          jsonb NOT NULL DEFAULT '{}',
  status           text NOT NULL CHECK (status IN ('pending', 'approved', 'rejected', 'changes_requested',
                                                    'executed', 'failed', 'restricted')),
  execution_result text CHECK (char_length(execution_result) <= 500),
  decided_by       uuid REFERENCES c2c.users(id),
  decided_at       timestamptz,
  created_at       timestamptz NOT NULL DEFAULT now(),
  updated_at       timestamptz NOT NULL DEFAULT now(),
  CHECK ((level = 3) = (status = 'restricted'))
);
CREATE INDEX approval_requests_org_idx ON c2c.approval_requests (org_id, status, created_at DESC);
CREATE INDEX approval_requests_task_idx ON c2c.approval_requests (task_id);

CREATE TABLE c2c.approval_decisions (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  request_id  uuid NOT NULL REFERENCES c2c.approval_requests(id),
  org_id      uuid NOT NULL REFERENCES c2c.organizations(id),
  decided_by  uuid NOT NULL REFERENCES c2c.users(id),
  decision    text NOT NULL CHECK (decision IN ('approved', 'rejected', 'changes_requested')),
  comment     text CHECK (char_length(comment) <= 1000),
  created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX approval_decisions_request_idx ON c2c.approval_decisions (request_id);

ALTER TABLE c2c.approval_policies ENABLE ROW LEVEL SECURITY;
ALTER TABLE c2c.approval_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE c2c.approval_decisions ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON c2c.approval_policies, c2c.approval_requests, c2c.approval_decisions FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE (allow_self_approval, updated_by, updated_at) ON c2c.approval_policies TO c2c_app;
GRANT SELECT, INSERT ON c2c.approval_requests TO c2c_app;
GRANT UPDATE (status, execution_result, decided_by, decided_at, updated_at) ON c2c.approval_requests TO c2c_app;
GRANT SELECT, INSERT ON c2c.approval_decisions TO c2c_app;

CREATE POLICY approval_policies_select ON c2c.approval_policies FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'tasks.read'));
CREATE POLICY approval_policies_insert ON c2c.approval_policies FOR INSERT TO c2c_app
  WITH CHECK (org_id = c2c.current_org_id() AND updated_by = c2c.current_user_id()
              AND c2c.has_org_permission(org_id, 'settings.manage'));
CREATE POLICY approval_policies_update ON c2c.approval_policies FOR UPDATE TO c2c_app
  USING (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'settings.manage'))
  WITH CHECK (updated_by = c2c.current_user_id());

CREATE POLICY approval_requests_select ON c2c.approval_requests FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id() AND (requested_by = c2c.current_user_id()
         OR c2c.has_org_permission(org_id, 'approvals.decide')));
CREATE POLICY approval_requests_insert ON c2c.approval_requests FOR INSERT TO c2c_app
  WITH CHECK (org_id = c2c.current_org_id() AND requested_by = c2c.current_user_id()
              AND decided_by IS NULL AND decided_at IS NULL AND execution_result IS NULL
              AND status IN ('pending', 'restricted')
              AND c2c.has_org_permission(org_id, 'tasks.create'));
CREATE POLICY approval_requests_update ON c2c.approval_requests FOR UPDATE TO c2c_app
  USING (org_id = c2c.current_org_id() AND level = 2 AND status IN ('pending', 'approved')
         AND c2c.has_org_permission(org_id, 'approvals.decide'))
  WITH CHECK (status <> 'restricted' AND decided_by = c2c.current_user_id());

CREATE POLICY approval_decisions_select ON c2c.approval_decisions FOR SELECT TO c2c_app
  USING (EXISTS (SELECT 1 FROM c2c.approval_requests r WHERE r.id = request_id));
CREATE POLICY approval_decisions_insert ON c2c.approval_decisions FOR INSERT TO c2c_app
  WITH CHECK (
    org_id = c2c.current_org_id() AND decided_by = c2c.current_user_id()
    AND c2c.has_org_permission(org_id, 'approvals.decide')
    AND EXISTS (
      SELECT 1 FROM c2c.approval_requests r
       WHERE r.id = request_id AND r.org_id = c2c.current_org_id() AND r.level = 2 AND r.status = 'pending'
         AND (r.requested_by <> c2c.current_user_id() OR EXISTS (
              SELECT 1 FROM c2c.approval_policies p
               WHERE p.org_id = r.org_id AND p.action_type = r.action_type AND p.allow_self_approval))));
"""


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(SQL)


def downgrade() -> None:
    # Drops the approval history. Requires a backup and explicit approval once in use.
    _exec(
        "DROP TABLE IF EXISTS c2c.approval_decisions; DROP TABLE IF EXISTS c2c.approval_requests;"
        " DROP TABLE IF EXISTS c2c.approval_policies;"
    )
