"""My team: a company's AI employees with their names, faces and what they are doing (migration 0043).

Everyone who may see AI requests sees the team; owners and admins (``settings.manage``) rename an
employee or give it another face. A person's own requests are read from the tasks themselves; about
a colleague's request this only says that there is one (``c2c.team_activity``).
"""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import AfterValidator, BaseModel, ConfigDict
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert

from c2c_api.core import audit
from c2c_api.core.deps import OrgContext, require
from c2c_api.core.errors import Conflict, NotFound
from c2c_api.db.models import AgentProfile
from c2c_api.modules.team import names

router = APIRouter(prefix="/v1/orgs/{org_id}/team", tags=["team"])

READ = Depends(require("tasks.read"))
MANAGE = Depends(require("settings.manage"))


class ColleagueWork(BaseModel):
    """The newest work for someone else in the company. Requests are private: nothing else is told."""

    state: Literal["working", "next", "done"]
    asked_at: datetime


class TeamMemberOut(BaseModel):
    key: str
    name: str
    title: str
    description: str
    kind: str
    face: str
    ready: bool  # false: coming soon
    renamed: bool
    finished_this_week: int  # requests of the whole company, last 7 days
    colleague: ColleagueWork | None = None


class TeamMemberIn(BaseModel):
    """Only what is sent changes; null goes back to the default."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, AfterValidator(names.clean_name)] | None = None
    face: names.Face | None = None


def _out(e: names.Employee, finished: int = 0, colleague: ColleagueWork | None = None) -> TeamMemberOut:
    return TeamMemberOut(
        key=e.key,
        name=e.name,
        title=e.title,
        description=e.description,
        kind=e.kind,
        face=e.face,
        ready=e.active,
        renamed=e.renamed,
        finished_this_week=finished,
        colleague=colleague,
    )


@router.get("", response_model=list[TeamMemberOut])
async def get_team(ctx: OrgContext = READ) -> list[TeamMemberOut]:
    staff = await names.load(ctx.session, ctx.org_id)
    activity = {r.agent_key: r for r in await ctx.session.execute(text("SELECT * FROM c2c.team_activity()"))}
    out = []
    for e in staff.values():
        if not e.active:
            continue
        a = activity.get(e.key)
        colleague = None
        if a and a.colleague_state:
            colleague = ColleagueWork(state=a.colleague_state, asked_at=a.colleague_asked_at)
        out.append(_out(e, a.finished_this_week if a else 0, colleague))
    for key, soon in names.COMING_SOON.items():
        if key not in staff or not staff[key].active:
            out.append(
                TeamMemberOut(
                    key=key,
                    name=names.default_name(key, soon.title),
                    title=soon.title,
                    description=soon.description,
                    kind="specialist",
                    face=names.default_face(key),
                    ready=False,
                    renamed=False,
                    finished_this_week=0,
                )  # fmt: skip
            )
    return out


@router.patch("/{key}", response_model=TeamMemberOut)
async def update_member(key: str, body: TeamMemberIn, ctx: OrgContext = MANAGE) -> TeamMemberOut:
    # One change at a time per company, so two people cannot give two employees the same name at once.
    await ctx.session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": f"team:{ctx.org_id}"}
    )
    staff = await names.load(ctx.session, ctx.org_id)
    before = staff.get(key)
    if before is None or not before.active:
        raise NotFound("AI employee not found")
    wanted = body.model_dump(exclude_unset=True)
    if "name" in wanted:
        shown = wanted["name"] or names.default_name(key, before.title)
        soon = {k: s.title for k, s in names.COMING_SOON.items() if k not in staff}
        # Nobody else's name, and no job title: "Executive AI (Finance AI)" would mislead.
        taken = [e.name for e in staff.values() if e.key != key] + [e.title for e in staff.values()]
        taken += [names.default_name(k, title) for k, title in soon.items()] + list(soon.values())
        if names.same(shown) in map(names.same, taken):
            raise Conflict("Another AI employee already has this name")
        if shown == names.default_name(key, before.title):
            wanted["name"] = None
    if wanted.get("face") == names.default_face(key):
        wanted["face"] = None
    if wanted:
        values = {**wanted, "updated_by": ctx.actor.user.id}
        await ctx.session.execute(
            insert(AgentProfile)
            .values(org_id=ctx.org_id, agent_key=key, **values)
            .on_conflict_do_update(index_elements=["org_id", "agent_key"], set_=values)
        )
    after = (await names.load(ctx.session, ctx.org_id))[key]
    changes = {
        field: {"from": getattr(before, field), "to": getattr(after, field)}
        for field in ("name", "face")
        if getattr(before, field) != getattr(after, field)
    }
    if changes:
        await audit.record(
            ctx.actor, "ai_employee.update", org_id=ctx.org_id, target_type="ai_employee", target_id=key,
            metadata=changes,
        )  # fmt: skip
    await ctx.session.commit()
    return _out(after)
