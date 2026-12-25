"""Founder overview AI and approval figures (backlog E9-2) against a real PostgreSQL: staff who
may read the AI log see exact counts of AI requests by status, credits used, success rate and the
approvals waiting across companies. Numbers only, never a request's text or an approval's wording."""

import json
import uuid
from datetime import UTC, datetime, timedelta

from c2c_api import cli
from tests.conftest import TestUser
from tests.test_business_db import _org
from tests.test_support_db import _staff
from tests.test_tasks_db import _create

SECRET = "PRIVATE-FOUNDER-TEXT-4419"


async def test_founder_sees_ai_and_approval_counts_only(client, monkeypatch, database, admin_conn) -> None:  # type: ignore[no-untyped-def]
    emp = await _staff(client, monkeypatch, database, "fai-emp", "internal_employee")
    admin = await _staff(client, monkeypatch, database, "fai-admin", "platform_admin")
    owner = TestUser("fai-owner")
    org = await _org(client, owner, "Founder AI Co")
    try:
        staff_view = (await client.get("/v1/platform/overview", headers=emp.mfa_headers)).json()
        assert staff_view["ai"] is None and staff_view["approvals"] is None  # needs platform.audit.read

        before = (await client.get("/v1/platform/overview", headers=admin.mfa_headers)).json()
        ids = [uuid.UUID((await _create(client, owner, org, f"{SECRET} ask {n}"))["id"]) for n in range(3)]
        done, failed, old = ids
        now = datetime.now(UTC)
        await admin_conn.execute("UPDATE c2c.tasks SET status = 'completed', credits = 2 WHERE id = $1", done)
        await admin_conn.execute(
            "UPDATE c2c.tasks SET status = 'failed', failure_kind = 'provider', credits = 0 WHERE id = $1", failed
        )
        await admin_conn.execute(
            "UPDATE c2c.tasks SET status = 'completed', credits = 1, created_at = $2 WHERE id = $1",
            old,
            now - timedelta(days=40),
        )
        user_id = (await client.get("/v1/me", headers=owner.headers)).json()["id"]
        await admin_conn.execute(
            "INSERT INTO c2c.approval_requests (org_id, task_id, requested_by, action_type, level, summary,"
            " payload, status, created_at) VALUES ($1, $2, $3, 'email.send', 2, $4, '{}', 'pending', $5)",
            uuid.UUID(org),
            done,
            uuid.UUID(user_id),
            f"Send {SECRET}",
            now - timedelta(days=3),
        )

        r = await client.get("/v1/platform/overview", headers=admin.mfa_headers)
        assert r.status_code == 200, r.text
        after = r.json()
        cur, prev = after["ai"]["last_30_days"], before["ai"]["last_30_days"]
        # The three requests were made now; one was then moved 40 days back, into the previous window.
        assert cur["requests"] - prev["requests"] == 2
        assert cur["completed"] - prev["completed"] == 1 and cur["failed"] - prev["failed"] == 1
        assert after["ai"]["previous_30_days"]["completed"] - before["ai"]["previous_30_days"]["completed"] == 1
        assert round(cur["credits"] - prev["credits"], 3) == 2
        finished = cur["completed"] + cur["failed"]
        assert after["ai"]["success_rate"] == round(cur["completed"] / finished, 4)
        assert after["ai"]["credits_per_completed"] == round(cur["credits"] / cur["completed"], 3)

        ap, ap0 = after["approvals"], before["approvals"]
        assert ap["pending"] - ap0["pending"] == 1 and ap["pending_over_2_days"] - ap0["pending_over_2_days"] == 1
        assert ap["companies"] >= 1 and ap["oldest_pending_at"] is not None
        assert SECRET not in json.dumps(after)  # counts only: no request, title, answer or approval wording
    finally:
        await cli.revoke(emp.email)
        await cli.revoke(admin.email)
