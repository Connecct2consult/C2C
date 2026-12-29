"""What a company calls its AI employees (migration 0043), and putting those names into what people
read. The AI itself only knows the job titles ("Finance AI"): names go in when text is shown, so
renaming someone changes earlier answers too and never touches the AI's instructions.

A name is always shown with the job title, which says "AI": an AI employee never passes for a person.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal, get_args
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from c2c_api.db.models import Agent, AgentProfile

# docs/PRODUCT_DIRECTION.md. The face has the same key as the person it was drawn for.
DEFAULT_NAMES = {
    "executive": "Adam",
    "business_analyst": "Maya",
    "marketing": "Sarah",
    "finance": "David",
    "fpa": "Omar",
    "sales": "Emma",
}
# "maya-2" is Maya's second look. The web app has the same list (lib/faces.ts).
Face = Literal[
    "adam", "maya", "sarah", "david", "omar", "emma",
    "adam-2", "maya-2", "sarah-2", "david-2", "omar-2", "emma-2",
]  # fmt: skip
FACES: tuple[str, ...] = get_args(Face)
NAME_MIN, NAME_MAX = 2, 30
# Letters and marks that show nothing: a name made of them would be blank, or look like another name.
_INVISIBLE = re.compile("[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u3164\uffa0\ufe00-\ufe0f\U000e0100-\U000e01ef]")
_LOOKALIKE = {"LATIN", "CYRILLIC", "GREEK"}  # alphabets that share letter shapes


@dataclass(frozen=True, slots=True)
class Coming:
    title: str
    description: str


# Shown as "Coming soon" until the AI employee is in the registry and active (E5-8).
COMING_SOON = {"sales": Coming("Sales AI", "Leads, follow-ups, proposals and assistant work.")}


@dataclass(frozen=True, slots=True)
class Employee:
    key: str
    name: str
    title: str  # the job title, as the AI knows it
    description: str
    kind: str
    face: str
    active: bool
    renamed: bool

    @property
    def full(self) -> str:
        return f"{self.name} ({self.title})"


Staff = dict[str, Employee]


def default_name(key: str, title: str) -> str:
    return DEFAULT_NAMES.get(key, title)


def default_face(key: str) -> str:
    name = DEFAULT_NAMES.get(key, "").lower()
    return name if name in FACES else FACES[0]


async def load(session: AsyncSession, org_id: UUID) -> Staff:
    """Every AI employee in the registry, with this company's names. Includes ones no longer
    active, because earlier answers still show them."""
    rows = await session.execute(
        select(Agent.key, Agent.name, Agent.description, Agent.kind, Agent.active, AgentProfile.name, AgentProfile.face)
        .outerjoin(AgentProfile, (AgentProfile.agent_key == Agent.key) & (AgentProfile.org_id == org_id))
        .order_by(Agent.kind, Agent.name)
    )
    return {
        key: Employee(
            key=key,
            name=name or default_name(key, title),
            title=title,
            description=description,
            kind=kind,
            face=face or default_face(key),
            active=active,
            renamed=name is not None,
        )
        for key, title, description, kind, active, name, face in rows
    }


def clean_name(raw: str) -> str:
    """The name as it is kept: one line, single spaces. Raises ValueError with what is wrong.
    Letters (of any language), spaces, hyphens and apostrophes only, so a name can never be a link,
    a formula, page code or Markdown wherever it is shown."""
    name = re.sub(r" +", " ", unicodedata.normalize("NFC", raw)).strip().replace("\u2019", "'")
    if not NAME_MIN <= len(name) <= NAME_MAX:
        raise ValueError(f"Use {NAME_MIN} to {NAME_MAX} characters")
    if not all(c in " -'" or unicodedata.category(c)[0] in "LM" for c in name):
        raise ValueError("Use letters, spaces, hyphens and apostrophes only")
    if unicodedata.category(name[0])[0] != "L":
        raise ValueError("Start the name with a letter")
    if _INVISIBLE.search(name) or re.search(r"[-']{2}", name):
        raise ValueError("Use letters, spaces, hyphens and apostrophes only")
    if any(all(unicodedata.category(c)[0] == "M" for c in name[i : i + 3]) for i in range(len(name) - 2)):
        raise ValueError("Use at most two accents on a letter")
    if len(_LOOKALIKE & {unicodedata.name(c, "").split(" ")[0] for c in name}) > 1:
        raise ValueError("Use letters of one alphabet")
    return name


def same(name: str) -> str:
    """For comparing names: letter case and wide or styled letters make no difference."""
    return unicodedata.normalize("NFKC", name).casefold()


def _titles(staff: Staff, *, article: bool) -> re.Pattern[str]:
    names = sorted({re.escape(e.title) for e in staff.values()}, key=len, reverse=True)
    return re.compile(rf"{'(?:The |the )?' if article else ''}\b({'|'.join(names)})\b")


def in_message(message: str, staff: Staff, *, times: int = 0) -> str:
    """The app's own sentences about the team (progress, errors): "Finance AI finished." becomes
    "David (Finance AI) finished." ``times``: at most so many replacements (0 = all)."""
    if not staff:
        return message
    by_title = {e.title: e.full for e in staff.values()}
    return _titles(staff, article=True).sub(lambda m: by_title[m[1]], message, count=times)


_SIGN_OFF = re.compile(r"(?m)^(\W*Prepared by )(.+)$")


def in_answer(answer: str, staff: Staff) -> str:
    """An AI answer: only its last "Prepared by ..." line is changed, never the answer itself."""
    lines = list(_SIGN_OFF.finditer(answer))
    if not lines or not staff:
        return answer
    last = lines[-1]
    by_title = {e.title: e.full for e in staff.values()}
    who = _titles(staff, article=False).sub(lambda m: by_title[m[1]], last[2])
    return answer[: last.start(2)] + who + answer[last.end(2) :]
