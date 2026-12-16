"""Time-limited support access and admin directory (Phase 3 step 5, backlog E9-9 and E9-3).

Revision ID: 0009_support_access
Revises: 0008_sales_pipeline
Create Date: 2026-12-16

Support access (E9-9, moved from E1-8; D-26 says staff never see client content otherwise):
  * An organisation owner or admin (new org permission support.manage) opens a support grant
    with a reason and an end time (at most 7 days). They can end it early at any time.
  * While a grant is active, C2C staff holding platform.support_access can READ that
    organisation's business records (clients, projects, service requests, deliverables).
    Nothing else, and never write: only SELECT policies are added.
  * Every view is written to the organisation's own audit log (by the API), and the owner can
    read those entries next to the grants.
Admin directory (E9-3, first part): staff with platform.users.manage see a list of user
accounts (email, name, dates, two-factor on/off, staff role, number of organisations); staff
with platform.audit.read see the schema version and a few totals for the system health panel.
Purely additive.
"""

from alembic import op

revision = "0009_support_access"
down_revision = "0008_sales_pipeline"
branch_labels = None
depends_on = None

SQL = r"""
CREATE TABLE c2c.support_grants (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id      uuid NOT NULL REFERENCES c2c.organizations(id) ON DELETE CASCADE,
  reason      text NOT NULL CHECK (char_length(reason) BETWEEN 5 AND 500),
  created_by  uuid REFERENCES c2c.users(id) ON DELETE SET NULL,
  created_at  timestamptz NOT NULL DEFAULT now(),
  expires_at  timestamptz NOT NULL,
  revoked_at  timestamptz,
  revoked_by  uuid REFERENCES c2c.users(id) ON DELETE SET NULL,
  CHECK (expires_at > created_at AND expires_at <= created_at + interval '7 days'),
  CHECK (revoked_by IS NULL OR revoked_at IS NOT NULL)
);
CREATE INDEX ix_support_grants_org ON c2c.support_grants (org_id, created_at DESC);

-- Only "end it" can change a grant: reason, dates and organisation are fixed once written.
CREATE FUNCTION c2c.support_grant_guard() RETURNS trigger LANGUAGE plpgsql AS $f$
BEGIN
  IF NEW.org_id <> OLD.org_id OR NEW.reason <> OLD.reason OR NEW.created_at <> OLD.created_at
     OR NEW.expires_at <> OLD.expires_at OR NEW.created_by IS DISTINCT FROM OLD.created_by THEN
    RAISE EXCEPTION 'support_grant_immutable' USING ERRCODE = '42501';
  END IF;
  IF OLD.revoked_at IS NOT NULL THEN
    RAISE EXCEPTION 'support_grant_already_ended' USING ERRCODE = '42501';
  END IF;
  RETURN NEW;
END $f$;
CREATE TRIGGER support_grant_guard BEFORE UPDATE ON c2c.support_grants
  FOR EACH ROW EXECUTE FUNCTION c2c.support_grant_guard();

REVOKE ALL ON c2c.support_grants FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE ON c2c.support_grants TO c2c_app;   -- no DELETE: the history stays
ALTER TABLE c2c.support_grants ENABLE ROW LEVEL SECURITY;
ALTER TABLE c2c.support_grants FORCE ROW LEVEL SECURITY;
CREATE POLICY support_grants_select ON c2c.support_grants FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'support.manage'));
CREATE POLICY support_grants_insert ON c2c.support_grants FOR INSERT TO c2c_app
  WITH CHECK (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'support.manage')
              AND created_by = c2c.current_user_id() AND revoked_at IS NULL
              AND created_at > now() - interval '1 minute' AND created_at <= now() + interval '1 minute');
CREATE POLICY support_grants_update ON c2c.support_grants FOR UPDATE TO c2c_app
  USING (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'support.manage'))
  WITH CHECK (org_id = c2c.current_org_id() AND revoked_by = c2c.current_user_id());

-- True only for a staff member with platform.support_access while the organisation has an
-- active (not ended, not expired) grant and is not deleted.
CREATE FUNCTION c2c.has_support_access(p_org uuid) RETURNS boolean
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  IF p_org IS NULL OR NOT c2c.has_platform_permission('platform.support_access') THEN
    RETURN false;
  END IF;
  RETURN EXISTS (
    SELECT 1 FROM c2c.support_grants g JOIN c2c.organizations o ON o.id = g.org_id
    WHERE g.org_id = p_org AND g.revoked_at IS NULL AND g.expires_at > now() AND o.deleted_at IS NULL);
END $f$;

-- Read-only door for support staff; the member policies from 0007 are unchanged.
CREATE POLICY clients_support_select ON c2c.clients FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id() AND c2c.has_support_access(org_id));
CREATE POLICY projects_support_select ON c2c.projects FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id() AND c2c.has_support_access(org_id));
CREATE POLICY service_requests_support_select ON c2c.service_requests FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id() AND c2c.has_support_access(org_id));
CREATE POLICY deliverables_support_select ON c2c.deliverables FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id() AND c2c.has_support_access(org_id));

-- Staff: organisations that currently allow support access.
CREATE FUNCTION c2c.platform_support_orgs()
RETURNS TABLE (org_id uuid, org_name text, grant_id uuid, reason text, created_at timestamptz,
               expires_at timestamptz, granted_by text)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  IF NOT c2c.has_platform_permission('platform.support_access') THEN
    RAISE EXCEPTION 'platform_permission_denied' USING ERRCODE = '42501';
  END IF;
  RETURN QUERY
    SELECT o.id, o.name::text, g.id, g.reason, g.created_at, g.expires_at,
           coalesce(u.display_name, u.email)::text
    FROM c2c.support_grants g
    JOIN c2c.organizations o ON o.id = g.org_id AND o.deleted_at IS NULL
    LEFT JOIN c2c.users u ON u.id = g.created_by
    WHERE g.revoked_at IS NULL AND g.expires_at > now()
    ORDER BY g.expires_at;
END $f$;

-- Owners/admins: who from C2C looked at what, and when (support.* entries of their audit log).
CREATE FUNCTION c2c.org_support_log(p_org uuid, p_limit integer DEFAULT 100)
RETURNS TABLE (id bigint, created_at timestamptz, action text, actor text, metadata jsonb)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  IF p_org IS DISTINCT FROM c2c.current_org_id() OR NOT c2c.has_org_permission(p_org, 'support.manage') THEN
    RAISE EXCEPTION 'permission_denied' USING ERRCODE = '42501';
  END IF;
  RETURN QUERY
    SELECT a.id, a.created_at, a.action::text, coalesce(u.display_name, u.email)::text, a.metadata
    FROM c2c.audit_logs a LEFT JOIN c2c.users u ON u.id = a.actor_user_id
    WHERE a.org_id = p_org AND a.action LIKE 'support.%'
    ORDER BY a.created_at DESC, a.id DESC
    LIMIT least(greatest(coalesce(p_limit, 100), 1), 500);
END $f$;

-- Admin: user accounts (metadata only).
CREATE FUNCTION c2c.platform_user_directory()
RETURNS TABLE (id uuid, email text, display_name text, created_at timestamptz, deleted_at timestamptz,
               last_sign_in_at timestamptz, mfa_enabled boolean, platform_role text, org_count bigint)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
DECLARE
  has_auth boolean := to_regclass('auth.users') IS NOT NULL AND to_regclass('auth.mfa_factors') IS NOT NULL;
BEGIN
  IF NOT c2c.has_platform_permission('platform.users.manage') THEN
    RAISE EXCEPTION 'platform_permission_denied' USING ERRCODE = '42501';
  END IF;
  IF has_auth THEN
    RETURN QUERY EXECUTE $q$
      SELECT u.id, u.email::text, u.display_name::text, u.created_at, u.deleted_at, au.last_sign_in_at,
             EXISTS (SELECT 1 FROM auth.mfa_factors f WHERE f.user_id = u.id AND f.status::text = 'verified'),
             r.key::text,
             (SELECT count(*) FROM c2c.organization_members m JOIN c2c.organizations o ON o.id = m.org_id
               WHERE m.user_id = u.id AND m.status = 'active' AND o.deleted_at IS NULL)
      FROM c2c.users u
      LEFT JOIN auth.users au ON au.id = u.id
      LEFT JOIN c2c.platform_role_assignments pra ON pra.user_id = u.id
      LEFT JOIN c2c.roles r ON r.id = pra.role_id
      ORDER BY u.created_at DESC $q$;
  ELSE
    RETURN QUERY
      SELECT u.id, u.email::text, u.display_name::text, u.created_at, u.deleted_at, NULL::timestamptz, false,
             r.key::text,
             (SELECT count(*) FROM c2c.organization_members m JOIN c2c.organizations o ON o.id = m.org_id
               WHERE m.user_id = u.id AND m.status = 'active' AND o.deleted_at IS NULL)
      FROM c2c.users u
      LEFT JOIN c2c.platform_role_assignments pra ON pra.user_id = u.id
      LEFT JOIN c2c.roles r ON r.id = pra.role_id
      ORDER BY u.created_at DESC;
  END IF;
END $f$;

-- Admin: figures for the system health panel.
CREATE FUNCTION c2c.platform_system_status()
RETURNS TABLE (schema_version text, users bigint, organisations bigint, active_support_grants bigint,
               audit_entries_24h bigint)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, public, pg_temp
AS $f$
BEGIN
  IF NOT c2c.has_platform_permission('platform.audit.read') THEN
    RAISE EXCEPTION 'platform_permission_denied' USING ERRCODE = '42501';
  END IF;
  RETURN QUERY
    SELECT (SELECT string_agg(version_num::text, ',') FROM public.alembic_version),
           (SELECT count(*) FROM c2c.users WHERE deleted_at IS NULL),
           (SELECT count(*) FROM c2c.organizations WHERE deleted_at IS NULL),
           (SELECT count(*) FROM c2c.support_grants WHERE revoked_at IS NULL AND expires_at > now()),
           (SELECT count(*) FROM c2c.audit_logs WHERE created_at > now() - interval '24 hours');
END $f$;

REVOKE ALL ON FUNCTION c2c.has_support_access(uuid), c2c.platform_support_orgs(), c2c.org_support_log(uuid, integer),
  c2c.platform_user_directory(), c2c.platform_system_status(), c2c.support_grant_guard() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION c2c.has_support_access(uuid), c2c.platform_support_orgs(), c2c.org_support_log(uuid, integer),
  c2c.platform_user_directory(), c2c.platform_system_status() TO c2c_app;

INSERT INTO c2c.permissions (key, scope, description) VALUES
  ('support.manage', 'organization', 'Give C2C support time-limited read access and see its use');
INSERT INTO c2c.role_permissions (role_id, permission_id)
SELECT r.id, p.id FROM c2c.roles r JOIN c2c.permissions p ON p.key = 'support.manage'
WHERE r.key IN ('org_owner', 'org_admin');
"""

DOWNGRADE_SQL = r"""
DELETE FROM c2c.role_permissions WHERE permission_id IN (SELECT id FROM c2c.permissions WHERE key = 'support.manage');
DELETE FROM c2c.permissions WHERE key = 'support.manage';
DROP FUNCTION IF EXISTS c2c.platform_system_status();
DROP FUNCTION IF EXISTS c2c.platform_user_directory();
DROP FUNCTION IF EXISTS c2c.org_support_log(uuid, integer);
DROP FUNCTION IF EXISTS c2c.platform_support_orgs();
DROP POLICY IF EXISTS clients_support_select ON c2c.clients;
DROP POLICY IF EXISTS projects_support_select ON c2c.projects;
DROP POLICY IF EXISTS service_requests_support_select ON c2c.service_requests;
DROP POLICY IF EXISTS deliverables_support_select ON c2c.deliverables;
DROP FUNCTION IF EXISTS c2c.has_support_access(uuid);
DROP TABLE IF EXISTS c2c.support_grants;
DROP FUNCTION IF EXISTS c2c.support_grant_guard();
"""


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(SQL)


def downgrade() -> None:
    # Destructive: drops the support-grant history. Requires a backup and explicit approval.
    _exec(DOWNGRADE_SQL)
