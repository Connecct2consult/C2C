"""Sales pipeline (CRM) for C2C staff: leads and their activities (Phase 3 step 4, backlog E9-2).

Revision ID: 0008_sales_pipeline
Revises: 0007_business_records
Create Date: 2026-12-16

Leads are C2C's own prospects, not tenant data, so the rows carry no org_id (like website
enquiries, D-29). Row Level Security lets the runtime role through only for staff holding:
  * platform.sales.read   - see leads and activities;
  * platform.sales.write  - add and edit leads, log activities, turn an enquiry into a lead;
  * platform.sales.delete - delete leads and activities.
Customers' own records (clients, projects, ...) stay invisible to staff.
Purely additive except that c2c.platform_website_enquiries() now also returns the linked lead.
"""

from alembic import op

revision = "0008_sales_pipeline"
down_revision = "0007_business_records"
branch_labels = None
depends_on = None

SQL = r"""
CREATE TABLE c2c.sales_leads (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name             text NOT NULL CHECK (char_length(name) BETWEEN 2 AND 120),
  company          text CHECK (char_length(company) <= 160),
  email            text CHECK (email IS NULL OR (char_length(email) BETWEEN 3 AND 254 AND email LIKE '%_@_%')),
  phone            text CHECK (char_length(phone) <= 40),
  source           text NOT NULL DEFAULT 'other'
                   CHECK (source IN ('website_contact', 'website_consultation', 'referral', 'event', 'outbound', 'other')),
  interest         text NOT NULL DEFAULT 'other' CHECK (interest IN ('advisory', 'ai', 'solutions', 'other')),
  stage            text NOT NULL DEFAULT 'new'
                   CHECK (stage IN ('new', 'contacted', 'meeting', 'proposal', 'won', 'lost')),
  estimated_value  numeric(14, 2) CHECK (estimated_value >= 0),
  currency         text CHECK (currency ~ '^[A-Z]{3}$'),
  next_follow_up   date,
  owner_id         uuid REFERENCES c2c.users (id) ON DELETE SET NULL,
  enquiry_id       uuid UNIQUE REFERENCES c2c.website_enquiries (id) ON DELETE SET NULL,
  lost_reason      text CHECK (char_length(lost_reason) <= 500),
  notes            text CHECK (char_length(notes) <= 4000),
  stage_changed_at timestamptz NOT NULL DEFAULT now(),
  closed_at        timestamptz,
  created_by       uuid REFERENCES c2c.users (id) ON DELETE SET NULL,
  created_at       timestamptz NOT NULL DEFAULT now(),
  updated_at       timestamptz NOT NULL DEFAULT now(),
  CHECK (estimated_value IS NULL OR currency IS NOT NULL)
);
CREATE INDEX sales_leads_stage_idx ON c2c.sales_leads (stage);
CREATE INDEX sales_leads_follow_up_idx ON c2c.sales_leads (next_follow_up) WHERE next_follow_up IS NOT NULL;
CREATE INDEX sales_leads_created_idx ON c2c.sales_leads (created_at DESC);
CREATE INDEX sales_leads_owner_idx ON c2c.sales_leads (owner_id);

CREATE TABLE c2c.sales_activities (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  lead_id     uuid NOT NULL REFERENCES c2c.sales_leads (id) ON DELETE CASCADE,
  kind        text NOT NULL CHECK (kind IN ('note', 'call', 'email', 'meeting', 'proposal')),
  happened_at timestamptz NOT NULL DEFAULT now(),
  summary     text NOT NULL CHECK (char_length(summary) BETWEEN 1 AND 2000),
  created_by  uuid REFERENCES c2c.users (id) ON DELETE SET NULL,
  created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX sales_activities_lead_idx ON c2c.sales_activities (lead_id, happened_at DESC);

-- Stage bookkeeping the app cannot forget: when the stage changed, and when the lead closed.
CREATE FUNCTION c2c.sales_lead_stage() RETURNS trigger
LANGUAGE plpgsql AS $f$
BEGIN
  IF TG_OP = 'INSERT' OR NEW.stage IS DISTINCT FROM OLD.stage THEN
    NEW.stage_changed_at := now();
    NEW.closed_at := CASE WHEN NEW.stage IN ('won', 'lost') THEN now() END;
  END IF;
  RETURN NEW;
END $f$;
CREATE TRIGGER trg_sales_leads_stage BEFORE INSERT OR UPDATE ON c2c.sales_leads
  FOR EACH ROW EXECUTE FUNCTION c2c.sales_lead_stage();
CREATE TRIGGER trg_sales_leads_touch BEFORE UPDATE ON c2c.sales_leads
  FOR EACH ROW EXECUTE FUNCTION c2c.touch_updated_at();

ALTER TABLE c2c.sales_leads ENABLE ROW LEVEL SECURITY;
ALTER TABLE c2c.sales_activities ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON c2c.sales_leads, c2c.sales_activities FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE, DELETE ON c2c.sales_leads, c2c.sales_activities TO c2c_app;

CREATE POLICY sales_leads_select ON c2c.sales_leads FOR SELECT TO c2c_app
  USING (c2c.has_platform_permission('platform.sales.read'));
CREATE POLICY sales_leads_insert ON c2c.sales_leads FOR INSERT TO c2c_app
  WITH CHECK (c2c.has_platform_permission('platform.sales.write'));
CREATE POLICY sales_leads_update ON c2c.sales_leads FOR UPDATE TO c2c_app
  USING (c2c.has_platform_permission('platform.sales.write'))
  WITH CHECK (c2c.has_platform_permission('platform.sales.write'));
CREATE POLICY sales_leads_delete ON c2c.sales_leads FOR DELETE TO c2c_app
  USING (c2c.has_platform_permission('platform.sales.delete'));

CREATE POLICY sales_activities_select ON c2c.sales_activities FOR SELECT TO c2c_app
  USING (c2c.has_platform_permission('platform.sales.read'));
CREATE POLICY sales_activities_insert ON c2c.sales_activities FOR INSERT TO c2c_app
  WITH CHECK (c2c.has_platform_permission('platform.sales.write'));
CREATE POLICY sales_activities_delete ON c2c.sales_activities FOR DELETE TO c2c_app
  USING (c2c.has_platform_permission('platform.sales.delete'));

-- Turn a website enquiry into a lead (one lead per enquiry) and mark the enquiry in progress.
-- Needs both reading enquiries and writing leads. Visitors' words are kept in the lead's notes.
CREATE FUNCTION c2c.platform_enquiry_to_lead(p_enquiry uuid) RETURNS uuid
LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
DECLARE
  e c2c.website_enquiries;
  v_id uuid;
BEGIN
  IF NOT (c2c.has_platform_permission('platform.enquiries.read')
          AND c2c.has_platform_permission('platform.sales.write')) THEN
    RAISE EXCEPTION 'platform_permission_denied' USING ERRCODE = '42501';
  END IF;
  SELECT * INTO e FROM c2c.website_enquiries WHERE id = p_enquiry;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'enquiry_not_found' USING ERRCODE = 'P0002';
  END IF;
  IF EXISTS (SELECT 1 FROM c2c.sales_leads WHERE enquiry_id = p_enquiry) THEN
    RAISE EXCEPTION 'enquiry_already_converted' USING ERRCODE = 'P0001';
  END IF;
  INSERT INTO c2c.sales_leads (name, company, email, phone, source, interest, notes, owner_id, created_by, enquiry_id)
  VALUES (
    e.name, e.company, e.email, e.phone, 'website_' || e.kind,
    CASE WHEN e.topic IN ('advisory', 'ai', 'solutions') THEN e.topic ELSE 'other' END,
    nullif(concat_ws(E'\n', e.message,
                     CASE WHEN e.preferred_times IS NOT NULL
                          THEN 'Preferred times: ' || e.preferred_times || coalesce(' (' || e.timezone || ')', '') END),
           ''),
    c2c.current_user_id(), c2c.current_user_id(), e.id)
  RETURNING id INTO v_id;
  UPDATE c2c.website_enquiries SET status = 'in_progress' WHERE id = e.id AND status = 'new';
  RETURN v_id;
END $f$;

-- C2C staff who can own leads (people holding any platform role). Names and emails only.
CREATE FUNCTION c2c.platform_staff()
RETURNS TABLE (id uuid, email text, display_name text, role text)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  IF NOT c2c.has_platform_permission('platform.sales.read') THEN
    RAISE EXCEPTION 'platform_permission_denied' USING ERRCODE = '42501';
  END IF;
  RETURN QUERY
    SELECT u.id, u.email::text, u.display_name::text, r.key::text
    FROM c2c.platform_role_assignments a
    JOIN c2c.users u ON u.id = a.user_id AND u.deleted_at IS NULL
    JOIN c2c.roles r ON r.id = a.role_id
    ORDER BY u.email;
END $f$;

-- Enquiry counts for the founder overview: by kind and status, in two 30-day windows.
CREATE FUNCTION c2c.platform_enquiry_counts()
RETURNS TABLE (kind text, status text, last_30_days bigint, previous_30_days bigint, total bigint)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  IF NOT c2c.has_platform_permission('platform.enquiries.read') THEN
    RAISE EXCEPTION 'platform_permission_denied' USING ERRCODE = '42501';
  END IF;
  RETURN QUERY
    SELECT e.kind, e.status,
           count(*) FILTER (WHERE e.created_at > now() - interval '30 days'),
           count(*) FILTER (WHERE e.created_at <= now() - interval '30 days'
                              AND e.created_at > now() - interval '60 days'),
           count(*)
    FROM c2c.website_enquiries e
    GROUP BY e.kind, e.status;
END $f$;

-- The staff enquiry list now says which lead (if any) an enquiry became.
DROP FUNCTION c2c.platform_website_enquiries(integer);
CREATE FUNCTION c2c.platform_website_enquiries(p_limit integer DEFAULT 100)
RETURNS TABLE (id uuid, created_at timestamptz, kind text, status text, name text, email text,
               company text, phone text, topic text, message text, preferred_times text, timezone text,
               lead_id uuid)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  IF NOT c2c.has_platform_permission('platform.enquiries.read') THEN
    RAISE EXCEPTION 'platform_permission_denied' USING ERRCODE = '42501';
  END IF;
  RETURN QUERY
    SELECT e.id, e.created_at, e.kind, e.status, e.name, e.email, e.company, e.phone, e.topic,
           e.message, e.preferred_times, e.timezone, l.id
    FROM c2c.website_enquiries e
    LEFT JOIN c2c.sales_leads l ON l.enquiry_id = e.id
    ORDER BY e.created_at DESC, e.id
    LIMIT least(greatest(coalesce(p_limit, 100), 1), 500);
END $f$;

REVOKE ALL ON FUNCTION c2c.platform_enquiry_to_lead(uuid), c2c.platform_staff(), c2c.platform_enquiry_counts(),
                       c2c.platform_website_enquiries(integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION c2c.platform_enquiry_to_lead(uuid), c2c.platform_staff(), c2c.platform_enquiry_counts(),
                          c2c.platform_website_enquiries(integer) TO c2c_app;

INSERT INTO c2c.permissions (key, scope, description) VALUES
  ('platform.sales.read', 'platform', 'View the sales pipeline (leads and activities)'),
  ('platform.sales.write', 'platform', 'Add and edit leads and log sales activities'),
  ('platform.sales.delete', 'platform', 'Delete leads and sales activities');
INSERT INTO c2c.role_permissions (role_id, permission_id)
SELECT r.id, p.id FROM c2c.roles r JOIN c2c.permissions p
  ON p.key IN ('platform.sales.read', 'platform.sales.write')
WHERE r.key IN ('platform_owner', 'platform_admin', 'internal_employee');
INSERT INTO c2c.role_permissions (role_id, permission_id)
SELECT r.id, p.id FROM c2c.roles r JOIN c2c.permissions p ON p.key = 'platform.sales.delete'
WHERE r.key IN ('platform_owner', 'platform_admin');
"""

