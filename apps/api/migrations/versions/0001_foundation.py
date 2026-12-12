"""Foundation: identity, tenancy, RBAC, audit — with Row Level Security.

Revision ID: 0001_foundation
Revises:
Create Date: 2026-12-12

Security model (DECISION_LOG D-06):
* All tables live in schema c2c (not exposed by Supabase's auto REST API).
* Tables are owned by the migration role. The runtime API connects as a login role that is a
  member of c2c_app: NOBYPASSRLS, not an owner, so every query is filtered by the policies below.
* Tenant context arrives per transaction via set_config('app.current_user_id' / 'app.current_org_id').
* Helper predicates are SECURITY DEFINER functions (owner rights) to avoid policy recursion.
"""

from alembic import op

revision = "0001_foundation"
down_revision = None
branch_labels = None
depends_on = None

PERMISSIONS_SEED = [
    ("org.read", "organization", "View organisation details"),
    ("org.update", "organization", "Edit organisation details"),
    ("org.delete", "organization", "Delete (deactivate) the organisation"),
    ("members.read", "organization", "View members"),
    ("members.invite", "organization", "Invite members and manage invitations"),
    ("members.manage_roles", "organization", "Change member roles"),
    ("members.remove", "organization", "Remove members"),
    ("audit.read", "organization", "View the organisation audit log"),
    ("billing.read", "organization", "View subscription and billing"),
    ("billing.manage", "organization", "Change subscription and payment methods"),
    ("finance.records.read", "organization", "View financial records"),
    ("finance.records.write", "organization", "Edit financial records"),
    ("payroll.read", "organization", "View confidential payroll information"),
    ("tasks.create", "organization", "Create AI tasks"),
    ("tasks.read", "organization", "View AI tasks and outputs"),
    ("approvals.decide", "organization", "Approve or reject AI actions"),
    ("knowledge.read", "organization", "Search and read the knowledge hub"),
    ("knowledge.manage", "organization", "Upload and manage documents"),
    ("agents.use", "organization", "Assign work to AI employees"),
    ("integrations.manage", "organization", "Connect and disconnect integrations"),
    ("settings.manage", "organization", "Manage organisation settings"),
    ("platform.orgs.read", "platform", "List organisations (metadata only, no customer content)"),
    ("platform.users.manage", "platform", "Manage platform users"),
    ("platform.agents.manage", "platform", "Manage AI employees, models and prompts"),
    ("platform.config.manage", "platform", "Manage plans, credits and feature flags"),
    ("platform.audit.read", "platform", "Read platform audit and security logs"),
    ("platform.support_access", "platform", "Request time-limited, reasoned support access"),
    ("platform.financials.read", "platform", "View C2C company financials (founder dashboard)"),
]

ROLES_SEED = [
    (
        "platform_owner",
        "platform",
        "Platform Owner",
        [
            "platform.orgs.read",
            "platform.users.manage",
            "platform.agents.manage",
            "platform.config.manage",
            "platform.audit.read",
            "platform.support_access",
            "platform.financials.read",
        ],
    ),
    (
        "platform_admin",
        "platform",
        "Platform Administrator",
        [
            "platform.orgs.read",
            "platform.users.manage",
            "platform.agents.manage",
            "platform.config.manage",
            "platform.audit.read",
            "platform.support_access",
        ],
    ),
    (
        "internal_employee",
        "platform",
        "Internal C2C Employee",
        [
            "platform.orgs.read",
            "platform.support_access",
        ],
    ),
    (
        "org_owner",
        "organization",
        "Organization Owner",
        [
            "org.read",
            "org.update",
            "org.delete",
            "members.read",
            "members.invite",
            "members.manage_roles",
            "members.remove",
            "audit.read",
            "billing.read",
            "billing.manage",
            "finance.records.read",
            "finance.records.write",
            "payroll.read",
            "tasks.create",
            "tasks.read",
            "approvals.decide",
            "knowledge.read",
            "knowledge.manage",
            "agents.use",
            "integrations.manage",
            "settings.manage",
        ],
    ),
    (
        "org_admin",
        "organization",
        "Organization Administrator",
        [
            "org.read",
            "org.update",
            "members.read",
            "members.invite",
            "members.manage_roles",
            "members.remove",
            "audit.read",
            "billing.read",
            "finance.records.read",
            "finance.records.write",
            "tasks.create",
            "tasks.read",
            "approvals.decide",
            "knowledge.read",
            "knowledge.manage",
            "agents.use",
            "integrations.manage",
            "settings.manage",
        ],
    ),
    (
        "finance_manager",
        "organization",
        "Finance Manager",
        [
            "org.read",
            "members.read",
            "billing.read",
            "finance.records.read",
            "finance.records.write",
            "payroll.read",
            "tasks.create",
            "tasks.read",
            "approvals.decide",
            "knowledge.read",
            "agents.use",
        ],
    ),
    (
        "department_manager",
        "organization",
        "Department Manager",
        [
            "org.read",
            "members.read",
            "tasks.create",
            "tasks.read",
            "approvals.decide",
            "knowledge.read",
            "knowledge.manage",
            "agents.use",
        ],
    ),
    (
        "standard_employee",
        "organization",
        "Standard Employee",
        [
            "org.read",
            "members.read",
            "tasks.create",
            "tasks.read",
            "knowledge.read",
            "agents.use",
        ],
    ),
    (
        "read_only_viewer",
        "organization",
        "Read-only Viewer",
        [
            "org.read",
            "members.read",
            "tasks.read",
            "knowledge.read",
        ],
    ),
]

