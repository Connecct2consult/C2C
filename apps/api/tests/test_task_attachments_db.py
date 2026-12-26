"""Files attached to a request (backlog E6-2, migration 0041), against a real PostgreSQL: only files
the person may see, with text, at most 5 and each once; the request lists them while the person may
still see them; nobody else sees them, and Row Level Security refuses attaching to a request that
has started or is someone else's. Made-up companies and files only."""

import uuid
from collections.abc import Sequence
from typing import Any

import pytest

from c2c_api.ai.providers import Message
from tests.conftest import TestUser
from tests.test_business_db import _join
from tests.test_credits_db import _as
from tests.test_files_db import _add, _company, stored  # noqa: F401 - stored is a fixture
from tests.test_tasks_db import _act, _get, _phase, _plan, _use

pytestmark = pytest.mark.db

LEAVE = b"Leave policy\n\nEvery employee gets 25 days of paid leave a year."
SALARIES = b"Salary bands\n\nSenior consultants earn SECRET-BAND-9000 a month."


def _answer(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
    phase = _phase(schema)
    if phase == "plan":
        return _plan("finance")
    if phase == "act":
        return _act("final", answer="## Summary\n25 days a year.")
    return "25 days a year.\n\nPrepared by Finance AI"


async def _ask(client, who: TestUser, org: str, files: list[str], request: str = "How many leave days?"):  # type: ignore[no-untyped-def]
    from c2c_api.ai import orchestrator

    r = await client.post(
        f"/v1/orgs/{org}/tasks", json={"request": request, "attachment_ids": files}, headers=who.headers
    )
    await orchestrator.drain()
    return r


async def test_attached_files_are_listed_while_the_person_may_see_them(client, admin_conn, stored, monkeypatch) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    _use(monkeypatch, _answer)
    owner, employee = TestUser("att-own"), TestUser("att-emp")
    org = await _company(client, admin_conn, owner, "Attach Co")
    await _join(client, owner, org, employee, "standard_employee")
    leave = (await _add(client, owner, org, "Leave policy.txt", LEAVE)).json()["id"]
    costs = (await _add(client, owner, org, "Costs.csv", b"item,amount\nrent,1200\n")).json()["id"]

    r = await _ask(client, employee, org, [costs, leave])
    assert r.status_code == 202, r.text
    task = await _get(client, employee, org, r.json()["id"])
    assert [(a["name"], a["kind"]) for a in task["attachments"]] == [("Costs.csv", "csv"), ("Leave policy.txt", "txt")]

    # A request without files has none, and a follow-up has only its own.
    plain = await _get(client, employee, org, (await _ask(client, employee, org, [])).json()["id"])
    assert plain["attachments"] == []
    follow = await client.post(
        f"/v1/orgs/{org}/tasks",
        json={"request": "And in hours?", "follows_task_id": task["id"]},
        headers=employee.headers,
    )
    assert follow.status_code == 202, follow.text
    assert follow.json()["attachments"] == []

    # Made managers-only since: the employee no longer sees that it was attached. Deleted: gone.
    await admin_conn.execute("UPDATE c2c.knowledge_documents SET restricted = true WHERE id = $1", uuid.UUID(costs))
    assert [a["name"] for a in (await _get(client, employee, org, task["id"]))["attachments"]] == ["Leave policy.txt"]
    assert (await client.delete(f"/v1/orgs/{org}/files/{leave}", headers=owner.headers)).status_code == 204
    assert (await _get(client, employee, org, task["id"]))["attachments"] == []
    assert (
        await admin_conn.fetchval("SELECT count(*) FROM c2c.task_attachments WHERE task_id = $1", uuid.UUID(task["id"]))
        == 1
    )  # the managers-only one is still attached, for anyone allowed to see it


async def test_only_files_the_person_may_see_with_text_can_be_attached(client, admin_conn, stored, monkeypatch) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    _use(monkeypatch, _answer)
    owner, employee, other = TestUser("att-own2"), TestUser("att-emp2"), TestUser("att-other")
    org = await _company(client, admin_conn, owner, "Attach Two")
    elsewhere = await _company(client, admin_conn, other, "Somebody Else")
    await _join(client, owner, org, employee, "standard_employee")
    leave = (await _add(client, owner, org, "Leave policy.txt", LEAVE)).json()["id"]
    secret = (await _add(client, owner, org, "Salaries.txt", SALARIES, restricted=True)).json()["id"]
    empty = (await _add(client, owner, org, "Blank.txt", b"   \n\n  ")).json()
    assert empty["text_status"] == "empty"
    foreign = (await _add(client, other, elsewhere, "Theirs.txt", LEAVE)).json()["id"]
    tasks_before = await admin_conn.fetchval("SELECT count(*) FROM c2c.tasks WHERE org_id = $1", uuid.UUID(org))

    refused = {
        "managers-only, for an employee": (employee, [secret], 404, "attachment_not_found"),
        "another company's file": (owner, [foreign], 404, "attachment_not_found"),
        "a file that does not exist": (owner, [str(uuid.uuid4())], 404, "attachment_not_found"),
        "no text in it": (owner, [empty["id"]], 409, "attachment_no_text"),
    }
    for why, (who, files, code, error) in refused.items():
        r = await _ask(client, who, org, files)
        assert (r.status_code, r.json()["error"]["code"]) == (code, error), why
    assert "Blank.txt" in (await _ask(client, owner, org, [empty["id"]])).json()["error"]["message"]
    assert (await _ask(client, owner, org, [leave, leave])).status_code == 422  # each once
    assert (await _ask(client, owner, org, [str(uuid.uuid4()) for _ in range(6)])).status_code == 422  # at most 5
    # Nothing refused was started.
    assert await admin_conn.fetchval("SELECT count(*) FROM c2c.tasks WHERE org_id = $1", uuid.UUID(org)) == tasks_before

    # A manager may attach the managers-only file; the employee never sees that request at all.
    r = await _ask(client, owner, org, [secret])
    assert r.status_code == 202, r.text
    assert (await client.get(f"/v1/orgs/{org}/tasks/{r.json()['id']}", headers=employee.headers)).status_code == 404


class _Undo(Exception):
    """Rolls back a check that worked, so it leaves nothing behind."""


async def test_row_level_security_keeps_attachments_to_the_requests_owner(
    client,
    admin_conn,
    app_conn,
    stored,  # noqa: F811
    monkeypatch,
) -> None:  # type: ignore[no-untyped-def]
    _use(monkeypatch, _answer)
    owner, employee = TestUser("att-own3"), TestUser("att-emp3")
    org = await _company(client, admin_conn, owner, "Attach Three")
    await _join(client, owner, org, employee, "standard_employee")
    leave = uuid.UUID((await _add(client, owner, org, "Leave policy.txt", LEAVE)).json()["id"])
    costs = uuid.UUID((await _add(client, owner, org, "Costs.csv", b"item,amount\nrent,1200\n")).json()["id"])
    done = uuid.UUID((await _ask(client, owner, org, [str(leave)])).json()["id"])

    async def attach(who: TestUser, task: uuid.UUID, file: uuid.UUID, position: int) -> str:
        try:
            async with app_conn.transaction():
                await _as(app_conn, who, org)
                await app_conn.execute(
                    "INSERT INTO c2c.task_attachments (task_id, org_id, document_id, position) VALUES ($1, $2, $3, $4)",
                    task, uuid.UUID(org), file, position,
                )  # fmt: skip
                raise _Undo
        except _Undo:
            return "added"
        except Exception as exc:  # noqa: BLE001 - which error is the point
            return type(exc).__name__

    # Finished already: nothing more can be attached, also not by its owner.
    assert await attach(owner, done, costs, 2) == "InsufficientPrivilegeError"
    # Someone else's request, even queued: refused.
    queued = uuid.uuid4()
    await admin_conn.execute(
        "INSERT INTO c2c.tasks (id, org_id, created_by, title, request, status)"
        " VALUES ($1, $2, $3, 'Q', 'Queued one', 'queued')",
        queued, uuid.UUID(org), owner.id,
    )  # fmt: skip
    assert await attach(employee, queued, costs, 1) == "InsufficientPrivilegeError"
    assert await attach(owner, queued, costs, 1) == "added"

    async def seen(who: TestUser) -> int:
        async with app_conn.transaction():
            await _as(app_conn, who, org)
            return int(await app_conn.fetchval("SELECT count(*) FROM c2c.task_attachments"))

    assert await seen(owner) == 1 and await seen(employee) == 0
    for statement in ("UPDATE c2c.task_attachments SET position = 2", "DELETE FROM c2c.task_attachments"):
        with pytest.raises(Exception, match="permission denied"):
            async with app_conn.transaction():
                await _as(app_conn, owner, org)
                await app_conn.execute(statement)
