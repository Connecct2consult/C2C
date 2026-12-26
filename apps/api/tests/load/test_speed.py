# ruff: noqa: S608, E501 - the SQL is built from fixed text in this file only
"""Speed check with a lot of made-up data (E13-1). Not part of the normal tests: it is slow to set up.

    C2C_LOAD=1 uv run pytest tests/load -s

Fills a throwaway database with COMPANIES companies of ordinary size and one very large one, then
asks every page's data as a member of the large company, and as C2C staff. Prints the usual and the
worst time of each, and fails if a usual time is over LIMIT_MS. Times are for the API and the
database on one computer: no internet, no sign-in service, no AI. They show what grows with data,
not what a visitor waits on the free server.
"""

import asyncio
import os
import statistics
import time
import uuid

import pytest

from tests.conftest import TestUser

pytestmark = [
    pytest.mark.db,
    pytest.mark.skipif(not os.environ.get("C2C_LOAD"), reason="set C2C_LOAD=1 to run the speed check"),
]

COMPANIES = int(os.environ.get("C2C_LOAD_COMPANIES", "1000"))
ROUNDS = 7
LIMIT_MS = 200
# Known and accepted for now: the staff company list sends every company at once (no pages yet).
ALLOWED_MS = {"/v1/platform/orgs": 500}
AT_ONCE = 20

_ID = "md5('{0}-' || o || '-' || n)::uuid"
_AGO = "now() - random() * interval '180 days'"
ORG = "md5('org-' || o)::uuid"
WHO = "md5('user-' || o || '-1')::uuid"


