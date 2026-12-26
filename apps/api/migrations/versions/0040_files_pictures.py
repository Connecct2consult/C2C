"""Company files may also be pictures: PNG and JPG (backlog E7-7).

Their text is read by text recognition when they are added (``modules/files/extract.py``), the
same way scanned PDF pages are; this migration only lets the database keep them.

What applying it does (upgrade):

* ``ALTER TABLE c2c.knowledge_documents DROP CONSTRAINT knowledge_documents_kind_check``: the
  rule that a file is a pdf, docx, xlsx, csv or txt. Replaced at once, in the same transaction, by
  a rule with the same name that also allows ``png`` and ``jpg``.
* No row is changed, no data is removed, no table is dropped.

Undo (downgrade): puts the old rule back. If pictures have been added since, the database refuses
the downgrade with an error and nothing changes; delete the pictures first (nothing deletes them
here).
"""

from alembic import op

revision = "0040_files_pictures"
down_revision = "0039_agents_read_files"
branch_labels = None
depends_on = None

UP = r"""
ALTER TABLE c2c.knowledge_documents DROP CONSTRAINT knowledge_documents_kind_check;
ALTER TABLE c2c.knowledge_documents ADD CONSTRAINT knowledge_documents_kind_check
  CHECK (kind IN ('pdf', 'docx', 'xlsx', 'csv', 'txt', 'png', 'jpg'));
"""

DOWN = r"""
ALTER TABLE c2c.knowledge_documents DROP CONSTRAINT knowledge_documents_kind_check;
ALTER TABLE c2c.knowledge_documents ADD CONSTRAINT knowledge_documents_kind_check
  CHECK (kind IN ('pdf', 'docx', 'xlsx', 'csv', 'txt'));
"""


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(UP)


def downgrade() -> None:
    _exec(DOWN)
