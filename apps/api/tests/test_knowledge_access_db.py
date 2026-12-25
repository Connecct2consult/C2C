"""The faster wording of the file access rules (migration 0037) lets everyone see, add and remove
exactly what the earlier wording did, manager-only files included."""

import re

import pytest

pytestmark = pytest.mark.db

TABLES = ("knowledge_documents", "knowledge_document_parts", "knowledge_document_versions", "knowledge_chunks")
PEOPLE = {
    "owner": "kacc-0-owner",
    "manager": "kacc-0-manager",
    "employee": "kacc-0-employee",
    "viewer": "kacc-0-viewer",
    "suspended owner": "kacc-0-suspended",
    "owner of another company": "kacc-1-owner",
    "staff": "kacc-staff",
    "stranger": "nobody",
}
# The rules migration 0037 words for the current company, and their wording before that.
REWORDED = (
    "knowledge_documents_select",
    "knowledge_parts_delete",
    "knowledge_versions_insert",
    "knowledge_chunks_insert",
    "knowledge_chunks_delete",
)
EARLIER = r"""
ALTER POLICY knowledge_documents_select ON c2c.knowledge_documents
  USING (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'knowledge.read')
         AND (NOT restricted OR c2c.has_org_permission(org_id, 'knowledge.manage')));
ALTER POLICY knowledge_parts_delete ON c2c.knowledge_document_parts
  USING (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'knowledge.manage'));
ALTER POLICY knowledge_versions_insert ON c2c.knowledge_document_versions
  WITH CHECK (org_id = c2c.current_org_id() AND created_by = c2c.current_user_id()
              AND c2c.has_org_permission(org_id, 'knowledge.manage')
              AND EXISTS (SELECT 1 FROM c2c.knowledge_documents d WHERE d.id = document_id));
ALTER POLICY knowledge_chunks_insert ON c2c.knowledge_chunks
  WITH CHECK (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'knowledge.manage')
              AND EXISTS (SELECT 1 FROM c2c.knowledge_documents d WHERE d.id = document_id));
ALTER POLICY knowledge_chunks_delete ON c2c.knowledge_chunks
  USING (org_id = c2c.current_org_id() AND c2c.has_org_permission(org_id, 'knowledge.manage'));
"""

SEED = [
    "INSERT INTO c2c.users (id, email) SELECT md5(k)::uuid, k || '@example.com' FROM unnest($1::text[]) k",
    "INSERT INTO c2c.organizations (id, name, slug, created_by)"
    " SELECT md5('kacc-org-' || o)::uuid, 'Access ' || o, 'kacc-' || o, md5('kacc-' || o || '-owner')::uuid"
    " FROM generate_series(0, 1) o",
    "INSERT INTO c2c.organization_members (id, org_id, user_id, role_id, status)"
    " SELECT md5('kacc-m-' || o || r.who)::uuid, md5('kacc-org-' || o)::uuid, md5('kacc-' || o || '-' || r.who)::uuid,"
    " (SELECT id FROM c2c.roles WHERE key = r.role), CASE WHEN r.who = 'suspended' THEN 'suspended' ELSE 'active' END"
    " FROM generate_series(0, 1) o, (VALUES ('owner', 'org_owner'), ('manager', 'department_manager'),"
    " ('employee', 'standard_employee'), ('viewer', 'read_only_viewer'), ('suspended', 'org_owner')) r(who, role)",
    "INSERT INTO c2c.platform_role_assignments (user_id, role_id)"
    " SELECT md5('kacc-staff')::uuid, id FROM c2c.roles WHERE key = 'platform_owner'",
    # Company 0 gave support access: staff still see no files, as files have no support rule.
    "INSERT INTO c2c.support_grants (org_id, reason, created_at, expires_at)"
    " VALUES (md5('kacc-org-0')::uuid, 'Please help', now(), now() + interval '1 hour')",
    "INSERT INTO c2c.knowledge_documents (id, org_id, name, kind, size_bytes, sha256, storage_path, restricted,"
    " scan_status, text_status, created_by)"
    " SELECT md5('kacc-doc-' || o || '-' || f)::uuid, md5('kacc-org-' || o)::uuid, 'File ' || f || '.txt', 'txt', 10,"
    " md5(o || '-' || f) || md5(f::text),"
    " md5('kacc-org-' || o)::uuid::text || '/' || md5('kacc-doc-' || o || '-' || f)::uuid::text,"
    " f % 3 = 0, 'not_scanned', 'ready', md5('kacc-' || o || '-owner')::uuid"
    " FROM generate_series(0, 1) o, generate_series(1, 6) f",
    "INSERT INTO c2c.knowledge_document_versions (document_id, org_id, version, size_bytes, sha256, created_by)"
    " SELECT id, org_id, 1, 10, sha256, created_by FROM c2c.knowledge_documents WHERE name LIKE 'File %'",
    "INSERT INTO c2c.knowledge_document_parts (document_id, org_id, position, label, content)"
    " SELECT id, org_id, p, 'Page ' || p, 'Text ' || p || ' of ' || name"
    " FROM c2c.knowledge_documents, generate_series(0, 2) p WHERE name LIKE 'File %'",
    "INSERT INTO c2c.knowledge_chunks (document_id, org_id, position, label, content)"
    " SELECT id, org_id, p, 'Page ' || p, 'Piece ' || p || ' of ' || name"
    " FROM c2c.knowledge_documents, generate_series(0, 2) p WHERE name LIKE 'File %'",
]