DOWNGRADE_SQL = r"""
DROP FUNCTION IF EXISTS c2c.platform_website_enquiries(integer);
CREATE FUNCTION c2c.platform_website_enquiries(p_limit integer DEFAULT 100)
RETURNS TABLE (id uuid, created_at timestamptz, kind text, status text, name text, email text,
               company text, phone text, topic text, message text, preferred_times text, timezone text)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
BEGIN
  IF NOT c2c.has_platform_permission('platform.enquiries.read') THEN
    RAISE EXCEPTION 'platform_permission_denied' USING ERRCODE = '42501';
  END IF;
  RETURN QUERY
    SELECT e.id, e.created_at, e.kind, e.status, e.name, e.email, e.company, e.phone, e.topic,
           e.message, e.preferred_times, e.timezone
    FROM c2c.website_enquiries e
    ORDER BY e.created_at DESC, e.id
    LIMIT least(greatest(coalesce(p_limit, 100), 1), 500);
END $f$;
REVOKE ALL ON FUNCTION c2c.platform_website_enquiries(integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION c2c.platform_website_enquiries(integer) TO c2c_app;
DROP FUNCTION IF EXISTS c2c.platform_enquiry_counts();
DROP FUNCTION IF EXISTS c2c.platform_staff();
DROP FUNCTION IF EXISTS c2c.platform_enquiry_to_lead(uuid);
DROP TABLE IF EXISTS c2c.sales_activities;
DROP TABLE IF EXISTS c2c.sales_leads;
DROP FUNCTION IF EXISTS c2c.sales_lead_stage();
DELETE FROM c2c.permissions WHERE key IN ('platform.sales.read', 'platform.sales.write', 'platform.sales.delete');
"""


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(SQL)


def downgrade() -> None:
    # Destructive: drops all leads and activities. Requires a backup and explicit approval.
    _exec(DOWNGRADE_SQL)
