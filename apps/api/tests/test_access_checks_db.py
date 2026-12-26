"""The faster access rules (migration 0037) let everyone see exactly what the earlier ones did."""

import importlib.util
from pathlib import Path

import pytest

from tests.load.test_speed import seed_sql

pytestmark = pytest.mark.db

TABLES = (
    "clients", "projects", "service_requests", "deliverables", "business_reports", "approval_requests",
    "audit_logs", "credit_transactions", "tasks", "task_steps", "task_events", "usage_records",
    "sales_leads", "sales_activities",
)  # fmt: skip
PEOPLE = {
    "owner": "user-0-1",
    "employee": "user-0-2",
    "viewer": "user-0-3",
    "suspended member": "user-0-4",
    "owner of another company": "user-1-1",
    "staff": "user-2-1",
    "stranger": "nobody",
}


def _old_rules() -> str:
    path = Path(__file__).parents[1] / "migrations" / "versions" / "0037_faster_access_checks.py"
    spec = importlib.util.spec_from_file_location("faster_access_checks", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return str(module.DOWN)


async def _seen(conn) -> dict[tuple[str, str, str], tuple[int, str | None]]:  # type: ignore[no-untyped-def]
    """What each person can read of each table, in company 0, in company 1 and in no company."""
    seen = {}
    await conn.execute("SET LOCAL ROLE c2c_app")
    for person, key in PEOPLE.items():
        for org in ("org-0", "org-1", ""):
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
    await conn.execute("RESET ROLE")
    return seen


async def test_everyone_sees_the_same_as_before(admin_conn) -> None:  # type: ignore[no-untyped-def]
    change = admin_conn.transaction()
    await change.start()
    try:
        await admin_conn.execute("SET LOCAL session_replication_role = replica")
        for sql in seed_sql(3, shrink=100):
            await admin_conn.execute(sql)
        await admin_conn.execute(
            """
            UPDATE c2c.organization_members SET role_id = (SELECT id FROM c2c.roles WHERE key = 'read_only_viewer')
             WHERE user_id = md5('user-0-3')::uuid;
            UPDATE c2c.organization_members SET status = 'suspended' WHERE user_id = md5('user-0-4')::uuid;
            INSERT INTO c2c.platform_role_assignments (user_id, role_id)
              SELECT md5('user-2-1')::uuid, id FROM c2c.roles WHERE key = 'platform_owner';
            INSERT INTO c2c.business_reports (org_id, title, period_start, period_end, content, created_by)
              SELECT id, 'Report', current_date - 30, current_date, '{}', created_by FROM c2c.organizations;
            INSERT INTO c2c.sales_activities (lead_id, kind, summary)
              SELECT id, 'note', 'Talked' FROM c2c.sales_leads;
            """
        )
        # Company 0 gave support access; company 1's has run out.
        await admin_conn.execute(
            "INSERT INTO c2c.support_grants (org_id, reason, created_at, expires_at) VALUES"
            " (md5('org-0')::uuid, 'Please help', now(), now() + interval '1 hour'),"
            " (md5('org-1')::uuid, 'Please help', now() - interval '2 hours', now() - interval '1 hour')"
        )
        new = await _seen(admin_conn)
        await admin_conn.execute(_old_rules())
        old = await _seen(admin_conn)
    finally:
        await change.rollback()
    assert new == old
    # The comparison means something: these see a lot, and these see nothing.
    assert all(new["owner", "org-0", t][0] > 0 for t in TABLES if not t.startswith("sales_"))
    assert new["employee", "org-0", "clients"][0] > 0 and new["employee", "org-0", "tasks"][0] == 0
    assert new["staff", "org-0", "clients"][0] > 0 and new["staff", "org-1", "clients"][0] == 0
    assert new["staff", "", "sales_leads"][0] > 0 and new["owner", "org-0", "sales_leads"][0] == 0
    for person, org in (("suspended member", "org-0"), ("owner of another company", "org-0"), ("owner", "org-1"),
                        ("owner", ""), ("stranger", "org-0")):  # fmt: skip
        assert all(new[person, org, t][0] == 0 for t in TABLES), (person, org)


async def test_the_question_is_asked_once(admin_conn) -> None:  # type: ignore[no-untyped-def]
    """In a long list, the rule is worked out before reading the rows, not again for each one."""
    for table in ("clients", "projects", "service_requests", "deliverables", "tasks", "approval_requests",
                  "audit_logs", "credit_transactions", "usage_records"):  # fmt: skip
        rules = await admin_conn.fetch(
            "SELECT policyname, qual FROM pg_policies WHERE schemaname = 'c2c' AND tablename = $1 AND cmd = 'SELECT'",
            table,
        )
        assert rules
        for rule in rules:
            assert "(org_id, " not in rule["qual"] and "has_support_access(org_id)" not in rule["qual"], (
                f"{table}.{rule['policyname']} asks for every row: use (SELECT c2c.has_...(c2c.current_org_id(), ...))"
            )
