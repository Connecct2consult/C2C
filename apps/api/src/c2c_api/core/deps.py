"""Request dependencies: authenticated actor, verified organisation context, permission guards."""

from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from c2c_api.core.db import get_sessionmaker, set_org_context, set_user_context
from c2c_api.core.errors import Forbidden, MfaRequired, NotFound, Unauthorized
from c2c_api.core.security import AuthenticatedUser, get_current_user
from c2c_api.db.models import Organization, OrganizationMember, Permission, Role, RolePermission


async def get_session() -> AsyncIterator[AsyncSession]:
    """One session per request. Writes must call `await session.commit()` explicitly at the end;
    anything not committed is rolled back when the session closes."""
    async with get_sessionmaker()() as session:
        try:
            yield session
        except BaseException:
            await session.rollback()
            raise


@dataclass(slots=True)
class Actor:
    user: AuthenticatedUser
    session: AsyncSession
    request: Request


async def get_actor(
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Actor:
    actor = await get_actor_before_mfa(request, user, session)
    # Someone who switched on two-factor sign-in must not be usable with a password alone
    # (e.g. a stolen password): refuse sessions that have not passed the second step.
    if not user.mfa_verified and (await session.execute(text("SELECT c2c.current_user_has_mfa()"))).scalar():
        raise MfaRequired("Enter the code from your authenticator app to continue.")
    return actor


async def get_actor_before_mfa(
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Actor:
    """Signed in with a password, two-factor step NOT required. Only for the endpoint that lets
    someone recover from a lost phone with a recovery code. Never use it for anything else."""
    from c2c_api.core import ratelimit  # local import: ratelimit depends on security, not on deps

    await ratelimit.check(ratelimit.GLOBAL, str(user.id))
    await set_user_context(session, user.id)
    # A token stays valid until it expires even after sign-out; sign-out deletes the Supabase
    # session, so refuse tokens whose session is gone. Supabase puts session_id in every user
    # token; a token without one has nothing to check.
    if user.session_id is not None:
        active = await session.execute(
            text("SELECT c2c.current_session_is_active(CAST(:sid AS uuid))"), {"sid": str(user.session_id)}
        )
        if not active.scalar():
            raise Unauthorized("You have signed out. Please sign in again.")
    return Actor(user=user, session=session, request=request)


def require_mfa(actor: Actor) -> None:
    """For high-risk actions (deleting an organisation, C2C staff tools): the session itself must
    have passed two-factor sign-in, whether or not the person has set it up yet."""
    if not actor.user.mfa_verified:
        raise MfaRequired("Two-factor sign-in is required for this action.")


@dataclass(slots=True)
class OrgContext:
    actor: Actor
    org_id: UUID
    member_id: UUID
    role_key: str
    permissions: frozenset[str]

    @property
    def session(self) -> AsyncSession:
        return self.actor.session


async def load_permissions(session: AsyncSession, role_id: UUID) -> frozenset[str]:
    rows = await session.execute(
        select(Permission.key)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .where(RolePermission.role_id == role_id)
    )
    return frozenset(rows.scalars().all())


async def get_org_context(org_id: UUID, actor: Actor = Depends(get_actor)) -> OrgContext:
    """Never trusts the org id from the client: it must match an active membership of the
    authenticated user. Non-members get 404 so the organisation's existence is not disclosed."""
    session = actor.session
    await set_org_context(session, org_id)
    row = (
        await session.execute(
            select(OrganizationMember.id, OrganizationMember.role_id, Role.key)
            .join(Role, Role.id == OrganizationMember.role_id)
            .join(Organization, Organization.id == OrganizationMember.org_id)
            .where(
                OrganizationMember.org_id == org_id,
                OrganizationMember.user_id == actor.user.id,
                OrganizationMember.status == "active",
                Organization.deleted_at.is_(None),
            )
        )
    ).one_or_none()
    if row is None:
        raise NotFound("Organization not found")
    member_id, role_id, role_key = row
    return OrgContext(
        actor=actor,
        org_id=org_id,
        member_id=member_id,
        role_key=role_key,
        permissions=await load_permissions(session, role_id),
    )


def require(permission: str) -> Callable[..., Awaitable[OrgContext]]:
    async def _guard(ctx: OrgContext = Depends(get_org_context)) -> OrgContext:
        if permission not in ctx.permissions:
            raise Forbidden(f"Missing permission: {permission}")
        return ctx

    return _guard
