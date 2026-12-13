from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from c2c_api.core.deps import Actor, get_actor, load_permissions
from c2c_api.db.models import Organization, OrganizationMember, PlatformRoleAssignment, Role, User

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
    platform_role: str | None = None
    platform_permissions: list[str] = []
    mfa_verified: bool = False  # this session passed two-factor sign-in (aal2)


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
    platform = (
        await actor.session.execute(
            select(Role.id, Role.key)
            .join(PlatformRoleAssignment, PlatformRoleAssignment.role_id == Role.id)
            .where(PlatformRoleAssignment.user_id == actor.user.id)
        )
    ).one_or_none()
    platform_perms = sorted(await load_permissions(actor.session, platform[0])) if platform else []
    await actor.session.commit()
    return MeOut(
        platform_role=platform[1] if platform else None,
        platform_permissions=platform_perms,
        mfa_verified=actor.user.mfa_verified,
        id=str(user.id),
        email=user.email,
        display_name=user.display_name,
        locale=user.locale,
        memberships=[MembershipOut(org_id=str(i), org_name=n, org_slug=s, role=r) for i, n, s, r in rows],
    )
