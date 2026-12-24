"""Company files, first part of the knowledge hub (backlog E7-1, E7-2; spec Parts 11 and 15).

Revision ID: 0030_files
Revises: 0029_credit_reconciliation
Create Date: 2026-12-24

* ``knowledge_documents``: one row per uploaded file. The file itself is in private storage under
  ``storage_path`` (ids only, never the file's name) and is handed out only by the API.
* ``knowledge_document_parts``: the text read from the file, in order, with where it was found
  (page 3, sheet "Costs"), so an answer can later name its source.

Who may do what, enforced here and again in the API:
* see files: members with ``knowledge.read``; a ``restricted`` file only with ``knowledge.manage``.
  The text follows its file: whoever cannot see the file cannot see its text.
* add, move, restrict and delete: members with ``knowledge.manage``.

``scan_status`` says honestly whether a virus scanner looked at the file. Infected files are never
saved, so there is no such value. Purely additive.
"""

from alembic import op

revision = "0030_files"
down_revision = "0029_credit_reconciliation"
branch_labels = None
depends_on = None

SQL = r"""
CREATE TABLE c2c.knowledge_documents (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id       uuid NOT NULL REFERENCES c2c.organizations(id),
  name         text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 150),
  folder       text NOT NULL DEFAULT '' CHECK (char_length(folder) <= 80),
  kind         text NOT NULL CHECK (kind IN ('pdf', 'docx', 'xlsx', 'csv', 'txt')),
  size_bytes   bigint NOT NULL CHECK (size_bytes > 0),
  sha256       text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
  storage_path text NOT NULL UNIQUE,
  restricted   boolean NOT NULL DEFAULT false,
  scan_status  text NOT NULL CHECK (scan_status IN ('clean', 'not_scanned')),
  text_status  text NOT NULL CHECK (text_status IN ('ready', 'empty', 'failed')),
  text_cut     boolean NOT NULL DEFAULT false,
  created_by   uuid NOT NULL REFERENCES c2c.users(id),
  created_at   timestamptz NOT NULL DEFAULT now(),
  UNIQUE (id, org_id),
  CHECK (storage_path = org_id::text || '/' || id::text)
);
CREATE UNIQUE INDEX knowledge_documents_name_idx ON c2c.knowledge_documents (org_id, lower(folder), lower(name));
CREATE INDEX knowledge_documents_org_idx ON c2c.knowledge_documents (org_id, created_at DESC);

CREATE TABLE c2c.knowledge_document_parts (
  document_id uuid NOT NULL,
  org_id      uuid NOT NULL,
  position    integer NOT NULL CHECK (position >= 0),
  label       text NOT NULL DEFAULT '' CHECK (char_length(label) <= 120),
  content     text NOT NULL,
  PRIMARY KEY (document_id, position),
  FOREIGN KEY (document_id, org_id) REFERENCES c2c.knowledge_documents (id, org_id) ON DELETE CASCADE
);

ALTER TABLE c2c.knowledge_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE c2c.knowledge_document_parts ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON c2c.knowledge_documents, c2c.knowledge_document_parts FROM PUBLIC;
GRANT SELECT, INSERT, DELETE ON c2c.knowledge_documents TO c2c_app;
GRANT UPDATE (folder, restricted) ON c2c.knowledge_documents TO c2c_app;
GRANT SELECT, INSERT ON c2c.knowledge_document_parts TO c2c_app;

CREATE POLICY knowledge_documents_select ON c2c.knowledge_documents FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'knowledge.read')
         AND (NOT restricted OR c2c.has_org_permission(org_id, 'knowledge.manage')));
CREATE POLICY knowledge_documents_insert ON c2c.knowledge_documents FOR INSERT TO c2c_app
  WITH CHECK (org_id = c2c.current_org_id() AND created_by = c2c.current_user_id()
              AND c2c.has_org_permission(org_id, 'knowledge.manage'));
CREATE POLICY knowledge_documents_update ON c2c.knowledge_documents FOR UPDATE TO c2c_app
  USING (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'knowledge.manage'))
  WITH CHECK (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'knowledge.manage'));
CREATE POLICY knowledge_documents_delete ON c2c.knowledge_documents FOR DELETE TO c2c_app
  USING (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'knowledge.manage'));

-- The subquery runs under the policies above, so the text can never be wider open than its file.
CREATE POLICY knowledge_parts_select ON c2c.knowledge_document_parts FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id()
         AND EXISTS (SELECT 1 FROM c2c.knowledge_documents d WHERE d.id = document_id));
CREATE POLICY knowledge_parts_insert ON c2c.knowledge_document_parts FOR INSERT TO c2c_app
  WITH CHECK (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'knowledge.manage')
              AND EXISTS (SELECT 1 FROM c2c.knowledge_documents d WHERE d.id = document_id));
"""


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(SQL)


def downgrade() -> None:
    # Destructive: forgets every uploaded file (the stored objects stay behind). Requires a backup
    # and explicit approval.
    _exec("DROP TABLE IF EXISTS c2c.knowledge_document_parts, c2c.knowledge_documents;")