def seed_sql(companies: int, shrink: int = 1) -> list[str]:
    """Statements that add company 0 (the large one) and `companies` ordinary ones. `shrink` divides
    the numbers of rows. Run them with session_replication_role = replica: without triggers."""

    def rows(big: int, small: int) -> str:
        return (
            f"generate_series(0, {companies}) AS o CROSS JOIN LATERAL "
            f"generate_series(1, greatest(4, CASE WHEN o = 0 THEN {big} ELSE {small} END / {shrink})) AS n"
        )

    return [
        f"INSERT INTO c2c.users (id, email) SELECT {_ID.format('user')}, 'load-' || o || '-' || n || '@example.com'"
        f" FROM {rows(50, 3)}",
        f"INSERT INTO c2c.organizations (id, name, slug, created_by, created_at) SELECT {ORG}, 'Load company ' || o,"
        f" 'load-' || o, {WHO}, {_AGO} FROM generate_series(0, {companies}) AS o",
        "INSERT INTO c2c.organization_members (id, org_id, user_id, role_id, status)"
        f" SELECT {_ID.format('member')}, {ORG}, {_ID.format('user')}, (SELECT id FROM c2c.roles WHERE key ="
        f" CASE WHEN n = 1 THEN 'org_owner' ELSE 'standard_employee' END), 'active' FROM {rows(50, 3)}",
        "INSERT INTO c2c.clients (id, org_id, name, email, status, created_by, created_at)"
        f" SELECT {_ID.format('client')}, {ORG}, 'Client ' || n || ' ' || md5(n::text), 'c' || n || '@example.com',"
        f" (ARRAY['lead','active','inactive'])[1 + n % 3], {WHO}, {_AGO} FROM {rows(5000, 20)}",
        "INSERT INTO c2c.projects (id, org_id, client_id, name, status, due_date, created_by, created_at, completed_at)"
        f" SELECT {_ID.format('project')}, {ORG}, {_ID.format('client')}, 'Project ' || n || ' ' || md5(n::text),"
        " (ARRAY['planned','active','on_hold','completed','cancelled'])[1 + n % 5], current_date - 90 + n % 180,"
        f" {WHO}, {_AGO}, CASE WHEN n % 5 = 3 THEN now() - (n % 90 || ' days')::interval END FROM {rows(2000, 10)}",
        "INSERT INTO c2c.service_requests (id, org_id, project_id, title, status, priority, created_by, created_at)"
        f" SELECT {_ID.format('request')}, {ORG}, md5('project-' || o || '-' || 1 + n % 10)::uuid,"
        " 'Request ' || n || ' ' || md5(n::text),"
        " (ARRAY['submitted','in_review','in_progress','completed','closed'])[1 + n % 5],"
        f" (ARRAY['low','normal','high','urgent'])[1 + n % 4], {WHO}, {_AGO} FROM {rows(3000, 10)}",
        "INSERT INTO c2c.deliverables (id, org_id, project_id, title, status, due_date, created_by, created_at)"
        f" SELECT {_ID.format('deliverable')}, {ORG}, md5('project-' || o || '-' || 1 + n % 10)::uuid,"
        " 'Deliverable ' || n || ' ' || md5(n::text),"
        " (ARRAY['not_started','in_progress','delivered','accepted'])[1 + n % 4], current_date - 90 + n % 180,"
        f" {WHO}, {_AGO} FROM {rows(10000, 20)}",
        "INSERT INTO c2c.tasks (id, org_id, created_by, title, request, status, result, units, credits, created_at,"
        " started_at, finished_at)"
        f" SELECT {_ID.format('task')}, {ORG}, {WHO}, 'Task ' || n, 'Please look at number ' || n,"
        " CASE WHEN n % 10 = 0 THEN 'failed' ELSE 'completed' END, repeat('An answer. ', 200), 90, 0.4, at, at,"
        f" at + interval '1 minute' FROM (SELECT o, n, {_AGO} AS at FROM {rows(3000, 30)}) AS x",
        "INSERT INTO c2c.task_steps (id, task_id, org_id, position, kind, agent_key, instruction, status, output, model,"
        " units, prompt_version)"
        " SELECT md5(id || '-' || p)::uuid, id, org_id, p, (ARRAY['plan','specialist','consolidate'])[p + 1],"
        " (ARRAY['executive','finance','executive'])[p + 1], 'Do this', 'completed', repeat('Work. ', 200), 'load-model',"
        " 30, 1 FROM c2c.tasks CROSS JOIN generate_series(0, 2) AS p",
        "INSERT INTO c2c.usage_records (org_id, task_id, step_id, agent_key, purpose, provider, model, outcome,"
        " input_tokens, output_tokens, units, credits, latency_ms, created_at)"
        " SELECT s.org_id, s.task_id, s.id, s.agent_key, s.kind, 'fake', 'load-model', 'ok', 900, 400, 30, 0.13, 4000,"
        " t.created_at FROM c2c.task_steps s JOIN c2c.tasks t ON t.id = s.task_id",
        "INSERT INTO c2c.task_events (task_id, org_id, at, type, message)"
        " SELECT id, org_id, created_at, 'step.completed', 'Step ' || p FROM c2c.tasks CROSS JOIN generate_series(1, 6) p",
        "INSERT INTO c2c.credit_wallets (org_id, balance) SELECT id, 100 FROM c2c.organizations ON CONFLICT DO NOTHING",
        "INSERT INTO c2c.credit_transactions (org_id, kind, amount, balance_after, reserved_after, task_id,"
        " idempotency_key, created_at) SELECT org_id, k, 0.4, 100, 0, id, k || ':' || id, created_at"
        " FROM c2c.tasks CROSS JOIN unnest(ARRAY['reserve', 'commit']) AS k",
        "INSERT INTO c2c.org_plans (org_id, plan_key, plan_name, monthly_cents, monthly_credits, carry_over, features,"
        " months_given, request_key) SELECT id, 'load', 'Load plan', 1000, 50, false,"
        " (SELECT array_agg(DISTINCT f) FROM c2c.plans, unnest(features) AS f), 1, 'load-' || id FROM c2c.organizations",
        "INSERT INTO c2c.approval_requests (org_id, requested_by, action_type, level, summary, status, created_at)"
        f" SELECT {ORG}, {WHO}, 'message.send', 2, 'Send message ' || n,"
        f" (ARRAY['pending','executed','rejected'])[1 + n % 3], {_AGO} FROM {rows(2000, 6)}",
        "INSERT INTO c2c.notifications (user_id, org_id, kind, subject, created_at, read_at)"
        f" SELECT {WHO}, {ORG}, 'request.created', 'Request ' || n, {_AGO},"
        f" CASE WHEN n % 2 = 0 THEN now() END FROM {rows(5000, 30)}",
        "INSERT INTO c2c.audit_logs (org_id, actor_user_id, action, created_at)"
        f" SELECT CASE WHEN n % 5 > 0 THEN {ORG} END, {WHO},"
        f" CASE WHEN n % 5 > 0 THEN 'client.created' ELSE 'platform.orgs.listed' END, {_AGO} FROM {rows(20000, 200)}",
        "INSERT INTO c2c.sales_leads (id, name, company, email, stage, estimated_value, currency, next_follow_up,"
        " created_at) SELECT md5('lead-' || n)::uuid, 'Lead ' || n, 'Company ' || md5(n::text), 'l' || n || '@example.com',"
        " (ARRAY['new','contacted','meeting','proposal','won'])[1 + n % 5], n, 'USD', current_date + n % 30 - 15,"
        f" now() - (n % 180 || ' days')::interval FROM generate_series(1, {10000 // shrink}) AS n",
        "INSERT INTO c2c.website_enquiries (kind, name, email, topic, message, created_at)"
        " SELECT 'contact', 'Visitor ' || n, 'v' || n || '@example.com', 'advisory', 'Hello there ' || n,"
        f" now() - (n % 180 || ' days')::interval FROM generate_series(1, {10000 // shrink}) AS n",
    ]


