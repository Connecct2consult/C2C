"""One line of a task's timeline, as people may see it: our own sentence, and the plain facts behind
it (who, which tool, which files), so the live office can say it in its own words. The facts are
picked one by one: nothing the AI wrote, such as an instruction, is ever passed on."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from c2c_api.ai.tools import TOOLS
from c2c_api.db.models import TaskEvent
from c2c_api.modules.team import names


class EventFacts(BaseModel):
    id: int
    at: datetime
    type: str
    agent: str | None = None  # the AI employee it is about
    position: int | None = None  # the step: 0 = the plan
    tool: str | None = None
    files: list[str] = []  # names of the files found, only those this person may see now
    count: int | None = None
    # The work was shared: who has a part, in order, and [part, the part it waits for] (from 1).
    agents: list[str] = []
    waits: list[list[int]] = []


class EventOut(EventFacts):
    message: str


def _message(e: TaskEvent, staff: names.Staff) -> str:
    # An approval sentence ends with words from the company's own records: only its start is ours.
    return names.in_message(e.message, staff, times=1 if e.type == "approval.requested" else 0)


def _file_ids(e: TaskEvent) -> list[str]:
    if e.type != "knowledge.found":
        return []
    data: dict[str, Any] = e.data
    items = data.get("sources")
    found = [str(i["document_id"]) for i in items or [] if isinstance(i, dict) and i.get("document_id")]
    return list(dict.fromkeys(found))


async def file_names(session: AsyncSession, events: Sequence[TaskEvent]) -> dict[str, str]:
    """Row Level Security leaves out a file this person may no longer see."""
    ids = {i for e in events for i in _file_ids(e)}
    if not ids:
        return {}
    rows = await session.execute(
        text("SELECT id, name FROM c2c.knowledge_documents WHERE id = ANY(CAST(:ids AS uuid[]))"), {"ids": list(ids)}
    )
    return {str(r.id): r.name for r in rows}


def facts(e: TaskEvent, files: dict[str, str]) -> dict[str, Any]:
    d: dict[str, Any] = e.data
    agent, position, tool, count = d.get("agent"), d.get("position"), d.get("tool"), d.get("count")
    return {
        "id": e.id,
        "at": e.at,
        "type": e.type,
        # "attachments": files given with the request, found by nobody.
        "agent": agent if isinstance(agent, str) and agent != "attachments" else None,
        "position": position if isinstance(position, int) else None,
        "tool": tool if tool in TOOLS else None,  # another name was made up by the AI
        "files": [files[i] for i in _file_ids(e) if i in files],
        "count": count if isinstance(count, int) else None,
        "agents": d.get("agents") or [],
        "waits": d.get("waits") or [],
    }


def event_out(e: TaskEvent, staff: names.Staff, files: dict[str, str]) -> EventOut:
    return EventOut(**facts(e, files), message=_message(e, staff))


def after_of(e: TaskEvent) -> UUID | None:
    """The request a waiting one starts after (task.waiting)."""
    return UUID(str(e.data["after"])) if e.type == "task.waiting" else None