async def _attempt(conn, sql: str, *args: object) -> str:  # type: ignore[no-untyped-def]
    """What a change does for this person, undone afterwards: refused, or how many rows."""
    change = conn.transaction()
    await change.start()
    try:
        return str(await conn.execute(sql, *args))
    except Exception as exc:  # noqa: BLE001 - the kind of refusal is what is compared
        return type(exc).__name__
    finally:
        await change.rollback()


async def _seen(conn) -> dict[tuple[str, str, str], object]:  # type: ignore[no-untyped-def]
    """What each person can read, add and remove, in company 0, in company 1 and in no company."""
    seen: dict[tuple[str, str, str], object] = {}
    await conn.execute("SET LOCAL ROLE c2c_app")
    for person, key in PEOPLE.items():
        for org in ("kacc-org-0", "kacc-org-1", ""):
            await conn.execute(
                "SELECT set_config('app.current_user_id', md5($1)::uuid::text, true),"
                " set_config('app.current_org_id', CASE WHEN $2 = '' THEN '' ELSE md5($2)::uuid::text END, true)",
                key,
                org,
            )
            for table in TABLES:
                row = await conn.fetchrow(
                    f"SELECT count(*) AS n, md5(string_agg(t::text, ',' ORDER BY t::text)) AS rows FROM c2c.{table} t"  # noqa: S608 - fixed names
                )
                seen[person, org, table] = (row["n"], row["rows"])
            for f in (1, 3):  # an open file and a managers-only one, of company 0
                doc = f"kacc-doc-0-{f}"
                for label, sql, args in (
                    ("delete pieces", "DELETE FROM c2c.knowledge_chunks WHERE document_id = md5($1)::uuid", (doc,)),
                    (
                        "delete parts",
                        "DELETE FROM c2c.knowledge_document_parts WHERE document_id = md5($1)::uuid",
                        (doc,),
                    ),
                    (
                        "add piece",
                        "INSERT INTO c2c.knowledge_chunks (document_id, org_id, position, content)"
                        " VALUES (md5($1)::uuid, md5('kacc-org-0')::uuid, 9, 'new')",
                        (doc,),
                    ),
                    (
                        "add version",
                        "INSERT INTO c2c.knowledge_document_versions (document_id, org_id, version, size_bytes,"
                        " sha256, created_by) VALUES (md5($1)::uuid, md5('kacc-org-0')::uuid, 2, 10, repeat('a', 64),"
                        " md5($2)::uuid)",
                        (doc, key),
                    ),
                ):
                    seen[person, org, f"{label} {f}"] = await _attempt(conn, sql, *args)
    await conn.execute("RESET ROLE")
    return seen


async def test_everyone_sees_the_same_as_before(admin_conn) -> None:  # type: ignore[no-untyped-def]
    change = admin_conn.transaction()
    await change.start()
    try:
        await admin_conn.execute("SET LOCAL session_replication_role = replica")
        await admin_conn.execute(SEED[0], [k for k in PEOPLE.values() if k != "nobody"])
        for sql in SEED[1:]:
            await admin_conn.execute(sql)
        await admin_conn.execute("SET LOCAL session_replication_role = origin")
        new = await _seen(admin_conn)
        await admin_conn.execute(EARLIER)
        old = await _seen(admin_conn)
    finally:
        await change.rollback()
    assert new == old
    # The comparison means something: managers see all 6 files, the others only the 4 open ones.
    for person, files in (("owner", 6), ("manager", 6), ("employee", 4), ("viewer", 4)):
        for table, each in (("knowledge_documents", 1), ("knowledge_chunks", 3), ("knowledge_document_versions", 1)):
            assert new[person, "kacc-org-0", table][0] == files * each, (person, table)  # type: ignore[index]
    assert new["owner", "kacc-org-0", "delete pieces 3"] == "DELETE 3"
    assert new["owner", "kacc-org-0", "add piece 3"] == "INSERT 0 1"
    assert new["employee", "kacc-org-0", "delete pieces 1"] == "DELETE 0"
    assert new["employee", "kacc-org-0", "add piece 1"] == "InsufficientPrivilegeError"
    nothing = [("suspended owner", "kacc-org-0"), ("owner of another company", "kacc-org-0"), ("owner", "kacc-org-1")]
    nothing += [("owner", ""), ("staff", "kacc-org-0"), ("stranger", "kacc-org-0")]
    for person, org in nothing:
        assert all(new[person, org, t][0] == 0 for t in TABLES), (person, org)  # type: ignore[index]


async def test_the_question_is_asked_once(admin_conn) -> None:  # type: ignore[no-untyped-def]
    """These rules ask for the current company once, not for each row's company."""
    rules = await admin_conn.fetch(
        "SELECT policyname, coalesce(qual, '') || coalesce(with_check, '') AS rule FROM pg_policies"
        " WHERE schemaname = 'c2c' AND policyname = ANY($1::text[])",
        list(REWORDED),
    )
    assert len(rules) == len(REWORDED)
    for rule in rules:
        assert "has_org_permission(org_id" not in rule["rule"], rule["policyname"]
        assert re.search(r"has_org_permission\((c2c\.)?current_org_id\(\)", rule["rule"]), rule["policyname"]