async def test_pages_stay_fast_with_a_lot_of_data(client, admin_conn) -> None:  # type: ignore[no-untyped-def]
    started = time.perf_counter()
    # Without triggers: the made-up rows set for themselves what a trigger would.
    await admin_conn.execute("SET session_replication_role = replica")
    for sql in seed_sql(COMPANIES):
        try:
            await admin_conn.execute(sql)
        except Exception as exc:
            raise AssertionError(f"seed failed: {exc}\n{sql}") from exc
    await admin_conn.execute("SET session_replication_role = origin")
    await admin_conn.execute("ANALYZE")
    print(f"\nmade-up data ready in {time.perf_counter() - started:.0f} s")

    async def made(sql: str) -> str:
        return str(await admin_conn.fetchval(sql))

    owner = TestUser("load")
    owner.id = uuid.UUID(await made("SELECT md5('user-0-1')"))
    owner.email = "load-0-1@example.com"
    from tests.conftest import make_token

    owner.token = make_token(owner.id, owner.email)
    staff = TestUser("load-staff")
    assert (await client.get("/v1/me", headers=staff.headers)).status_code == 200
    await admin_conn.execute(
        "INSERT INTO c2c.platform_role_assignments (user_id, role_id)"
        " SELECT $1, id FROM c2c.roles WHERE key = 'platform_owner'",
        staff.id,
    )
    org = f"/v1/orgs/{await made("SELECT md5('org-0')::uuid")}"
    task = await made("SELECT md5('task-0-1')::uuid")
    report = await client.post(
        f"{org}/reports",
        headers=owner.headers,
        json={"title": "Load", "period_start": "2026-07-01", "period_end": "2026-12-31"},
    )
    assert report.status_code == 201, report.text

    mine = [
        "/v1/me", "/v1/orgs", org, f"{org}/members", "/v1/me/notifications", "/v1/me/notifications/unread-count",
        f"{org}/business/dashboard", f"{org}/business/summary",
        *(f"{org}/{k}{q}" for k in ("clients", "projects", "service-requests", "deliverables")
          for q in ("", "?q=99", "?offset=1500")),
        "/v1/search?q=client", "/v1/search?q=99", f"{org}/reports", f"{org}/reports/{report.json()['id']}",
        f"{org}/agents", f"{org}/tasks", f"{org}/tasks/{task}", f"{org}/credits", f"{org}/usage", f"{org}/plan",
        f"{org}/approvals", f"{org}/approvals?status=pending&limit=200", f"{org}/files", f"{org}/ai/notes",
    ]  # fmt: skip
    theirs = [
        "/v1/platform/orgs", "/v1/platform/overview", "/v1/platform/audit", "/v1/platform/ai/runs",
        "/v1/platform/ai/runs?days=366&limit=500", "/v1/platform/agents", "/v1/platform/admin/users",
        "/v1/platform/admin/users?q=99", "/v1/platform/admin/health", "/v1/platform/admin/jobs",
        "/v1/platform/sales/leads", "/v1/platform/sales/leads?q=99", "/v1/platform/sales/summary",
    ]  # fmt: skip
    pages = [(p, owner.headers) for p in mine] + [(p, staff.mfa_headers) for p in theirs]

    results: list[tuple[float, float, int, str]] = []
    wrong: list[str] = []
    for path, headers in pages:
        took = []
        for _ in range(ROUNDS + 1):
            t = time.perf_counter()
            r = await client.get(path, headers=headers)
            took.append((time.perf_counter() - t) * 1000)
            if sum(took) > 4000 and len(took) > 2:
                break  # slow enough to know
        if r.status_code != 200:
            wrong.append(f"{path}: {r.status_code} {r.text[:120]}")
        took = took[1:]  # the first also opens connections and plans the query
        results.append((statistics.median(took), max(took), len(r.content), path.replace(org, "{org}")))
    print(f"{'usual ms':>9} {'worst ms':>9} {'KB':>7}  page")
    for usual, worst, size, path in sorted(results, reverse=True):
        print(f"{usual:9.0f} {worst:9.0f} {size / 1024:7.1f}  {path}")

    async def one() -> float:
        t = time.perf_counter()
        r = await client.get(f"{org}/business/dashboard", headers=owner.headers)
        assert r.status_code == 200, r.text
        return (time.perf_counter() - t) * 1000

    together = await asyncio.gather(*(one() for _ in range(AT_ONCE)))
    print(f"{AT_ONCE} overviews at the same moment: the slowest took {max(together):.0f} ms")
    assert wrong == []
    slow = [f"{path}: {usual:.0f} ms" for usual, _, _, path in results if usual > ALLOWED_MS.get(path, LIMIT_MS)]
    assert slow == [], f"over {LIMIT_MS} ms"
