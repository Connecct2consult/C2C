"""Files attached to a request (backlog E6-2, migration 0041), against a real PostgreSQL: only files
the person may see, with text, at most 5 and each once; the request lists them while the person may
still see them; nobody else sees them, and Row Level Security refuses attaching to a request that
has started or is someone else's. The AI team gets the text: the plan only names and beginnings,
each specialist up to WORK_CHARS shared fairly, the final answer none; files are checked again when
the request runs (also on a retry), and a follow-up does not read the earlier request's files.
Made-up companies and files only."""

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
    # Another company's owner: nothing to see, from their own company or naming this one.
    other = TestUser("att-other3")
    elsewhere = await _company(client, admin_conn, other, "Attach Elsewhere")
    for company in (elsewhere, org):
        async with app_conn.transaction():
            await _as(app_conn, other, company)
            assert await app_conn.fetchval("SELECT count(*) FROM c2c.task_attachments") == 0, company
        r = await client.get(f"/v1/orgs/{company}/tasks/{done}", headers=other.headers)
        assert r.status_code == 404 and "Leave policy" not in r.text, company
    assert await attach(other, queued, costs, 1) == "InsufficientPrivilegeError"
    for statement in ("UPDATE c2c.task_attachments SET position = 2", "DELETE FROM c2c.task_attachments"):
        with pytest.raises(Exception, match="permission denied"):
            async with app_conn.transaction():
                await _as(app_conn, owner, org)
                await app_conn.execute(statement)


# ---------- what the AI team is given ----------
from c2c_api.ai import orchestrator  # noqa: E402
from c2c_api.modules.tasks import attachments  # noqa: E402
from c2c_api.modules.tasks.attachments import File, Part, layout  # noqa: E402

TOKEN = "ONLY-IN-THE-FILE-7731"
LONG = (
    "Travel rules\n\n" + "Economy class for flights under six hours. " * 60 + f"Taxis need a receipt {TOKEN}."
).encode()


def _calls(fake, phase: str) -> list[str]:  # type: ignore[no-untyped-def]
    """Everything sent to the AI in one phase ("plan", "act" or "consolidate"), as one text."""
    return ["\n".join(m.content for m in c["messages"]) for c in fake.calls if _phase(c["json_schema"]) == phase]


