"""Searching company files: pieces of text, their meaning as numbers, and file versions (E7-3 to E7-5).

Revision ID: 0038_knowledge_search
Revises: 0037_faster_access_checks
Create Date: 2026-12-25

* ``knowledge_chunks``: each file's text cut into pieces of about 1,500 characters, with where each
  was found (page 3, sheet "Costs"). Every piece has an English word index (``words``, always there) and
  its meaning as 1,024 numbers (``embedding``, from one Cloudflare model, filled in when the free
  allowance allows; empty until then), kept at half precision (``halfvec``, 2 KB a piece instead of
  4 KB: the free database holds 500 MB for everyone). Search compares them at that precision.
  ``embedding_model`` says which model made it: numbers from different models cannot be compared,
  so search only compares numbers from the same model.
* ``knowledge_document_versions``: who replaced a file and when, with its size and fingerprint.
  Only the newest version's content is kept (free storage is 1 GB for everyone together).
* ``knowledge_documents`` gains ``version``. A new version is stored under ``<org>/<id>/v<n>`` so the
  old copy stays until the change is saved.

Who may do what, as for the files themselves (0030): a piece can be seen only by someone who can see
its file, so pieces of a manager-only file stay hidden from everyone else. Pieces are added and
removed by people who manage files. Anyone who can see a piece may fill in its missing numbers
(only ever from empty to filled), so a search can complete them.

Faster access rules: every rule here, and the existing rule for seeing files (0030), asks "may
this person read (or manage) files in this company?" for the current company, written as
``(SELECT c2c.has_org_permission(c2c.current_org_id(), ...))``, next to ``org_id =
c2c.current_org_id()``. PostgreSQL then works it out once per query instead of once per row; the
answer is the same, because the row must belong to the current company anyway. Searching 50,000
pieces was measured before and after (``tests/load/test_knowledge_speed.py``).

No similarity index yet: search first narrows to the pieces this person may see in this company,
then ranks all of them exactly. A shared index ranks first and filters after, which can drop
results; at up to 500 files a company the exact ranking takes milliseconds.

What applying it does (upgrade):

* ``CREATE EXTENSION vector`` in the schema ``extensions`` (Supabase's own place for it), if it is
  not there yet, and lets the app use that schema.
* ``ALTER TABLE c2c.knowledge_documents ADD COLUMN version``: every existing file gets version 1.
  Nothing else in a file's row changes.
* ``ALTER TABLE c2c.knowledge_documents DROP CONSTRAINT knowledge_documents_check``: the rule
  that a file is stored at ``<org>/<id>``. Replaced at once by
  ``knowledge_documents_storage_path_check``, which allows that path or ``<org>/<id>/v<n>``.
  Postgres checks every existing file against it; all of them pass, as they use the first form.
* ``GRANT UPDATE`` of a file's version, size, fingerprint, path and scan and text state, and
  ``GRANT DELETE`` on ``knowledge_document_parts`` with a policy for file managers: what
  replacing a file needs. Run only when someone replaces a file, never by the migration.
* ``INSERT INTO c2c.knowledge_document_versions``: one history row for each existing file
  (version 1, its size, fingerprint, who added it and when). No other data is written.
* New tables ``knowledge_chunks`` and ``knowledge_document_versions`` with their policies; both
  start empty apart from the history rows above.
* ``ALTER POLICY knowledge_documents_select``: changes the existing rule for who may see a file
  (0030) to the faster wording above. Only how it is written changes; who may see which file stays
  the same (``tests/test_knowledge_access_db.py``).
* No UPDATE or DELETE of existing rows.

Undo (downgrade): drops the tables ``knowledge_chunks`` and ``knowledge_document_versions``
(the search pieces and the version history are lost; pieces can be made again from the files'
text), drops the delete policy and the grants, puts back the earlier wording of
the rule for seeing files, puts back the old storage rule and drops the
column ``version``. It stops, changing nothing, if a file is by then stored under a ``/v<n>``
path. The vector extension stays, as other objects may use it.
"""