SCHEMA_SQL = r"""
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'c2c_app') THEN
    CREATE ROLE c2c_app NOLOGIN NOBYPASSRLS;
  END IF;
END $$;

CREATE SCHEMA IF NOT EXISTS c2c;
REVOKE ALL ON SCHEMA c2c FROM PUBLIC;
GRANT USAGE ON SCHEMA c2c TO c2c_app;

-- ---------- context helpers ----------
CREATE FUNCTION c2c.current_user_id() RETURNS uuid LANGUAGE sql STABLE
AS $f$ SELECT NULLIF(current_setting('app.current_user_id', true), '')::uuid $f$;

CREATE FUNCTION c2c.current_org_id() RETURNS uuid LANGUAGE sql STABLE
AS $f$ SELECT NULLIF(current_setting('app.current_org_id', true), '')::uuid $f$;

CREATE FUNCTION c2c.touch_updated_at() RETURNS trigger LANGUAGE plpgsql
AS $f$ BEGIN NEW.updated_at := now(); RETURN NEW; END $f$;

-- ---------- tables ----------
CREATE TABLE c2c.users (
  id            uuid PRIMARY KEY,                      -- Supabase auth.users id
  email         varchar(320) NOT NULL UNIQUE CHECK (email = lower(email)),
  display_name  varchar(200),
  locale        varchar(16) NOT NULL DEFAULT 'en',
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now(),
  deleted_at    timestamptz
);

CREATE TABLE c2c.organizations (
  id          uuid PRIMARY KEY,
  name        varchar(200) NOT NULL CHECK (length(btrim(name)) >= 2),
  slug        varchar(80) NOT NULL UNIQUE,
  created_by  uuid NOT NULL REFERENCES c2c.users(id),
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now(),
  deleted_at  timestamptz
);

CREATE TABLE c2c.roles (
  id     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  key    varchar(64) NOT NULL UNIQUE,
  name   varchar(120) NOT NULL,
  scope  varchar(16) NOT NULL CHECK (scope IN ('platform', 'organization'))
);

CREATE TABLE c2c.permissions (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  key          varchar(64) NOT NULL UNIQUE,
  scope        varchar(16) NOT NULL CHECK (scope IN ('platform', 'organization')),
  description  text NOT NULL
);

CREATE TABLE c2c.role_permissions (
  role_id        uuid NOT NULL REFERENCES c2c.roles(id) ON DELETE CASCADE,
  permission_id  uuid NOT NULL REFERENCES c2c.permissions(id) ON DELETE CASCADE,
  PRIMARY KEY (role_id, permission_id)
);

CREATE TABLE c2c.organization_members (
  id          uuid PRIMARY KEY,
  org_id      uuid NOT NULL REFERENCES c2c.organizations(id),
  user_id     uuid NOT NULL REFERENCES c2c.users(id),
  role_id     uuid NOT NULL REFERENCES c2c.roles(id),
  status      varchar(16) NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'suspended')),
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now(),
  UNIQUE (org_id, user_id)
);
CREATE INDEX ix_members_user ON c2c.organization_members (user_id);

CREATE TABLE c2c.platform_role_assignments (
  user_id     uuid PRIMARY KEY REFERENCES c2c.users(id),
  role_id     uuid NOT NULL REFERENCES c2c.roles(id),
  created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE c2c.invitations (
  id           uuid PRIMARY KEY,
  org_id       uuid NOT NULL REFERENCES c2c.organizations(id),
  email        varchar(320) NOT NULL CHECK (email = lower(email)),
  role_id      uuid NOT NULL REFERENCES c2c.roles(id),
  token_hash   varchar(64) NOT NULL UNIQUE,
  invited_by   uuid NOT NULL REFERENCES c2c.users(id),
  expires_at   timestamptz NOT NULL,
  accepted_at  timestamptz,
  accepted_by  uuid REFERENCES c2c.users(id),
  revoked_at   timestamptz,
  created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_invitations_org ON c2c.invitations (org_id);

CREATE TABLE c2c.audit_logs (
  id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  org_id         uuid REFERENCES c2c.organizations(id),
  actor_user_id  uuid REFERENCES c2c.users(id),
  action         varchar(100) NOT NULL,
  target_type    varchar(64),
  target_id      varchar(64),
  metadata       jsonb NOT NULL DEFAULT '{}'::jsonb,
  ip             inet,
  user_agent     varchar(400),
  request_id     varchar(64),
  created_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_audit_org_created ON c2c.audit_logs (org_id, created_at DESC);

CREATE TRIGGER trg_users_touch BEFORE UPDATE ON c2c.users FOR EACH ROW EXECUTE FUNCTION c2c.touch_updated_at();
CREATE TRIGGER trg_orgs_touch BEFORE UPDATE ON c2c.organizations FOR EACH ROW EXECUTE FUNCTION c2c.touch_updated_at();
CREATE TRIGGER trg_members_touch BEFORE UPDATE ON c2c.organization_members FOR EACH ROW EXECUTE FUNCTION c2c.touch_updated_at();

-- Members may only hold organisation-scoped roles; platform roles only platform-scoped ones.
CREATE FUNCTION c2c.check_role_scope() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
DECLARE expected text := TG_ARGV[0];
BEGIN
  IF NOT EXISTS (SELECT 1 FROM c2c.roles WHERE id = NEW.role_id AND scope = expected) THEN
    RAISE EXCEPTION 'role % is not % scoped', NEW.role_id, expected USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END $f$;
CREATE TRIGGER trg_members_role_scope BEFORE INSERT OR UPDATE OF role_id ON c2c.organization_members
  FOR EACH ROW EXECUTE FUNCTION c2c.check_role_scope('organization');
CREATE TRIGGER trg_invitations_role_scope BEFORE INSERT OR UPDATE OF role_id ON c2c.invitations
  FOR EACH ROW EXECUTE FUNCTION c2c.check_role_scope('organization');
CREATE TRIGGER trg_platform_role_scope BEFORE INSERT OR UPDATE OF role_id ON c2c.platform_role_assignments
  FOR EACH ROW EXECUTE FUNCTION c2c.check_role_scope('platform');

-- ---------- SECURITY DEFINER predicates used by policies ----------
CREATE FUNCTION c2c.is_org_member(p_org uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
  SELECT EXISTS (
    SELECT 1 FROM c2c.organization_members m JOIN c2c.organizations o ON o.id = m.org_id
    WHERE m.org_id = p_org AND m.user_id = c2c.current_user_id()
      AND m.status = 'active' AND o.deleted_at IS NULL)
$f$;

CREATE FUNCTION c2c.has_org_permission(p_org uuid, p_perm text) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
  SELECT EXISTS (
    SELECT 1
    FROM c2c.organization_members m
    JOIN c2c.organizations o ON o.id = m.org_id
    JOIN c2c.role_permissions rp ON rp.role_id = m.role_id
    JOIN c2c.permissions p ON p.id = rp.permission_id
    WHERE m.org_id = p_org AND m.user_id = c2c.current_user_id()
      AND m.status = 'active' AND o.deleted_at IS NULL AND p.key = p_perm)
$f$;

CREATE FUNCTION c2c.org_has_members(p_org uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$ SELECT EXISTS (SELECT 1 FROM c2c.organization_members WHERE org_id = p_org) $f$;

CREATE FUNCTION c2c.is_new_org_of_current_user(p_org uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
  SELECT EXISTS (SELECT 1 FROM c2c.organizations WHERE id = p_org AND created_by = c2c.current_user_id())
     AND NOT EXISTS (SELECT 1 FROM c2c.organization_members WHERE org_id = p_org)
$f$;

CREATE FUNCTION c2c.shares_org_with(p_user uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
  SELECT EXISTS (
    SELECT 1 FROM c2c.organization_members a
    JOIN c2c.organization_members b ON a.org_id = b.org_id
    WHERE a.user_id = c2c.current_user_id() AND b.user_id = p_user
      AND a.status = 'active' AND a.org_id = c2c.current_org_id())
$f$;

CREATE FUNCTION c2c.accept_invitation(p_token_hash text) RETURNS uuid
LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
DECLARE
  inv c2c.invitations%ROWTYPE;
  uid uuid := c2c.current_user_id();
  uemail text;
BEGIN
  IF uid IS NULL THEN
    RAISE EXCEPTION 'no_user_context' USING ERRCODE = '42501';
  END IF;
  SELECT email INTO uemail FROM c2c.users WHERE id = uid AND deleted_at IS NULL;
  SELECT * INTO inv FROM c2c.invitations WHERE token_hash = p_token_hash FOR UPDATE;
  IF NOT FOUND OR inv.accepted_at IS NOT NULL OR inv.revoked_at IS NOT NULL
     OR inv.expires_at <= now() OR uemail IS NULL OR inv.email <> lower(uemail)
     OR EXISTS (SELECT 1 FROM c2c.organizations WHERE id = inv.org_id AND deleted_at IS NOT NULL) THEN
    RAISE EXCEPTION 'invalid_invitation' USING ERRCODE = 'P0002';
  END IF;
  INSERT INTO c2c.organization_members (id, org_id, user_id, role_id)
  VALUES (gen_random_uuid(), inv.org_id, uid, inv.role_id)
  ON CONFLICT (org_id, user_id) DO NOTHING;
  UPDATE c2c.invitations SET accepted_at = now(), accepted_by = uid WHERE id = inv.id;
  RETURN inv.org_id;
END $f$;

REVOKE ALL ON ALL FUNCTIONS IN SCHEMA c2c FROM PUBLIC;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA c2c TO c2c_app;

-- ---------- grants (least privilege) ----------
REVOKE ALL ON ALL TABLES IN SCHEMA c2c FROM PUBLIC;
GRANT SELECT ON c2c.roles, c2c.permissions, c2c.role_permissions TO c2c_app;
GRANT SELECT, INSERT, UPDATE ON c2c.users, c2c.organizations, c2c.organization_members, c2c.invitations TO c2c_app;
GRANT DELETE ON c2c.organization_members TO c2c_app;
GRANT SELECT ON c2c.platform_role_assignments TO c2c_app;
GRANT SELECT, INSERT ON c2c.audit_logs TO c2c_app;   -- append-only: no UPDATE/DELETE

-- ---------- Row Level Security ----------
ALTER TABLE c2c.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE c2c.organizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE c2c.organization_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE c2c.platform_role_assignments ENABLE ROW LEVEL SECURITY;
ALTER TABLE c2c.invitations ENABLE ROW LEVEL SECURITY;
ALTER TABLE c2c.audit_logs ENABLE ROW LEVEL SECURITY;

CREATE POLICY users_select ON c2c.users FOR SELECT TO c2c_app
  USING (id = c2c.current_user_id() OR c2c.shares_org_with(id));
CREATE POLICY users_insert ON c2c.users FOR INSERT TO c2c_app
  WITH CHECK (id = c2c.current_user_id());
CREATE POLICY users_update ON c2c.users FOR UPDATE TO c2c_app
  USING (id = c2c.current_user_id()) WITH CHECK (id = c2c.current_user_id());

CREATE POLICY orgs_select ON c2c.organizations FOR SELECT TO c2c_app
  USING (c2c.is_org_member(id) OR (created_by = c2c.current_user_id() AND NOT c2c.org_has_members(id)));
CREATE POLICY orgs_insert ON c2c.organizations FOR INSERT TO c2c_app
  WITH CHECK (created_by = c2c.current_user_id() AND id = c2c.current_org_id());
CREATE POLICY orgs_update ON c2c.organizations FOR UPDATE TO c2c_app
  USING (id = c2c.current_org_id() AND (c2c.has_org_permission(id, 'org.update') OR c2c.has_org_permission(id, 'org.delete')))
  WITH CHECK (id = c2c.current_org_id());

CREATE POLICY members_select ON c2c.organization_members FOR SELECT TO c2c_app
  USING (user_id = c2c.current_user_id() OR (org_id = c2c.current_org_id() AND c2c.is_org_member(org_id)));
CREATE POLICY members_insert ON c2c.organization_members FOR INSERT TO c2c_app
  WITH CHECK (
    org_id = c2c.current_org_id() AND (
      c2c.has_org_permission(org_id, 'members.invite')
      OR (user_id = c2c.current_user_id() AND c2c.is_new_org_of_current_user(org_id))));
CREATE POLICY members_update ON c2c.organization_members FOR UPDATE TO c2c_app
  USING (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'members.manage_roles'))
  WITH CHECK (org_id = c2c.current_org_id());
CREATE POLICY members_delete ON c2c.organization_members FOR DELETE TO c2c_app
  USING (org_id = c2c.current_org_id()
         AND (c2c.has_org_permission(org_id, 'members.remove') OR user_id = c2c.current_user_id()));

CREATE POLICY platform_roles_select ON c2c.platform_role_assignments FOR SELECT TO c2c_app
  USING (user_id = c2c.current_user_id());

CREATE POLICY invitations_all ON c2c.invitations FOR ALL TO c2c_app
  USING (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'members.invite'))
  WITH CHECK (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'members.invite'));

CREATE POLICY audit_select ON c2c.audit_logs FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'audit.read'));
CREATE POLICY audit_insert ON c2c.audit_logs FOR INSERT TO c2c_app
  WITH CHECK (actor_user_id IS NOT DISTINCT FROM c2c.current_user_id()
              AND (org_id IS NULL OR org_id = c2c.current_org_id()));

-- Defence in depth on Supabase: never expose app tables to its API roles, even by accident.
DO $$
DECLARE r text;
BEGIN
  FOREACH r IN ARRAY ARRAY['anon', 'authenticated'] LOOP
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
      EXECUTE format('REVOKE ALL ON SCHEMA c2c FROM %I', r);
      EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA c2c FROM %I', r);
      EXECUTE format('REVOKE ALL ON ALL FUNCTIONS IN SCHEMA c2c FROM %I', r);
    END IF;
  END LOOP;
END $$;
"""


