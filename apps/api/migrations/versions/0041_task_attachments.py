"""Files attached to a request for the AI team (backlog E6-2).

Revision ID: 0041_task_attachments
Revises: 0040_files_pictures
Create Date: 2026-12-26

A person may attach up to 5 of the company's files (from the Files page) to a request. The AI
team is given their text. Files are added, scanned and checked on the Files page as before: an
attachment only points to one of them.

What applying it does (upgrade):

* ``CREATE TABLE c2c.task_attachments``: one row per attached file (request, company, file and its
  place in the list, 1 to 5). Deleting the file removes the row (``ON DELETE CASCADE``); requests
  are never deleted.
* Row Level Security, with the rules written as in migration 0037 (the permission is asked once per
  query):

  * see an attachment: only on your own request, and only while you may see the file itself (a
    file made managers-only since is left out for someone who is not a manager);
  * add one: only to your own request that has not started yet (``queued``), with a file you may
    see, in the same company;
  * no changing and no removing through the app (no UPDATE or DELETE grant).

* ``GRANT SELECT, INSERT`` on the new table to ``c2c_app``.
* No existing table, column, rule or row is changed. No DROP, DELETE, UPDATE or TRUNCATE.

Undo (downgrade): ``DROP TABLE c2c.task_attachments``, which removes which files were attached to
which request. The files and the requests themselves stay.
"""

from alembic import op

revision = "0041_task_attachments"
down_revision = "0040_files_pictures"
branch_labels = None
depends_on = None

SQL = """
CREATE TABLE c2c.task_attachments (
  task_id      uuid NOT NULL REFERENCES c2c.tasks (id) ON DELETE CASCADE,
  org_id       uuid NOT NULL REFERENCES c2c.organizations (id),
  document_id  uuid NOT NULL,
  position     smallint NOT NULL CHECK (position BETWEEN 1 AND 5),
  created_at   timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (task_id, document_id),
  UNIQUE (task_id, position),
  FOREIGN KEY (document_id, org_id) REFERENCES c2c.knowledge_documents (id, org_id) ON DELETE CASCADE
);
CREATE INDEX task_attachments_document_idx ON c2c.task_attachments (document_id);

ALTER TABLE c2c.task_attachments ENABLE ROW LEVEL SECURITY;
ALTER TABLE c2c.task_attachments FORCE ROW LEVEL SECURITY;
GRANT SELECT, INSERT ON c2c.task_attachments TO c2c_app;

-- The task and file rules (tasks_select, knowledge_documents_select) apply inside both EXISTS.
CREATE POLICY task_attachments_select ON c2c.task_attachments FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id()
         AND EXISTS (SELECT 1 FROM c2c.tasks t WHERE t.id = task_attachments.task_id)
         AND EXISTS (SELECT 1 FROM c2c.knowledge_documents d WHERE d.id = task_attachments.document_id));
CREATE POLICY task_attachments_insert ON c2c.task_attachments FOR INSERT TO c2c_app
  WITH CHECK (org_id = c2c.current_org_id()
              AND (SELECT c2c.has_org_permission(c2c.current_org_id(), 'tasks.create'))
              AND EXISTS (SELECT 1 FROM c2c.tasks t WHERE t.id = task_attachments.task_id
                            AND t.org_id = task_attachments.org_id AND t.status = 'queued'
                            AND t.created_by = c2c.current_user_id())
              AND EXISTS (SELECT 1 FROM c2c.knowledge_documents d WHERE d.id = task_attachments.document_id
                            AND d.org_id = task_attachments.org_id));
"""

DOWN = "DROP TABLE c2c.task_attachments;"


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(SQL)


def downgrade() -> None:
    _exec(DOWN)
