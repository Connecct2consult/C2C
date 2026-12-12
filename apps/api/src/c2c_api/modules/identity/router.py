from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from c2c_api.core.deps import Actor, get_actor
from c2c_api.db.models import Organization, OrganizationMember, Role, User

router = APIRouter(prefix="/v1", tags=["identity"])


class MembershipOut(BaseModel):
    org_id: str
    org_name: str
    org_slug: str
    role: str


class MeOut(BaseModel):
    id: str
    email: str
    display_name: str | None
    locale: str
    memberships: list[MembershipOut]


async def ensure_user(actor: Actor) -> None:
    """Mirror the Supabase identity into c2c.users (id = auth uid). Idempotent."""
    stmt = insert(User).values(id=actor.user.id, email=actor.user.email)
    stmt = stmt.on_conflict_do_update(
        index_elements=[User.id],
        set_={"email": stmt.excluded.email},
        where=User.email != stmt.excluded.email,
    )
    await actor.session.execute(stmt)


@router.get("/me", response_model=MeOut)
async def me(actor: Actor = Depends(get_actor)) -> MeOut:
    await ensure_user(actor)
    user = (await actor.session.execute(select(User).where(User.id == actor.user.id))).scalar_one()
    rows = (
        await actor.session.execute(
            select(Organization.id, Organization.name, Organization.slug, Role.key)
            .join(OrganizationMember, OrganizationMember.org_id == Organization.id)
            .join(Role, Role.id == OrganizationMember.role_id)
            .where(
                OrganizationMember.user_id == actor.user.id,
                OrganizationMember.status == "active",
                Organization.deleted_at.is_(None),
            )
            .order_by(Organization.name)
        )
    ).all()
    await actor.session.commit()
    return MeOut(
        id=str(user.id),
        email=user.email,
        display_name=user.display_name,
        locale=user.locale,
        memberships=[MembershipOut(org_id=str(i), org_name=n, org_slug=s, role=r) for i, n, s, r in rows],
    )
