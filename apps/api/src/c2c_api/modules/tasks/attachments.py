"""The text of the files attached to a request, as the AI team is given it (backlog E6-2).

Read each time the request runs (also on a retry), as the person who asked: Row Level Security
leaves out a file deleted or made managers-only since it was attached, and the timeline says how
many were left out, without their names. Cost decides the sizes, not the model's window (about 32
units per 1,000 tokens of input): the Executive's plan sees each file's name, type and first
PLAN_CHARS characters; each specialist sees WORK_CHARS characters in all, shared fairly between the
files; the Executive's final answer sees none (it works from the specialists' work). Every passage
given is recorded like a knowledge.search result, so its [file, place] marks are kept and the
request page lists it.
"""

import uuid
from dataclasses import dataclass, field

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from c2c_api.ai.tools import source_label
from c2c_api.db.models import TaskEvent

PLAN_CHARS = 300  # of each file, for choosing the specialist
WORK_CHARS = 8000  # in all, for each specialist
ADDED = "attachments.added"  # written when the request is made: how many were attached
READ = "context.attachments"  # written each time the request runs: what the AI team was given
CUT_MARK = "(the rest of this file is not shown here)"


@dataclass
class Part:
    label: str  # "Page 2", "Sheet Costs" or ""
    content: str


@dataclass
class File:
    id: uuid.UUID
    name: str
    kind: str
    parts: list[Part] = field(default_factory=list)


@dataclass
class Given:
    """What the AI team is given. Both texts are material: the caller quotes them."""

    plan: str = ""  # for the Executive's plan
    work: str = ""  # for each specialist
    cut: bool = False  # some file is not shown in full
    count: int = 0  # files given


def _passage(name: str, part: Part) -> str:
    return f"[{source_label(name, part.label)}]\n{part.content.strip()}"


def _shares(lengths: list[int], room: int) -> list[int]:
    """A fair split of `room`: a file shorter than its share keeps only what it needs, and what is
    left over goes to the longer ones."""
    shares = [0] * len(lengths)
    left = sorted(range(len(lengths)), key=lambda i: lengths[i])
    while left:
        share = room // len(left)
        i = left.pop(0)
        shares[i] = min(lengths[i], share)
        room -= shares[i]
    return shares


def _cut(text_: str, limit: int) -> str:
    """At most `limit` characters, ending at a line or word where there is one."""
    if len(text_) <= limit:
        return text_
    head = text_[:limit]
    for stop in ("\n", " "):
        at = head.rfind(stop)
        if at > limit // 2:
            return head[:at].rstrip()
    return head.rstrip()


def layout(files: list[File], room: int = WORK_CHARS, plan_chars: int = PLAN_CHARS) -> Given:
    """What the plan and each specialist are given from these files (pure: no database)."""
    if not files:
        return Given()
    plan, work, cut = [], [], False
    full = ["\n\n".join(_passage(f.name, p) for p in f.parts) for f in files]
    for f, shown in zip(files, _shares([len(t) for t in full], room), strict=True):
        start = ""
        for p in f.parts:  # enough of the beginning for the plan, not the whole file
            start = f"{start} {' '.join(p.content.split())}".strip()
            if len(start) > plan_chars:
                break
        plan.append(f"{source_label(f.name, '')} ({f.kind}): {_cut(start, plan_chars)}")
        body: list[str] = []
        used = 0
        for p in f.parts:
            passage = _passage(f.name, p)
            if used + len(passage) > shown:
                room_left = shown - used
                if not body or room_left > 200:  # this part's start (also after a short cover page)
                    body.append(_cut(passage, room_left))
                body.append(CUT_MARK)
                cut = True
                break
            body.append(passage)
            used += len(passage) + 2
        work.append(f"Attached file: {source_label(f.name, '')}\n\n" + "\n\n".join(body))
    return Given(plan="\n".join(plan), work="\n\n---\n\n".join(work), cut=cut, count=len(files))


async def read(session: AsyncSession, task_id: uuid.UUID, org_id: uuid.UUID) -> Given:
    """Reads the attached files this session may see now, records what the AI team is given, and
    lays it out. The session runs as the person who asked (task_session)."""
    rows = (
        await session.execute(
            text(
                "SELECT d.id, d.name, d.kind FROM c2c.task_attachments a JOIN c2c.knowledge_documents d"
                " ON d.id = a.document_id WHERE a.task_id = :t ORDER BY a.position"
            ),
            {"t": task_id},
        )
    ).all()
    attached = await session.scalar(
        text(
            "SELECT (data->>'count')::int FROM c2c.task_events WHERE task_id = :t AND type = :type"
            " ORDER BY id DESC LIMIT 1"
        ),
        {"t": task_id, "type": ADDED},
    )
    files = [File(id=r.id, name=r.name, kind=r.kind) for r in rows]
    by_id = {f.id: f for f in files}
    if files:
        for r in await session.execute(
            text(
                # No part can be given more than the whole room: one more character still shows a cut.
                "SELECT document_id, label, left(content, :n) AS content FROM c2c.knowledge_document_parts"
                " WHERE document_id = ANY(CAST(:ids AS uuid[])) ORDER BY document_id, position"
            ),
            {"ids": [str(f.id) for f in files], "n": WORK_CHARS + 1},
        ):
            by_id[r.document_id].parts.append(Part(r.label, r.content))
    files = [f for f in files if f.parts]
    given = layout(files)
    missing = max(0, (attached or 0) - len(files))
    if missing:
        session.add(
            TaskEvent(
                task_id=task_id,
                org_id=org_id,
                type="attachments.left_out",
                message=(
                    f"{missing} attached file{' was' if missing == 1 else 's were'} left out: deleted, no longer"
                    " visible to you, or with no text C2C could read."
                ),
                data={"count": missing},
            )
        )
    if files or attached:  # every run says what it read, so the page's "not read in full" is this run's
        session.add(
            TaskEvent(
                task_id=task_id,
                org_id=org_id,
                type=READ,
                message=(
                    f"The AI team read {len(files)} attached file{'' if len(files) == 1 else 's'}"
                    + (", not all of it in full." if given.cut else ".")
                ),
                data={"count": len(files), "cut": given.cut},
            )
        )
    if files:
        shown = given.work
        # Like a knowledge.search result: the marks of what was shown are kept, and listed.
        session.add(
            TaskEvent(
                task_id=task_id,
                org_id=org_id,
                type="knowledge.found",
                message=f"Attached files: {len(files)}.",
                data={
                    "agent": "attachments",
                    "sources": [
                        {"document_id": str(f.id), "label": p.label[:60]}
                        for f in files
                        for p in f.parts
                        if f"[{source_label(f.name, p.label)}]" in shown
                    ],
                },
            )
        )
    await session.flush()
    return given
