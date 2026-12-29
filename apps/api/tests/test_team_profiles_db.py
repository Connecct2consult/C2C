"""Names of the AI employees, per company (migration 0043) against a real PostgreSQL: default names,
renaming by owners and admins only, checks on the name, two companies with different names, what is
shown in answers, progress, approvals and downloads, the audit trail, and what a person may learn
about a colleague's request. Synthetic data."""

import uuid
from collections.abc import Sequence
from typing import Any

import asyncpg
import pytest

from c2c_api.ai import orchestrator
from c2c_api.ai.gateway import Gateway, MemoryUsageCounter
from c2c_api.ai.providers import FakeProvider, Message
from tests.conftest import TestUser
from tests.test_business_db import _join, _org
from tests.test_credits_db import _as
from tests.test_tasks_db import _act, _create, _get, _phase, _plan

pytestmark = pytest.mark.db

DEFAULT_NAMES = {
    "executive": "Adam",
    "business_analyst": "Maya",
    "marketing": "Sarah",
    "finance": "David",
    "fpa": "Omar",
    "sales": "Emma",
}


def _fake(monkeypatch, seen: list[str] | None = None) -> None:  # type: ignore[no-untyped-def]
    def responder(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
        if seen is not None:
            seen.append("\n".join(m.content for m in messages))
        phase = _phase(schema)
        if phase == "plan":
            return _plan("finance")
        if phase == "act":
            return _act("final", answer="## Summary\nProfit is 30.\n## Findings\nGood.")
        return "Finance AI is a phrase in this answer.\n\nProfit is 30.\n\nPrepared by Finance AI"

    gw = Gateway(
        provider=FakeProvider(responder=responder),
        model_large="big",
        model_small="small",
        daily_unit_limit=0,
        counter=MemoryUsageCounter(),
    )
    monkeypatch.setattr(orchestrator, "get_gateway", lambda: gw)
    monkeypatch.setattr(orchestrator, "RETRY_DELAYS", [0.0, 0.0])


async def _team(client, user: TestUser, org: str) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    r = await client.get(f"/v1/orgs/{org}/team", headers=user.headers)
    assert r.status_code == 200, r.text
    return {m["key"]: m for m in r.json()}


async def _rename(client, user: TestUser, org: str, key: str, **body: Any) -> Any:  # type: ignore[no-untyped-def]
    return await client.patch(f"/v1/orgs/{org}/team/{key}", json=body, headers=user.headers)


async def test_default_names_and_emma_is_not_ready(client) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("names-default")
    org = await _org(client, owner, "Default Names Co")
    team = await _team(client, owner, org)
    assert {k: m["name"] for k, m in team.items()} == DEFAULT_NAMES
    assert team["finance"]["title"] == "Finance AI"
    assert team["finance"]["ready"] is True and team["sales"]["ready"] is False
    assert team["sales"]["title"] == "Sales AI"
    assert team["finance"]["finished_this_week"] == 0 and team["finance"]["colleague"] is None
    # The list used by the rest of the app has the name and the job title, and only working employees.
    agents = (await client.get(f"/v1/orgs/{org}/agents", headers=owner.headers)).json()
    by_key = {a["key"]: a for a in agents}
    assert by_key["executive"]["name"] == "Adam" and by_key["executive"]["title"] == "Executive AI"
    assert "sales" not in by_key


async def test_two_companies_keep_their_own_names(client, app_conn) -> None:  # type: ignore[no-untyped-def]
    a, b = TestUser("names-a"), TestUser("names-b")
    org_a, org_b = await _org(client, a, "Names A"), await _org(client, b, "Names B")
    assert (await _rename(client, a, org_a, "finance", name="Zainab")).status_code == 200
    assert (await _rename(client, b, org_b, "finance", name="José-María O'Neil")).status_code == 200
    assert (await _team(client, a, org_a))["finance"]["name"] == "Zainab"
    assert (await _team(client, b, org_b))["finance"]["name"] == "José-María O'Neil"
    # A stranger can neither read nor write another company's names, through the API or in SQL.
    assert (await client.get(f"/v1/orgs/{org_a}/team", headers=b.headers)).status_code == 404
    assert (await _rename(client, b, org_a, "finance", name="Eve")).status_code == 404
    async with app_conn.transaction():
        await _as(app_conn, b, org_a)
        assert await app_conn.fetchval("SELECT count(*) FROM c2c.agent_profiles") == 0
    async with app_conn.transaction():
        await _as(app_conn, b, org_b)
        assert await app_conn.fetchval("SELECT count(*) FROM c2c.agent_profiles") == 1
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        async with app_conn.transaction():
            await _as(app_conn, b, org_b)
            await app_conn.execute(
                "INSERT INTO c2c.agent_profiles (org_id, agent_key, name, updated_by) VALUES ($1, 'fpa', 'Eve', $2)",
                uuid.UUID(org_a),
                b.id,
            )


async def test_only_owners_and_admins_rename(client, app_conn, admin_conn) -> None:  # type: ignore[no-untyped-def]
    owner, admin, emp = TestUser("ren-owner"), TestUser("ren-admin"), TestUser("ren-emp")
    org = await _org(client, owner, "Rename Co")
    await _join(client, owner, org, admin, "org_admin")
    await _join(client, owner, org, emp, "standard_employee")
    assert (await _rename(client, emp, org, "finance", name="Nope")).status_code == 403
    with pytest.raises(asyncpg.InsufficientPrivilegeError):  # the database says no too
        async with app_conn.transaction():
            await _as(app_conn, emp, org)
            await app_conn.execute(
                "INSERT INTO c2c.agent_profiles (org_id, agent_key, name, updated_by) VALUES ($1, 'fpa', 'Eve', $2)",
                uuid.UUID(org),
                emp.id,
            )
    r = await _rename(client, admin, org, "finance", name="  Bilal   Khan ")
    assert r.status_code == 200 and r.json()["name"] == "Bilal Khan" and r.json()["renamed"] is True
    assert (await _team(client, emp, org))["finance"]["name"] == "Bilal Khan"  # everyone sees it
    row = await admin_conn.fetchrow(
        "SELECT actor_user_id, target_id, metadata::text AS m FROM c2c.audit_logs"
        " WHERE org_id = $1 AND action = 'ai_employee.update'",
        uuid.UUID(org),
    )
    assert row["actor_user_id"] == admin.id and row["target_id"] == "finance"
    assert '"from": "David"' in row["m"] and '"to": "Bilal Khan"' in row["m"]
    # Back to the default name.
    r = await _rename(client, owner, org, "finance", name=None)
    assert r.json()["name"] == "David" and r.json()["renamed"] is False


@pytest.mark.parametrize(
    "name",
    [
        "",
        " ",
        "A",
        "x" * 31,
        "<b>Al</b>",
        "Al*ex*",
        "www.evil.com",
        "Al\nex",
        "Al_ex",
        "[Al](x)",
        "1234",
        "Al@x",
        "A\u202elex",
        "\u3164\u3164",  # letters that show nothing
        "Adam\ufe0f",  # looks exactly like Adam
        "\u0410dam",  # a Cyrillic A
        "Al--ex",  # underlines text in a PDF
        "Al" + "\u0323" * 4 + "ex",  # marks piled on a letter
    ],
)
async def test_bad_names_are_refused(client, name: str) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("bad-name")
    org = await _org(client, owner, "Bad Names Co")
    assert (await _rename(client, owner, org, "finance", name=name)).status_code == 422


async def test_same_name_twice_unknown_employee_and_unknown_face(client) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("dup-name")
    org = await _org(client, owner, "Dup Names Co")
    assert (await _rename(client, owner, org, "finance", name="omar")).status_code == 409  # Omar is the FP&A AI
    for title in ("Executive AI", "sales ai", "\uff2f\uff4d\uff41\uff52"):  # job titles; Omar in wide letters
        assert (await _rename(client, owner, org, "finance", name=title)).status_code == 409
    assert (await _rename(client, owner, org, "nobody", name="Alex")).status_code == 404
    assert (await _rename(client, owner, org, "sales", name="Alex")).status_code == 404  # not ready yet
    assert (await _rename(client, owner, org, "finance", face="dragon")).status_code == 422
    r = await _rename(client, owner, org, "finance", face="maya")
    assert r.status_code == 200 and r.json()["face"] == "maya" and r.json()["name"] == "David"


async def test_second_look_and_back_to_the_usual_face(client, admin_conn) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("second-look")
    org = await _org(client, owner, "Second Look Co")
    r = await _rename(client, owner, org, "finance", face="david-2")
    assert r.status_code == 200 and r.json()["face"] == "david-2"
    # The usual face is kept as "no choice", like the usual name.
    r = await _rename(client, owner, org, "finance", face="david")
    assert r.status_code == 200 and r.json()["face"] == "david"
    kept = await admin_conn.fetchval("SELECT face FROM c2c.agent_profiles WHERE org_id = $1", uuid.UUID(org))
    assert kept is None


async def test_names_are_shown_but_the_ai_never_sees_them(client, monkeypatch, admin_conn) -> None:  # type: ignore[no-untyped-def]
    seen: list[str] = []
    _fake(monkeypatch, seen)
    owner = TestUser("shown-names")
    org = await _org(client, owner, "Shown Co")
    await _rename(client, owner, org, "finance", name="Zainab")
    task = await _get(client, owner, org, (await _create(client, owner, org, "What is the profit?"))["id"])
    assert task["status"] == "completed", task["error"]
    assert task["result"].endswith("Prepared by Zainab (Finance AI)")
    assert "Finance AI is a phrase in this answer." in task["result"]  # only the sign-off changes
    messages = [e["message"] for e in task["events"]]
    assert "Zainab (Finance AI) finished." in messages
    assert not any("The Adam" in m for m in messages)
    # Stored as the AI wrote it, and the AI was given no company name.
    stored = await admin_conn.fetchval("SELECT result FROM c2c.tasks WHERE id = $1", uuid.UUID(task["id"]))
    assert stored.endswith("Prepared by Finance AI")
    assert not any("Zainab" in s or "Adam" in s for s in seen)
    # A later rename shows on earlier answers too; the live stream and the Word file use the name.
    await _rename(client, owner, org, "finance", name="Hina")
    url = f"/v1/orgs/{org}/tasks/{task['id']}"
    assert (await client.get(url, headers=owner.headers)).json()["result"].endswith("Prepared by Hina (Finance AI)")
    assert "Hina (Finance AI) finished." in (await client.get(f"{url}/stream", headers=owner.headers)).text
    import io

    from docx import Document

    file = await client.get(f"{url}/export?format=docx", headers=owner.headers)
    words = "\n".join(p.text for p in Document(io.BytesIO(file.content)).paragraphs)
    assert "Prepared by Hina (Finance AI)" in words and "Prepared by Finance AI" not in words


async def test_a_colleagues_request_says_nothing_about_its_content(client, monkeypatch, admin_conn) -> None:  # type: ignore[no-untyped-def]
    _fake(monkeypatch)
    owner, emp, stranger = TestUser("col-owner"), TestUser("col-emp"), TestUser("col-other")
    org = await _org(client, owner, "Colleague Co")
    await _join(client, owner, org, emp, "standard_employee")
    other = await _org(client, stranger, "Elsewhere Co")
    task = await _get(client, owner, org, (await _create(client, owner, org, "Secret merger profit?"))["id"])
    assert task["status"] == "completed"

    r = await client.get(f"/v1/orgs/{org}/team", headers=emp.headers)
    assert "merger" not in r.text and task["id"] not in r.text and "Profit is 30" not in r.text
    finance = {m["key"]: m for m in r.json()}["finance"]
    assert finance["colleague"]["state"] == "done" and finance["finished_this_week"] == 1
    # The person who asked sees it as their own, not as a colleague's.
    mine = (await _team(client, owner, org))["finance"]
    assert mine["colleague"] is None and mine["finished_this_week"] == 1
    # Another company learns nothing.
    assert (await _team(client, stranger, other))["finance"]["finished_this_week"] == 0

    tid = uuid.UUID(task["id"])
    await admin_conn.execute("UPDATE c2c.tasks SET status='running', updated_at=now() WHERE id=$1", tid)
    await admin_conn.execute("UPDATE c2c.task_steps SET status='running' WHERE task_id=$1 AND position=1", tid)
    assert (await _team(client, emp, org))["finance"]["colleague"]["state"] == "working"
    # Interrupted long ago: nobody is working on it, so the page must not say so.
    await admin_conn.execute("UPDATE c2c.tasks SET updated_at=now() - interval '20 minutes' WHERE id=$1", tid)
    assert (await _team(client, emp, org))["finance"]["colleague"] is None


async def test_activity_function_refuses_other_companies(client, app_conn) -> None:  # type: ignore[no-untyped-def]
    a, b = TestUser("act-a"), TestUser("act-b")
    org_a = await _org(client, a, "Act A")
    await _org(client, b, "Act B")
    async with app_conn.transaction():
        await _as(app_conn, b, org_a)
        assert await app_conn.fetch("SELECT * FROM c2c.team_activity()") == []
