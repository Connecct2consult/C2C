"""In-app notifications and per-person notification settings (Phase 3 step 6, backlog E9-5).

Revision ID: 0010_notifications
Revises: 0009_support_access
Create Date: 2026-12-16

  * c2c.notifications: one row per person per event. People read and mark only their own.
    The API cannot insert rows directly; it calls two SECURITY DEFINER functions that work out
    the recipients themselves, so nobody can address a notification to an arbitrary person:
      - notify_org: members of the caller's current organisation who hold a given permission
        (never the person who caused the event).
      - notify_staff: C2C staff who hold a given platform permission.
  * A notification about an organisation disappears from view once the person is no longer an
    active member of it; a staff notification disappears once the person is no longer staff.
  * subject is a short snapshot of a record title (organisation notifications only; at most
    200 characters). Staff notifications carry no names or contact details: only a link.
  * c2c.notification_preferences: a person can switch off each kind in the app; the functions
    skip people who did.
Purely additive.
"""

from alembic import op

revision = "0010_notifications"
down_revision = "0009_support_access"
branch_labels = None
depends_on = None

SQL = r"""
CREATE DOMAIN c2c.notification_kind AS text CHECK (VALUE IN (
  'request.created',        -- a new service request in your organisation
  'request.status',         -- the status of a service request you submitted changed
  'deliverable.delivered',  -- a deliverable was marked delivered
  'member.role',            -- your role in an organisation changed
  'support.granted',        -- someone gave C2C support access
  'support.ended',          -- someone ended C2C support access
  'support.viewed',         -- C2C support first looked during a grant
  'staff.enquiry',          -- a website enquiry or booking arrived
  'staff.lead_assigned'     -- a sales lead was given to you
));

CREATE TABLE c2c.notifications (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     uuid NOT NULL REFERENCES c2c.users(id) ON DELETE CASCADE,
  org_id      uuid REFERENCES c2c.organizations(id) ON DELETE CASCADE,
  kind        c2c.notification_kind NOT NULL,
  entity_id   uuid,
  subject     text CHECK (subject IS NULL OR char_length(subject) <= 200),
  detail      text CHECK (detail IS NULL OR char_length(detail) <= 50),
  actor_id    uuid REFERENCES c2c.users(id) ON DELETE SET NULL,
  created_at  timestamptz NOT NULL DEFAULT now(),
  read_at     timestamptz,
  CHECK ((kind LIKE 'staff.%') = (org_id IS NULL)),
  CHECK (org_id IS NOT NULL OR subject IS NULL)
);
CREATE INDEX ix_notifications_user ON c2c.notifications (user_id, created_at DESC);
CREATE INDEX ix_notifications_unread ON c2c.notifications (user_id) WHERE read_at IS NULL;

CREATE TABLE c2c.notification_preferences (
  user_id     uuid NOT NULL REFERENCES c2c.users(id) ON DELETE CASCADE,
  kind        c2c.notification_kind NOT NULL,
  in_app      boolean NOT NULL DEFAULT true,
  updated_at  timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, kind)
);

-- Membership and staff checks that do not depend on the current organisation context.
CREATE FUNCTION c2c.is_active_member(p_org uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
  SELECT EXISTS (
    SELECT 1 FROM c2c.organization_members m JOIN c2c.organizations o ON o.id = m.org_id
    WHERE m.org_id = p_org AND m.user_id = c2c.current_user_id() AND m.status = 'active'
      AND o.deleted_at IS NULL)
$f$;
CREATE FUNCTION c2c.is_staff() RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
  SELECT EXISTS (SELECT 1 FROM c2c.platform_role_assignments WHERE user_id = c2c.current_user_id())
$f$;

REVOKE ALL ON c2c.notifications, c2c.notification_preferences FROM PUBLIC;
GRANT SELECT ON c2c.notifications TO c2c_app;
GRANT UPDATE (read_at) ON c2c.notifications TO c2c_app;      -- no INSERT, no DELETE
GRANT SELECT, INSERT, UPDATE, DELETE ON c2c.notification_preferences TO c2c_app;
ALTER TABLE c2c.notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE c2c.notifications FORCE ROW LEVEL SECURITY;
ALTER TABLE c2c.notification_preferences ENABLE ROW LEVEL SECURITY;
ALTER TABLE c2c.notification_preferences FORCE ROW LEVEL SECURITY;
CREATE POLICY notifications_select ON c2c.notifications FOR SELECT TO c2c_app
  USING (user_id = c2c.current_user_id()
         AND CASE WHEN org_id IS NULL THEN c2c.is_staff() ELSE c2c.is_active_member(org_id) END);
CREATE POLICY notifications_update ON c2c.notifications FOR UPDATE TO c2c_app
  USING (user_id = c2c.current_user_id()
         AND CASE WHEN org_id IS NULL THEN c2c.is_staff() ELSE c2c.is_active_member(org_id) END)
  WITH CHECK (user_id = c2c.current_user_id());
CREATE POLICY notification_preferences_own ON c2c.notification_preferences FOR ALL TO c2c_app
  USING (user_id = c2c.current_user_id()) WITH CHECK (user_id = c2c.current_user_id());

-- Organisation events. The caller must be working in p_org (as a member, or as support staff
-- during an open grant for 'support.viewed'). Recipients: active members holding p_permission,
-- never the caller, minus anyone who switched the kind off. p_only_user narrows it to one person
-- (who must still qualify). 'support.viewed' goes out once per grant per person.
CREATE FUNCTION c2c.notify_org(p_org uuid, p_kind c2c.notification_kind, p_permission text, p_entity uuid,
                               p_subject text, p_detail text, p_only_user uuid DEFAULT NULL)
RETURNS integer
LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
DECLARE
  me uuid := c2c.current_user_id();
  n integer;
BEGIN
  IF p_kind LIKE 'staff.%' OR p_permission NOT LIKE '%.%' OR p_permission LIKE 'platform.%' THEN
    RAISE EXCEPTION 'notification_invalid' USING ERRCODE = '22023';
  END IF;
  IF me IS NULL OR p_org IS DISTINCT FROM c2c.current_org_id()
     OR NOT (c2c.is_active_member(p_org) OR (p_kind = 'support.viewed' AND c2c.has_support_access(p_org))) THEN
    RAISE EXCEPTION 'notification_not_allowed' USING ERRCODE = '42501';
  END IF;
  INSERT INTO c2c.notifications (user_id, org_id, kind, entity_id, subject, detail, actor_id)
  SELECT DISTINCT m.user_id, p_org, p_kind, p_entity, left(p_subject, 200), left(p_detail, 50), me
  FROM c2c.organization_members m
  JOIN c2c.role_permissions rp ON rp.role_id = m.role_id
  JOIN c2c.permissions p ON p.id = rp.permission_id AND p.key = p_permission
  JOIN c2c.users u ON u.id = m.user_id AND u.deleted_at IS NULL
  WHERE m.org_id = p_org AND m.status = 'active' AND m.user_id <> me
    AND (p_only_user IS NULL OR m.user_id = p_only_user)
    AND NOT EXISTS (SELECT 1 FROM c2c.notification_preferences np
                    WHERE np.user_id = m.user_id AND np.kind = p_kind AND NOT np.in_app)
    AND NOT (p_kind = 'support.viewed' AND EXISTS (
          SELECT 1 FROM c2c.notifications x
          WHERE x.user_id = m.user_id AND x.kind = 'support.viewed' AND x.entity_id = p_entity));
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n;
END $f$;

-- C2C staff events. May be called without a signed-in person (a website enquiry), so it only
-- ever reaches staff holding the named platform permission, and carries no names or details.
CREATE FUNCTION c2c.notify_staff(p_kind c2c.notification_kind, p_permission text, p_entity uuid,
                                 p_only_user uuid DEFAULT NULL)
RETURNS integer
LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
DECLARE
  me uuid := c2c.current_user_id();
  n integer;
BEGIN
  IF p_kind NOT LIKE 'staff.%' OR p_permission NOT LIKE 'platform.%' THEN
    RAISE EXCEPTION 'notification_invalid' USING ERRCODE = '22023';
  END IF;
  INSERT INTO c2c.notifications (user_id, org_id, kind, entity_id, actor_id)
  SELECT DISTINCT a.user_id, NULL::uuid, p_kind, p_entity, me
  FROM c2c.platform_role_assignments a
  JOIN c2c.role_permissions rp ON rp.role_id = a.role_id
  JOIN c2c.permissions p ON p.id = rp.permission_id AND p.key = p_permission
  JOIN c2c.users u ON u.id = a.user_id AND u.deleted_at IS NULL
  WHERE a.user_id IS DISTINCT FROM me
    AND (p_only_user IS NULL OR a.user_id = p_only_user)
    AND NOT EXISTS (SELECT 1 FROM c2c.notification_preferences np
                    WHERE np.user_id = a.user_id AND np.kind = p_kind AND NOT np.in_app);
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n;
END $f$;

REVOKE ALL ON FUNCTION c2c.is_active_member(uuid), c2c.is_staff(),
  c2c.notify_org(uuid, c2c.notification_kind, text, uuid, text, text, uuid),
  c2c.notify_staff(c2c.notification_kind, text, uuid, uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION c2c.is_active_member(uuid), c2c.is_staff(),
  c2c.notify_org(uuid, c2c.notification_kind, text, uuid, text, text, uuid),
  c2c.notify_staff(c2c.notification_kind, text, uuid, uuid) TO c2c_app;
"""

DOWNGRADE_SQL = r"""
DROP FUNCTION IF EXISTS c2c.notify_staff(c2c.notification_kind, text, uuid, uuid);
DROP FUNCTION IF EXISTS c2c.notify_org(uuid, c2c.notification_kind, text, uuid, text, text, uuid);
DROP TABLE IF EXISTS c2c.notification_preferences;
DROP TABLE IF EXISTS c2c.notifications;
DROP FUNCTION IF EXISTS c2c.is_staff();
DROP FUNCTION IF EXISTS c2c.is_active_member(uuid);
DROP DOMAIN IF EXISTS c2c.notification_kind;
"""


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(SQL)


def downgrade() -> None:
    # Destructive: drops everyone's notifications and settings. Requires a backup and explicit approval.
    _exec(DOWNGRADE_SQL)
