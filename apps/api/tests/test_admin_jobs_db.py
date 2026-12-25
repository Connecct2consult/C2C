"""Admin switches and jobs (backlog E9-3) against a real PostgreSQL: staff with platform.audit.read
and two-factor see which parts of C2C are on and the AI request queue (what waits, what runs too
long, what failed), with ids, company, status, times and failure kind only. Never a request's
text, title or answer, and never a key."""

import json
import uuid
from datetime import UTC, datetime, timedelta

from c2c_api import cli
from c2c_api.core.config import get_settings
from c2c_api.modules.admin import router as admin_router
from tests.conftest import TestUser
from tests.test_business_db import _org
from tests.test_support_db import _staff
from tests.test_tasks_db import _create

SECRET = "PRIVATE-REQUEST-TEXT-7731"


async def test_switches_and_jobs_show_state_but_no_client_text(client, monkeypatch, database, admin_conn) -> None:  # type: ignore[no-untyped-def]
    emp = await _staff(client, monkeypatch, database, "jobs-emp", "internal_employee")
    admin = await _staff(client, monkeypatch, database, "jobs-admin", "platform_admin")
    owner = TestUser("jobs-owner")
    org = await _org(client, owner, "Jobs Co")
    try:
        for path in ("/v1/platform/admin/switches", "/v1/platform/admin/jobs"):
            assert (await client.get(path, headers=emp.mfa_headers)).status_code == 403, path
            assert (await client.get(path, headers=admin.headers)).json()["error"]["code"] == "mfa_required"
            assert (await client.get(path, headers=owner.headers)).status_code == 403, path

        sw = (await client.get("/v1/platform/admin/switches", headers=admin.mfa_headers)).json()
        keys = {s["key"]: s for s in sw["items"]}
        assert {"ai_provider", "ai_backups_for_all", "nvidia", "virus_scanner", "files", "rate_limits"} <= set(keys)
        assert keys["ai_provider"]["detail"] == "fake" and keys["ai_provider"]["on"] is False  # tests run on fake
        assert all(isinstance(s["on"], bool) and len(s["detail"]) <= 40 for s in sw["items"])  # never a key
        for on, who in ((False, "made-up data only"), (True, "every company")):  # names follow the switch
            monkeypatch.setattr(get_settings(), "ai_backups_for_all", on)
            sw = (await client.get("/v1/platform/admin/switches", headers=admin.mfa_headers)).json()
            names = {s["key"]: s["name"] for s in sw["items"]}
            assert all(who in names[k] for k in ("nvidia", "cerebras", "groq")), names

        ids = [(await _create(client, owner, org, f"{SECRET} job {n}"))["id"] for n in range(4)]
        now = datetime.now(UTC)
        queued, running, stuck, failed = (uuid.UUID(i) for i in ids)
        await admin_conn.execute(
            "UPDATE c2c.tasks SET status = 'queued', result = NULL, started_at = NULL, finished_at = NULL,"
            " created_at = $2 WHERE id = $1",
            queued,
            now - timedelta(minutes=30),
        )
        await admin_conn.execute(
            "UPDATE c2c.tasks SET status = 'running', result = NULL, finished_at = NULL, started_at = $2 WHERE id = $1",
            running,
            now - timedelta(seconds=10),
        )
        await admin_conn.execute(
            "UPDATE c2c.tasks SET status = 'running', result = NULL, finished_at = NULL, started_at = $2 WHERE id = $1",
            stuck,
            now - timedelta(hours=1),
        )
        await admin_conn.execute(
            "UPDATE c2c.tasks SET status = 'failed', failure_kind = 'provider', error = $2, result = NULL"
            " WHERE id = $1",
            failed,
            f"The AI service failed for {SECRET}",
        )

        r = await client.get("/v1/platform/admin/jobs", headers=admin.mfa_headers)
        assert r.status_code == 200, r.text
        jobs = r.json()
        assert jobs["counts"]["queued"] >= 1 and jobs["counts"]["running"] >= 2
        assert str(queued) in [j["task_id"] for j in jobs["waiting"]]
        assert [j["task_id"] for j in jobs["stuck"] if j["org_id"] == org] == [str(stuck)]  # not the fresh one
        assert jobs["failed_24h"].get("provider", 0) >= 1
        mine = next(j for j in jobs["recent_failures"] if j["task_id"] == str(failed))
        assert mine["org_name"] == "Jobs Co" and mine["failure_kind"] == "provider"
        body = json.dumps(jobs)
        assert SECRET not in body  # no request text, title, answer or error wording
        assert not {"request", "title", "result", "error"} & set(mine)
        assert "queued" not in jobs["at_least"] or jobs["oldest_queued_at"] is None

        # More waiting than the function returns (newest first): the count is "at least", and the
        # oldest is unknown rather than wrong.
        monkeypatch.setattr(admin_router, "JOB_LIMIT", 2)
        await _create(client, owner, org, f"{SECRET} job extra")
        await admin_conn.execute(
            "UPDATE c2c.tasks SET status = 'queued', result = NULL, started_at = NULL, finished_at = NULL"
            " WHERE org_id = $1 AND id <> ALL($2::uuid[])",
            uuid.UUID(org),
            [running, stuck, failed],
        )
        capped = (await client.get("/v1/platform/admin/jobs", headers=admin.mfa_headers)).json()
        assert "queued" in capped["at_least"] and capped["counts"]["queued"] == 2
        assert capped["oldest_queued_at"] is None
    finally:
        await cli.revoke(emp.email)
        await cli.revoke(admin.email)
