"""Website enquiries: contact and consultation-booking forms (Phase 2, backlog E3-3).

Revision ID: 0005_website_enquiries
Revises: 0004_platform_audit
Create Date: 2026-12-13

Visitors are not signed in, so the runtime role gets NO direct access to the table. Two
SECURITY DEFINER functions are the only doors:
  * c2c.submit_website_enquiry(...)  - anyone may insert one row (with a per-email flood guard);
  * c2c.platform_website_enquiries() - C2C staff holding platform.enquiries.read may list them.
Prospects are not tenants, so these rows carry no org_id (see DECISION_LOG D-29).
"""

from alembic import op

revision = "0005_website_enquiries"
down_revision = "0004_platform_audit"
branch_labels = None
depends_on = None

SQL = r"""
CREATE TABLE c2c.website_enquiries (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  kind            text NOT NULL CHECK (kind IN ('contact', 'consultation')),
  name            text NOT NULL CHECK (char_length(name) BETWEEN 2 AND 120),
  email           text NOT NULL CHECK (char_length(email) BETWEEN 3 AND 254 AND email LIKE '%_@_%'),
  company         text CHECK (char_length(company) <= 160),
  phone           text CHECK (char_length(phone) <= 40),
  topic           text NOT NULL CHECK (topic IN ('advisory', 'ai', 'solutions', 'pricing', 'partnership', 'other')),
  message         text CHECK (char_length(message) <= 4000),
  preferred_times text CHECK (char_length(preferred_times) <= 300),
  timezone        text CHECK (char_length(timezone) <= 80),
  status          text NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'in_progress', 'closed')),
  created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX website_enquiries_created_idx ON c2c.website_enquiries (created_at DESC);
CREATE INDEX website_enquiries_email_idx ON c2c.website_enquiries (lower(email), created_at DESC);
ALTER TABLE c2c.website_enquiries ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON c2c.website_enquiries FROM PUBLIC;

CREATE FUNCTION c2c.submit_website_enquiry(
  p_kind text, p_name text, p_email text, p_company text, p_phone text, p_topic text,
  p_message text, p_preferred_times text, p_timezone text)
RETURNS uuid
LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
DECLARE
  v_id uuid;
BEGIN
  -- Flood guard that works even when Redis is down: at most 5 enquiries per email per hour.
  IF (SELECT count(*) FROM c2c.website_enquiries
      WHERE lower(email) = lower(p_email) AND created_at > now() - interval '1 hour') >= 5 THEN
    RAISE EXCEPTION 'enquiry_rate_limited' USING ERRCODE = 'P0001';
  END IF;
  INSERT INTO c2c.website_enquiries
    (kind, name, email, company, phone, topic, message, preferred_times, timezone)
  VALUES
    (p_kind, btrim(p_name), lower(btrim(p_email)), nullif(btrim(p_company), ''), nullif(btrim(p_phone), ''),
     p_topic, nullif(btrim(p_message), ''), nullif(btrim(p_preferred_times), ''), nullif(btrim(p_timezone), ''))
  RETURNING id INTO v_id;
  RETURN v_id;
END $f$;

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

REVOKE ALL ON FUNCTION c2c.submit_website_enquiry(text, text, text, text, text, text, text, text, text),
                       c2c.platform_website_enquiries(integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION c2c.submit_website_enquiry(text, text, text, text, text, text, text, text, text),
                          c2c.platform_website_enquiries(integer) TO c2c_app;

INSERT INTO c2c.permissions (key, scope, description)
VALUES ('platform.enquiries.read', 'platform', 'Read website contact and consultation requests');
INSERT INTO c2c.role_permissions (role_id, permission_id)
SELECT r.id, p.id FROM c2c.roles r JOIN c2c.permissions p ON p.key = 'platform.enquiries.read'
WHERE r.key IN ('platform_owner', 'platform_admin', 'internal_employee');
"""


def upgrade() -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(SQL))


def downgrade() -> None:
    op.execute("DELETE FROM c2c.permissions WHERE key = 'platform.enquiries.read'")
    op.execute("DROP FUNCTION IF EXISTS c2c.platform_website_enquiries(integer)")
    op.execute(
        "DROP FUNCTION IF EXISTS c2c.submit_website_enquiry(text, text, text, text, text, text, text, text, text)"
    )
    op.execute("DROP TABLE IF EXISTS c2c.website_enquiries")
