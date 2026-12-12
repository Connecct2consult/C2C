"""Organisation lifecycle guards and platform-role helpers.

Revision ID: 0002_org_lifecycle_platform
Revises: 0001_foundation
Create Date: 2026-12-12

* orgs_update lets holders of org.update OR org.delete through; this trigger splits the two, so
  renaming needs org.update and (soft) deleting needs org.delete. Restoring a deleted org is not
  possible through the API role at all.
* Platform staff never receive tenant rows through RLS. They get a narrow SECURITY DEFINER
  directory of organisation *metadata* (no customer content), gated on platform.orgs.read.
"""

from alembic import op

revision = "0002_org_lifecycle_platform"
down_revision = "0001_foundation"
branch_labels = None
depends_on = None

SQL = r"""
CREATE FUNCTION c2c.guard_org_update() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  IF NEW.id <> OLD.id OR NEW.created_by IS DISTINCT FROM OLD.created_by OR NEW.slug <> OLD.slug THEN
    RAISE EXCEPTION 'immutable_column' USING ERRCODE = '42501';
  END IF;
  IF NEW.deleted_at IS DISTINCT FROM OLD.deleted_at THEN
    IF OLD.deleted_at IS NOT NULL OR NOT c2c.has_org_permission(OLD.id, 'org.delete') THEN
      RAISE EXCEPTION 'org_delete_denied' USING ERRCODE = '42501';
    END IF;
  END IF;
  IF NEW.name IS DISTINCT FROM OLD.name AND NOT c2c.has_org_permission(OLD.id, 'org.update') THEN
    RAISE EXCEPTION 'org_update_denied' USING ERRCODE = '42501';
  END IF;
  RETURN NEW;
END $f$;

-- Applies to the runtime role only; the migration owner (maintenance) is not restricted.
CREATE TRIGGER trg_guard_org_update BEFORE UPDATE ON c2c.organizations
  FOR EACH ROW WHEN (pg_has_role(current_user, 'c2c_app', 'MEMBER'))
  EXECUTE FUNCTION c2c.guard_org_update();

CREATE FUNCTION c2c.has_platform_permission(p_perm text) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
  SELECT EXISTS (
    SELECT 1
    FROM c2c.platform_role_assignments a
    JOIN c2c.users u ON u.id = a.user_id AND u.deleted_at IS NULL
    JOIN c2c.role_permissions rp ON rp.role_id = a.role_id
    JOIN c2c.permissions p ON p.id = rp.permission_id
    WHERE a.user_id = c2c.current_user_id() AND p.key = p_perm)
$f$;

CREATE FUNCTION c2c.platform_org_directory()
RETURNS TABLE (id uuid, name text, slug text, created_at timestamptz, deleted_at timestamptz, member_count bigint)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  IF NOT c2c.has_platform_permission('platform.orgs.read') THEN
    RAISE EXCEPTION 'platform_permission_denied' USING ERRCODE = '42501';
  END IF;
  RETURN QUERY
    SELECT o.id, o.name::text, o.slug::text, o.created_at, o.deleted_at,
           (SELECT count(*) FROM c2c.organization_members m WHERE m.org_id = o.id AND m.status = 'active')
    FROM c2c.organizations o
    ORDER BY o.created_at DESC;
END $f$;

REVOKE ALL ON FUNCTION c2c.guard_org_update(), c2c.has_platform_permission(text), c2c.platform_org_directory() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION c2c.has_platform_permission(text), c2c.platform_org_directory() TO c2c_app;
"""


def upgrade() -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(SQL))


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_guard_org_update ON c2c.organizations")
    op.execute("DROP FUNCTION IF EXISTS c2c.platform_org_directory()")
    op.execute("DROP FUNCTION IF EXISTS c2c.has_platform_permission(text)")
    op.execute("DROP FUNCTION IF EXISTS c2c.guard_org_update()")
