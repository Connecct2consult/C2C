"""When work was finished (backlog E9-6, migration 0036) against a real PostgreSQL: the database
keeps the moment a project, request or deliverable becomes finished, keeps it while it stays
finished, clears it when the work is reopened, and never lets anyone set it by hand. Reports then
count finished work due in the period as on time, late, or finished on a day not known."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from tests.conftest import TestUser
from tests.test_business_db import _org
from tests.test_reports_db import _post

pytestmark = pytest.mark.db

TODAY = datetime.now(UTC).date()


async def _patch(client, user: TestUser, path: str, body: dict) -> dict:  # type: ignore[no-untyped-def, type-arg]
    r = await client.patch(path, json=body, headers=user.headers)
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


async def test_the_database_keeps_when_work_was_finished(client, admin_conn) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("done-owner")
    org = await _org(client, owner, "Done Co")
    base = f"/v1/orgs/{org}"
    pr = await _post(client, owner, f"{base}/projects", {"name": "Audit"})
    assert pr["completed_at"] is None

    done = await _patch(client, owner, f"{base}/projects/{pr['id']}", {"status": "completed"})
    assert done["completed_at"] is not None
    renamed = await _patch(client, owner, f"{base}/projects/{pr['id']}", {"name": "Audit 2026"})
    assert renamed["completed_at"] == done["completed_at"]  # still finished: the moment stays
    reopened = await _patch(client, owner, f"{base}/projects/{pr['id']}", {"status": "active"})
    assert reopened["completed_at"] is None

    # A record added already finished is finished now; requests count "closed" as finished too.
    d = await _post(
        client, owner, f"{base}/deliverables", {"title": "Pack", "project_id": pr["id"], "status": "delivered"}
    )
    assert d["completed_at"] is not None
    accepted = await _patch(client, owner, f"{base}/deliverables/{d['id']}", {"status": "accepted"})
    assert accepted["completed_at"] == d["completed_at"]  # delivered then accepted: one finishing moment
    rq = await _post(client, owner, f"{base}/service-requests", {"title": "Help with VAT"})
    closed = await _patch(client, owner, f"{base}/service-requests/{rq['id']}", {"status": "closed"})
    assert closed["completed_at"] is not None

    # Nobody sets it by hand: not through the API, not even with direct database access.
    r = await client.patch(
        f"{base}/projects/{pr['id']}", json={"completed_at": "2000-01-01T00:00:00Z"}, headers=owner.headers
    )
    assert r.status_code in (200, 422)
    pid, did = uuid.UUID(pr["id"]), uuid.UUID(d["id"])
    await admin_conn.execute("UPDATE c2c.projects SET completed_at = '2000-01-01' WHERE id = $1", pid)
    assert await admin_conn.fetchval("SELECT completed_at FROM c2c.projects WHERE id = $1", pid) is None
    await admin_conn.execute("UPDATE c2c.deliverables SET completed_at = '2000-01-01' WHERE id = $1", did)
    kept = await admin_conn.fetchval("SELECT completed_at FROM c2c.deliverables WHERE id = $1", did)
    assert kept.isoformat()[:10] == d["completed_at"][:10]


async def test_reports_say_on_time_late_or_day_not_known(client, admin_conn) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("done-rep")
    org = await _org(client, owner, "On Time Co")
    base = f"/v1/orgs/{org}"
    start, end = TODAY - timedelta(days=10), TODAY + timedelta(days=10)
    yesterday, tomorrow = str(TODAY - timedelta(days=1)), str(TODAY + timedelta(days=1))

    late = await _post(client, owner, f"{base}/projects", {"name": "Late one", "due_date": yesterday})
    on_time = await _post(client, owner, f"{base}/projects", {"name": "Early one", "due_date": tomorrow})
    unknown = await _post(client, owner, f"{base}/projects", {"name": "Old one", "due_date": yesterday})
    open_ = await _post(client, owner, f"{base}/projects", {"name": "Open one", "due_date": tomorrow})
    for p in (late, on_time, unknown):
        await _patch(client, owner, f"{base}/projects/{p['id']}", {"status": "completed"})
    # Finished before 0036: simulate with the trigger off, as the migration left such rows.
    await admin_conn.execute("SET session_replication_role = replica")
    await admin_conn.execute("UPDATE c2c.projects SET completed_at = NULL WHERE id = $1", uuid.UUID(unknown["id"]))
    await admin_conn.execute("SET session_replication_role = DEFAULT")
    dl = await _post(
        client, owner, f"{base}/deliverables", {"title": "Pack", "project_id": open_["id"], "due_date": tomorrow}
    )
    await _patch(client, owner, f"{base}/deliverables/{dl['id']}", {"status": "delivered"})

    r = await client.post(
        f"{base}/reports",
        json={"title": "This month", "period_start": str(start), "period_end": str(end)},
        headers=owner.headers,
    )
    assert r.status_code == 201, r.text
    content = r.json()["content"]
    m = content["metrics"]
    assert content["version"] == 2
    assert (m["projects_due"], m["projects_due_finished"]) == (4, 3)
    assert (m["projects_due_on_time"], m["projects_due_late"]) == (1, 1)
    assert (m["deliverables_due_on_time"], m["deliverables_due_late"]) == (1, 0)
    assert m["due_finished_day_unknown"] == 1

    # A report saved before version 2 still opens; its new numbers are simply missing.
    rid = r.json()["id"]
    await admin_conn.execute(
        "UPDATE c2c.business_reports SET content = (content #- '{metrics,projects_due_on_time}')"
        " || jsonb_build_object('version', 1) WHERE id = $1",
        uuid.UUID(rid),
    )
    old = await client.get(f"{base}/reports/{rid}", headers=owner.headers)
    assert old.status_code == 200, old.text
    assert old.json()["content"]["metrics"]["projects_due_on_time"] is None
