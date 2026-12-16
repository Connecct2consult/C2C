"""Business records: clients, projects, service requests, deliverables (Phase 3, backlog E9-6).

Revision ID: 0007_business_records
Revises: 0006_mfa_recovery_codes
Create Date: 2026-12-16

Each row belongs to one organisation and is visible only inside it (Row Level Security on
org_id = the verified organisation of the request, plus a permission check):
  * business.read   - see the records;
  * business.write  - create and edit them;
  * business.delete - delete them.
Links between records (project -> client, request -> project, deliverable -> project) use
composite foreign keys (org_id, id), so a record can never point into another organisation.
Purely additive: no existing table or row changes.
"""

from alembic import op

revision = "0007_business_records"
down_revision = "0006_mfa_recovery_codes"
branch_labels = None
depends_on = None

TABLES = ("deliverables", "service_requests", "projects", "clients")

SQL = r"""
CREATE TABLE c2c.clients (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id      uuid NOT NULL REFERENCES c2c.organizations(id),
  name        text NOT NULL CHECK (char_length(name) BETWEEN 2 AND 200),
  email       text CHECK (char_length(email) BETWEEN 3 AND 254 AND email LIKE '%_@_%'),
  phone       text CHECK (char_length(phone) <= 40),
  status      text NOT NULL DEFAULT 'active' CHECK (status IN ('lead', 'active', 'inactive')),
  notes       text CHECK (char_length(notes) <= 4000),
  created_by  uuid NOT NULL REFERENCES c2c.users(id),
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now(),
  UNIQUE (org_id, id)
);

CREATE TABLE c2c.projects (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id      uuid NOT NULL REFERENCES c2c.organizations(id),
  client_id   uuid,
  name        text NOT NULL CHECK (char_length(name) BETWEEN 2 AND 200),
  status      text NOT NULL DEFAULT 'planned'
              CHECK (status IN ('planned', 'active', 'on_hold', 'completed', 'cancelled')),
  start_date  date,
  due_date    date,
  description text CHECK (char_length(description) <= 4000),
  created_by  uuid NOT NULL REFERENCES c2c.users(id),
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now(),
  UNIQUE (org_id, id),
  CHECK (due_date IS NULL OR start_date IS NULL OR due_date >= start_date),
  -- Deleting a client keeps its projects, unlinked (client_id only; org_id stays).
  FOREIGN KEY (org_id, client_id) REFERENCES c2c.clients (org_id, id) ON DELETE SET NULL (client_id)
);

CREATE TABLE c2c.service_requests (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id      uuid NOT NULL REFERENCES c2c.organizations(id),
  project_id  uuid,
  title       text NOT NULL CHECK (char_length(title) BETWEEN 2 AND 200),
  description text CHECK (char_length(description) <= 4000),
  category    text NOT NULL DEFAULT 'other' CHECK (category IN ('advisory', 'ai', 'solutions', 'other')),
  priority    text NOT NULL DEFAULT 'normal' CHECK (priority IN ('low', 'normal', 'high', 'urgent')),
  status      text NOT NULL DEFAULT 'submitted'
              CHECK (status IN ('submitted', 'in_review', 'in_progress', 'completed', 'closed')),
  created_by  uuid NOT NULL REFERENCES c2c.users(id),
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (org_id, project_id) REFERENCES c2c.projects (org_id, id) ON DELETE SET NULL (project_id)
);

CREATE TABLE c2c.deliverables (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id      uuid NOT NULL REFERENCES c2c.organizations(id),
  project_id  uuid NOT NULL,
  title       text NOT NULL CHECK (char_length(title) BETWEEN 2 AND 200),
  status      text NOT NULL DEFAULT 'not_started'
              CHECK (status IN ('not_started', 'in_progress', 'delivered', 'accepted')),
  due_date    date,
  description text CHECK (char_length(description) <= 4000),
  created_by  uuid NOT NULL REFERENCES c2c.users(id),
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now(),
  -- A project with deliverables cannot be deleted until they are (the API explains this).
  FOREIGN KEY (org_id, project_id) REFERENCES c2c.projects (org_id, id) ON DELETE RESTRICT
);

CREATE INDEX clients_org_idx ON c2c.clients (org_id, created_at DESC);
CREATE INDEX projects_org_idx ON c2c.projects (org_id, created_at DESC);
CREATE INDEX projects_client_idx ON c2c.projects (org_id, client_id);
CREATE INDEX service_requests_org_idx ON c2c.service_requests (org_id, created_at DESC);
CREATE INDEX service_requests_project_idx ON c2c.service_requests (org_id, project_id);
CREATE INDEX deliverables_org_idx ON c2c.deliverables (org_id, created_at DESC);
CREATE INDEX deliverables_project_idx ON c2c.deliverables (org_id, project_id);
"""

PER_TABLE = r"""
CREATE TRIGGER trg_{t}_touch BEFORE UPDATE ON c2c.{t} FOR EACH ROW EXECUTE FUNCTION c2c.touch_updated_at();
ALTER TABLE c2c.{t} ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON c2c.{t} FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE, DELETE ON c2c.{t} TO c2c_app;
CREATE POLICY {t}_select ON c2c.{t} FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'business.read'));
CREATE POLICY {t}_insert ON c2c.{t} FOR INSERT TO c2c_app
  WITH CHECK (org_id = c2c.current_org_id() AND created_by = c2c.current_user_id()
              AND c2c.has_org_permission(org_id, 'business.write'));
CREATE POLICY {t}_update ON c2c.{t} FOR UPDATE TO c2c_app
  USING (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'business.write'))
  WITH CHECK (org_id = c2c.current_org_id());
CREATE POLICY {t}_delete ON c2c.{t} FOR DELETE TO c2c_app
  USING (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'business.delete'));
"""

# permission -> roles that receive it (mirrors core/permissions.py)
GRANTS = {
    "business.read": [
        "org_owner",
        "org_admin",
        "finance_manager",
        "department_manager",
        "standard_employee",
        "read_only_viewer",
    ],
    "business.write": ["org_owner", "org_admin", "finance_manager", "department_manager", "standard_employee"],
    "business.delete": ["org_owner", "org_admin", "department_manager"],
}
DESCRIPTIONS = {
    "business.read": "View clients, projects, service requests and deliverables",
    "business.write": "Create and edit clients, projects, service requests and deliverables",
    "business.delete": "Delete clients, projects, service requests and deliverables",
}


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(SQL)
    for t in TABLES:
        _exec(PER_TABLE.format(t=t))
    for key, roles in GRANTS.items():
        op.execute(
            f"INSERT INTO c2c.permissions (key, scope, description) VALUES ('{key}', 'organization', "
            f"'{DESCRIPTIONS[key]}')"
        )
        role_list = ", ".join(f"'{r}'" for r in roles)
        op.execute(
            "INSERT INTO c2c.role_permissions (role_id, permission_id) "
            f"SELECT r.id, p.id FROM c2c.roles r JOIN c2c.permissions p ON p.key = '{key}' "
            f"WHERE r.key IN ({role_list})"
        )


def downgrade() -> None:
    # Destructive: drops all business records. Requires a backup and explicit approval.
    for t in TABLES:
        op.execute(f"DROP TABLE IF EXISTS c2c.{t}")
    op.execute("DELETE FROM c2c.permissions WHERE key IN ('business.read', 'business.write', 'business.delete')")