def _q(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _exec_script(sql: str) -> None:
    """Run a multi-statement script via the driver's simple-query protocol (asyncpg's prepared
    statements accept one command only). Alembic runs inside a greenlet, so await_only is valid."""
    from sqlalchemy.util import await_only

    driver_conn = op.get_bind().connection.dbapi_connection.driver_connection
    await_only(driver_conn.execute(sql))


def upgrade() -> None:
    _exec_script(SCHEMA_SQL)
    for key, scope, description in PERMISSIONS_SEED:
        op.execute(
            f"INSERT INTO c2c.permissions (key, scope, description) VALUES ({_q(key)}, {_q(scope)}, {_q(description)})"
        )
    for key, scope, name, perms in ROLES_SEED:
        op.execute(f"INSERT INTO c2c.roles (key, scope, name) VALUES ({_q(key)}, {_q(scope)}, {_q(name)})")
        keys = ", ".join(_q(p) for p in perms)
        op.execute(
            "INSERT INTO c2c.role_permissions (role_id, permission_id) "
            f"SELECT r.id, p.id FROM c2c.roles r JOIN c2c.permissions p ON p.key IN ({keys}) "
            f"WHERE r.key = {_q(key)} AND p.scope = r.scope"
        )


def downgrade() -> None:
    # Destructive: drops all Phase 1 data. Requires a backup and explicit approval (spec Part 1).
    op.execute("DROP SCHEMA IF EXISTS c2c CASCADE")