from alembic import op

revision = "0038_knowledge_search"
down_revision = "0037_faster_access_checks"
branch_labels = None
depends_on = None

SQL = r"""
CREATE SCHEMA IF NOT EXISTS extensions;
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions;
GRANT USAGE ON SCHEMA extensions TO c2c_app;

ALTER TABLE c2c.knowledge_documents ADD COLUMN version integer NOT NULL DEFAULT 1 CHECK (version >= 1);
ALTER TABLE c2c.knowledge_documents DROP CONSTRAINT knowledge_documents_check;
ALTER TABLE c2c.knowledge_documents ADD CONSTRAINT knowledge_documents_storage_path_check CHECK (
  storage_path = org_id::text || '/' || id::text
  OR storage_path = org_id::text || '/' || id::text || '/v' || version::text
);
GRANT UPDATE (version, size_bytes, sha256, storage_path, scan_status, text_status, text_cut)
  ON c2c.knowledge_documents TO c2c_app;
GRANT DELETE ON c2c.knowledge_document_parts TO c2c_app;
CREATE POLICY knowledge_parts_delete ON c2c.knowledge_document_parts FOR DELETE TO c2c_app
  USING (org_id = c2c.current_org_id() AND (SELECT c2c.has_org_permission(c2c.current_org_id(), 'knowledge.manage')));
-- Asked once per query, not once per row: see "Faster access rules" above.
ALTER POLICY knowledge_documents_select ON c2c.knowledge_documents
  USING (org_id = c2c.current_org_id()
         AND (SELECT c2c.has_org_permission(c2c.current_org_id(), 'knowledge.read'))
         AND (NOT restricted OR (SELECT c2c.has_org_permission(c2c.current_org_id(), 'knowledge.manage'))));

CREATE TABLE c2c.knowledge_document_versions (
  document_id uuid NOT NULL,
  org_id      uuid NOT NULL,
  version     integer NOT NULL CHECK (version >= 1),
  size_bytes  bigint NOT NULL CHECK (size_bytes > 0),
  sha256      text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
  created_by  uuid NOT NULL REFERENCES c2c.users(id),
  created_at  timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (document_id, version),
  FOREIGN KEY (document_id, org_id) REFERENCES c2c.knowledge_documents (id, org_id) ON DELETE CASCADE
);
-- Files added before versions existed start their history here.
INSERT INTO c2c.knowledge_document_versions (document_id, org_id, version, size_bytes, sha256, created_by, created_at)
  SELECT id, org_id, 1, size_bytes, sha256, created_by, created_at FROM c2c.knowledge_documents;

CREATE TABLE c2c.knowledge_chunks (
  id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  document_id     uuid NOT NULL,
  org_id          uuid NOT NULL,
  position        integer NOT NULL CHECK (position >= 0),
  label           text NOT NULL DEFAULT '' CHECK (char_length(label) <= 120),
  content         text NOT NULL CHECK (char_length(content) BETWEEN 1 AND 4000),
  words           tsvector GENERATED ALWAYS AS (to_tsvector('english', label || ' ' || content)) STORED,
  embedding       extensions.halfvec(1024),
  embedding_model text CHECK (char_length(embedding_model) <= 100),
  UNIQUE (document_id, position),
  CHECK ((embedding IS NULL) = (embedding_model IS NULL)),
  FOREIGN KEY (document_id, org_id) REFERENCES c2c.knowledge_documents (id, org_id) ON DELETE CASCADE
);
CREATE INDEX knowledge_chunks_org_idx ON c2c.knowledge_chunks (org_id, document_id);
CREATE INDEX knowledge_chunks_words_idx ON c2c.knowledge_chunks USING gin (words);
CREATE INDEX knowledge_chunks_unfilled_idx ON c2c.knowledge_chunks (org_id, id) WHERE embedding IS NULL;

ALTER TABLE c2c.knowledge_document_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE c2c.knowledge_chunks ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON c2c.knowledge_document_versions, c2c.knowledge_chunks FROM PUBLIC;
GRANT SELECT, INSERT ON c2c.knowledge_document_versions TO c2c_app;
GRANT SELECT, INSERT, DELETE ON c2c.knowledge_chunks TO c2c_app;
GRANT UPDATE (embedding, embedding_model) ON c2c.knowledge_chunks TO c2c_app;

-- The subqueries run under the file policies (0030), so nothing here is wider open than its file.
CREATE POLICY knowledge_versions_select ON c2c.knowledge_document_versions FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id()
         AND EXISTS (SELECT 1 FROM c2c.knowledge_documents d WHERE d.id = document_id));
CREATE POLICY knowledge_versions_insert ON c2c.knowledge_document_versions FOR INSERT TO c2c_app
  WITH CHECK (org_id = c2c.current_org_id() AND created_by = c2c.current_user_id()
              AND (SELECT c2c.has_org_permission(c2c.current_org_id(), 'knowledge.manage'))
              AND EXISTS (SELECT 1 FROM c2c.knowledge_documents d WHERE d.id = document_id));

CREATE POLICY knowledge_chunks_select ON c2c.knowledge_chunks FOR SELECT TO c2c_app
  USING (org_id = c2c.current_org_id()
         AND EXISTS (SELECT 1 FROM c2c.knowledge_documents d WHERE d.id = document_id));
CREATE POLICY knowledge_chunks_insert ON c2c.knowledge_chunks FOR INSERT TO c2c_app
  WITH CHECK (org_id = c2c.current_org_id() AND (SELECT c2c.has_org_permission(c2c.current_org_id(), 'knowledge.manage'))
              AND EXISTS (SELECT 1 FROM c2c.knowledge_documents d WHERE d.id = document_id));
CREATE POLICY knowledge_chunks_delete ON c2c.knowledge_chunks FOR DELETE TO c2c_app
  USING (org_id = c2c.current_org_id() AND (SELECT c2c.has_org_permission(c2c.current_org_id(), 'knowledge.manage')));
-- Filling in missing numbers only: a filled piece cannot be changed this way.
CREATE POLICY knowledge_chunks_fill ON c2c.knowledge_chunks FOR UPDATE TO c2c_app
  USING (embedding IS NULL AND org_id = c2c.current_org_id()
         AND EXISTS (SELECT 1 FROM c2c.knowledge_documents d WHERE d.id = document_id))
  WITH CHECK (org_id = c2c.current_org_id());
"""


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(SQL)


def downgrade() -> None:
    # Forgets file versions' history and the search pieces (they can be made again from the text).
    # The vector extension stays: other database objects may use it.
    _exec(
        """
        DROP TABLE IF EXISTS c2c.knowledge_chunks, c2c.knowledge_document_versions;
        DROP POLICY IF EXISTS knowledge_parts_delete ON c2c.knowledge_document_parts;
        ALTER POLICY knowledge_documents_select ON c2c.knowledge_documents
          USING (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'knowledge.read')
                 AND (NOT restricted OR c2c.has_org_permission(org_id, 'knowledge.manage')));
        REVOKE DELETE ON c2c.knowledge_document_parts FROM c2c_app;
        REVOKE UPDATE (version, size_bytes, sha256, storage_path, scan_status, text_status, text_cut)
          ON c2c.knowledge_documents FROM c2c_app;
        ALTER TABLE c2c.knowledge_documents DROP CONSTRAINT knowledge_documents_storage_path_check;
        ALTER TABLE c2c.knowledge_documents ADD CONSTRAINT knowledge_documents_check
          CHECK (storage_path = org_id::text || '/' || id::text);
        ALTER TABLE c2c.knowledge_documents DROP COLUMN version;
        """
    )