def _citing(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
    phase = _phase(schema)
    if phase == "plan":
        return _plan("finance")
    if phase == "act":
        return _act("final", answer="## Summary\n25 days a year [Leave policy.txt].")
    return "25 days a year [Leave policy.txt] [Invented.pdf, Page 9].\n\nPrepared by Finance AI"


def test_layout_shares_the_room_fairly_and_marks_what_is_cut() -> None:
    short = File(uuid.uuid4(), "Short.txt", "txt", [Part("", "a" * 100)])
    long_ = File(uuid.uuid4(), "Long.pdf", "pdf", [Part(f"Page {n}", ("word " * 400).strip()) for n in range(1, 6)])
    given = layout([short, long_], room=3000, plan_chars=50)
    assert given.count == 2 and given.cut
    first, second = given.work.split("\n\n---\n\n")
    assert "a" * 100 in first and attachments.CUT_MARK not in first  # the short file whole
    # Page 1 whole, the start of page 2 in the room left, then the mark; page 3 not at all.
    assert "[Long.pdf, Page 1]" in second and "[Long.pdf, Page 2]" in second and "[Long.pdf, Page 3]" not in second
    assert second.endswith(attachments.CUT_MARK)
    assert len(given.work) < 3000 + 200  # the room, plus the file headings
    assert given.plan.splitlines() == ["Short.txt (txt): " + "a" * 50, "Long.pdf (pdf): " + ("word " * 10).strip()]
    # Everything fits: nothing cut, nothing marked.
    whole = layout([short], room=3000)
    assert not whole.cut and attachments.CUT_MARK not in whole.work
    assert layout([]).work == "" and layout([]).plan == ""
    # A short cover page does not hide the rest of the file (FastAPI review): the room is still used.
    report = File(uuid.uuid4(), "Report.pdf", "pdf", [Part("Page 1", "Annual report"), Part("Page 2", "x " * 4000)])
    given = layout([report], room=8000)
    assert given.cut and len(given.work) > 7000 and "[Report.pdf, Page 2]" in given.work


async def test_the_ai_team_gets_the_files_as_planned(client, admin_conn, stored, monkeypatch) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    fake = _use(monkeypatch, _citing)
    owner = TestUser("att-ai")
    org = await _company(client, admin_conn, owner, "Attach AI")
    leave = (await _add(client, owner, org, "Leave policy.txt", LEAVE)).json()["id"]
    travel = (await _add(client, owner, org, "Travel.txt", LONG)).json()["id"]

    r = await _ask(client, owner, org, [leave, travel])
    task = await _get(client, owner, org, r.json()["id"])
    (plan,) = _calls(fake, "plan")
    work = "\n".join(_calls(fake, "act"))
    summary = "\n".join(_calls(fake, "consolidate"))
    # The plan: names and beginnings only.
    assert "Leave policy.txt (txt): Leave policy Every employee" in plan and TOKEN not in plan
    # The specialist: the text, quoted, with each passage's source; both files fit here.
    assert "[Leave policy.txt]\nLeave policy" in work and TOKEN in work and "<<<" in work
    assert not task["attachments_cut"]
    # The final answer: no file text (it works from the specialist's work).
    assert "Every employee gets 25" not in summary and TOKEN not in summary
    # A mark for a given passage is kept, an invented one removed; the files are listed as sources.
    assert "[Leave policy.txt]" in task["result"] and "Invented.pdf" not in task["result"]
    assert [s["name"] for s in task["sources"] if s["cited"]] == ["Leave policy.txt"]
    assert any("attached file" in e["message"] for e in task["events"])

    # Too long for the room: cut, and both the AI and the page are told.
    monkeypatch.setattr(attachments, "WORK_CHARS", 600)
    monkeypatch.setattr(attachments.layout, "__defaults__", (600, attachments.PLAN_CHARS))
    fake.calls.clear()
    task = await _get(client, owner, org, (await _ask(client, owner, org, [travel])).json()["id"])
    work = "\n".join(_calls(fake, "act"))
    assert attachments.CUT_MARK in work and TOKEN not in work and "knowledge.search can find the rest" in work
    assert task["attachments_cut"]


async def test_files_are_checked_again_when_the_request_runs(client, admin_conn, stored, monkeypatch) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    fake = _use(monkeypatch, _answer)
    owner, employee = TestUser("att-run-own"), TestUser("att-run-emp")
    org = await _company(client, admin_conn, owner, "Attach Later")
    await _join(client, owner, org, employee, "standard_employee")
    secret_text = f"Bonus plan\n\nThe bonus pool is {TOKEN}.".encode()
    secret = (await _add(client, owner, org, "Bonus plan.txt", secret_text)).json()["id"]
    leave = (await _add(client, owner, org, "Leave policy.txt", LEAVE)).json()["id"]

    # Made, but not started yet; then the file is made managers-only before it runs.
    monkeypatch.setattr(orchestrator, "schedule", lambda *a: None)
    made = await client.post(
        f"/v1/orgs/{org}/tasks", json={"request": "What is the bonus pool?", "attachment_ids": [secret, leave]},
        headers=employee.headers,
    )  # fmt: skip
    assert made.status_code == 202, made.text
    task_id = uuid.UUID(made.json()["id"])
    await admin_conn.execute("UPDATE c2c.knowledge_documents SET restricted = true WHERE id = $1", uuid.UUID(secret))
    await orchestrator.run_task(task_id, uuid.UUID(org), employee.id)
    seen = "\n".join("\n".join(m.content for m in c["messages"]) for c in fake.calls)
    assert TOKEN not in seen and "Bonus plan" not in seen and "Leave policy" in seen
    task = await _get(client, employee, org, str(task_id))
    left = [e["message"] for e in task["events"] if "left out" in e["message"]]
    assert left == ["1 attached file was left out: deleted, no longer visible to you, or with no text C2C could read."]
    assert all("Bonus" not in e["message"] for e in task["events"])
    assert [a["name"] for a in task["attachments"]] == ["Leave policy.txt"]

    # On a retry, a file deleted in between is left out too; the request itself stays.
    await admin_conn.execute("UPDATE c2c.tasks SET status = 'queued' WHERE id = $1", task_id)
    assert (await client.delete(f"/v1/orgs/{org}/files/{leave}", headers=owner.headers)).status_code == 204
    fake.calls.clear()
    await orchestrator.run_task(task_id, uuid.UUID(org), employee.id)
    seen = "\n".join("\n".join(m.content for m in c["messages"]) for c in fake.calls)
    assert "Every employee gets" not in seen and TOKEN not in seen
    task = await _get(client, employee, org, str(task_id))
    assert task["attachments"] == [] and task["status"] == "completed"
    assert [e["message"] for e in task["events"] if "left out" in e["message"]][-1].startswith("2 attached files were")
    assert await admin_conn.fetchval("SELECT count(*) FROM c2c.tasks WHERE id = $1", task_id) == 1
    # Deleting a file removed its attachment row (cascade), never the request.
    assert await admin_conn.fetchval("SELECT count(*) FROM c2c.task_attachments WHERE task_id = $1", task_id) == 1


async def test_a_follow_up_does_not_read_the_earlier_files(client, admin_conn, stored, monkeypatch) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    fake = _use(monkeypatch, _citing)
    owner, employee = TestUser("att-fu-own"), TestUser("att-fu-emp")
    org = await _company(client, admin_conn, owner, "Attach Follow")
    await _join(client, owner, org, employee, "standard_employee")
    text_ = LEAVE + f"\n\nCarry-over code {TOKEN}.".encode()
    leave = (await _add(client, owner, org, "Leave policy.txt", text_)).json()["id"]
    first = (await _ask(client, employee, org, [leave])).json()
    assert TOKEN in "\n".join(_calls(fake, "act"))  # read the first time
    # Made managers-only since; the earlier answer still cites it.
    await admin_conn.execute("UPDATE c2c.knowledge_documents SET restricted = true WHERE id = $1", uuid.UUID(leave))
    fake.calls.clear()
    r = await client.post(
        f"/v1/orgs/{org}/tasks", json={"request": "And for part-time staff?", "follows_task_id": first["id"]},
        headers=employee.headers,
    )  # fmt: skip
    assert r.status_code == 202, r.text
    await orchestrator.drain()
    seen = "\n".join("\n".join(m.content for m in c["messages"]) for c in fake.calls)
    assert TOKEN not in seen and "Files attached to the request" not in seen
    follow = await _get(client, employee, org, r.json()["id"])
    assert all(s["name"] != "Leave policy.txt" for s in follow["sources"])


UNITS_PER_1000_TOKENS = 32  # input on gpt-oss-120b (Phase 0's figure); about 4 characters a token


async def test_what_attachments_add_to_one_request(client, admin_conn, stored, monkeypatch) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    """The cost Phase 0 asked about: 5 long files add their beginnings to the plan, at most
    WORK_CHARS to each specialist call, and nothing to the final answer."""
    fake = _use(monkeypatch, _answer)
    owner = TestUser("att-cost")
    org = await _company(client, admin_conn, owner, "Attach Cost")
    big = [
        (
            await _add(
                client, owner, org, f"Handbook {n}.txt", (f"Handbook {n}\n\n" + "Rule text here. " * 900).encode()
            )
        ).json()["id"]
        for n in range(1, 6)
    ]

    async def sent(files: list[str]) -> dict[str, int]:
        fake.calls.clear()
        await _ask(client, owner, org, files)
        return {p: sum(len(t) for t in _calls(fake, p)) for p in ("plan", "act", "consolidate")}

    without, with_ = await sent([]), await sent(big)
    extra = {p: with_[p] - without[p] for p in without}
    units = {p: round(extra[p] / 4 / 1000 * UNITS_PER_1000_TOKENS, 1) for p in extra}
    print(f"\ncharacters sent without={without} with={with_} extra={extra} extra units (estimate)={units}")
    assert extra["plan"] <= 5 * (attachments.PLAN_CHARS + 80) + 200
    assert extra["act"] <= attachments.WORK_CHARS + 1200  # one specialist call here; headings and marks
    # The final answer gets only the labels it may cite ([Handbook 1.txt] ...), no file text.
    assert extra["consolidate"] <= 5 * 60 and "Rule text here" not in "\n".join(_calls(fake, "consolidate"))
