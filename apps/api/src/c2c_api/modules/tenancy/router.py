"""Organisations, members and invitations (Phase 1)."""

import hashlib
import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from c2c_api.core import audit, notify
from c2c_api.core.config import get_settings
from c2c_api.core.db import set_org_context
from c2c_api.core.deps import Actor, OrgContext, get_actor, load_permissions, require, require_mfa
from c2c_api.core.errors import AppError, Conflict, Forbidden, NotFound
from c2c_api.core.permissions import OWNER_ROLE
from c2c_api.core.ratelimit import INVITE_ACCEPT, INVITE_CREATE, ORG_CREATE, rate_limit
from c2c_api.db.models import Invitation, Organization, OrganizationMember, Role, User
from c2c_api.modules.identity.router import ensure_user

router = APIRouter(prefix="/v1", tags=["organizations"])


# ---------- schemas ----------
class OrgCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)


class OrgUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=200)


class OrgDelete(BaseModel):
    confirm_name: str = Field(description="Must equal the organisation's current name")


class OrgOut(BaseModel):
    id: str
    name: str
    slug: str
    role: str | None = None


class MemberOut(BaseModel):
    id: str
    user_id: str
    email: str
    display_name: str | None
    role: str
    status: str


class InviteCreate(BaseModel):
    email: EmailStr
    role: str


class InviteOut(BaseModel):
    id: str
    email: str
    role: str
    expires_at: datetime
    accept_url: str | None = None  # returned once, at creation only
    delivery: str = "manual"  # email delivery is pending integration (Phase 9)


class InviteAccept(BaseModel):
    token: str = Field(min_length=20, max_length=200)


class RoleChange(BaseModel):
    role: str


# ---------- helpers ----------
def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "org"
    return f"{base}-{secrets.token_hex(3)}"


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def _org_role(session: AsyncSession, key: str) -> Role:
    role = (
        await session.execute(select(Role).where(Role.key == key, Role.scope == "organization"))
    ).scalar_one_or_none()
    if role is None:
        raise AppError(f"Unknown organization role: {key}", code="invalid_role")
    return role


async def _ensure_no_escalation(ctx: OrgContext, role: Role) -> None:
    """You may only grant a role whose permissions you hold yourself."""
    granted = await load_permissions(ctx.session, role.id)
    if not granted <= ctx.permissions:
        raise Forbidden("Cannot grant a role with permissions you do not have")


async def _owner_count(ctx: OrgContext) -> int:
    return (
        await ctx.session.execute(
            select(func.count())
            .select_from(OrganizationMember)
            .join(Role, Role.id == OrganizationMember.role_id)
            .where(
                OrganizationMember.org_id == ctx.org_id,
                Role.key == OWNER_ROLE,
                OrganizationMember.status == "active",
            )
        )
    ).scalar_one()


async def _get_member(ctx: OrgContext, member_id: uuid.UUID) -> tuple[OrganizationMember, str]:
    row = (
        await ctx.session.execute(
            select(OrganizationMember, Role.key)
            .join(Role, Role.id == OrganizationMember.role_id)
            .where(OrganizationMember.id == member_id, OrganizationMember.org_id == ctx.org_id)
        )
    ).one_or_none()
    if row is None:
        raise NotFound("Member not found")
    return row[0], row[1]


# ---------- organisations ----------
@router.post(
    "/orgs",
    response_model=OrgOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(ORG_CREATE))],
)
async def create_org(body: OrgCreate, actor: Actor = Depends(get_actor)) -> OrgOut:
    await ensure_user(actor)
    org_id = uuid.uuid4()
    await set_org_context(actor.session, org_id)
    org = Organization(id=org_id, name=body.name.strip(), slug=_slugify(body.name), created_by=actor.user.id)
    actor.session.add(org)
    await actor.session.flush()
    owner = await _org_role(actor.session, OWNER_ROLE)
    actor.session.add(OrganizationMember(org_id=org_id, user_id=actor.user.id, role_id=owner.id))
    await actor.session.flush()
    await audit.record(actor, "org.created", org_id=org_id, target_type="organization", target_id=org_id)
    await actor.session.commit()
    return OrgOut(id=str(org_id), name=org.name, slug=org.slug, role=OWNER_ROLE)


@router.get("/orgs", response_model=list[OrgOut])
async def list_my_orgs(actor: Actor = Depends(get_actor)) -> list[OrgOut]:
    rows = (
        await actor.session.execute(
            select(Organization, Role.key)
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
    return [OrgOut(id=str(o.id), name=o.name, slug=o.slug, role=r) for o, r in rows]


@router.get("/orgs/{org_id}", response_model=OrgOut)
async def get_org(ctx: OrgContext = Depends(require("org.read"))) -> OrgOut:
    org = (await ctx.session.execute(select(Organization).where(Organization.id == ctx.org_id))).scalar_one()
    return OrgOut(id=str(org.id), name=org.name, slug=org.slug, role=ctx.role_key)


@router.patch("/orgs/{org_id}", response_model=OrgOut)
async def rename_org(body: OrgUpdate, ctx: OrgContext = Depends(require("org.update"))) -> OrgOut:
    org = (await ctx.session.execute(select(Organization).where(Organization.id == ctx.org_id))).scalar_one()
    old, new = org.name, body.name.strip()
    if new != old:
        # Core UPDATE without RETURNING; the DB trigger re-checks org.update.
        await ctx.session.execute(update(Organization).where(Organization.id == ctx.org_id).values(name=new))
        await audit.record(
            ctx.actor,
            "org.renamed",
            org_id=ctx.org_id,
            target_type="organization",
            target_id=ctx.org_id,
            metadata={"from": old, "to": new},
        )
    await ctx.session.commit()
    return OrgOut(id=str(org.id), name=new, slug=org.slug, role=ctx.role_key)


@router.delete("/orgs/{org_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_org(body: OrgDelete, ctx: OrgContext = Depends(require("org.delete"))) -> None:
    """Soft delete: the organisation and all its data become inaccessible to every member at once.
    Rows are kept (recovery and legal retention); restoring is an operator task, not an API call.
    Needs a two-factor session (D-27)."""
    require_mfa(ctx.actor)
    org = (await ctx.session.execute(select(Organization).where(Organization.id == ctx.org_id))).scalar_one()
    if body.confirm_name.strip() != org.name:
        raise AppError("Type the organization name exactly to confirm", code="confirmation_mismatch")
    await audit.record(ctx.actor, "org.deleted", org_id=ctx.org_id, target_type="organization", target_id=ctx.org_id)
    await ctx.session.execute(update(Organization).where(Organization.id == ctx.org_id).values(deleted_at=func.now()))
    await ctx.session.commit()


# ---------- members ----------
@router.get("/orgs/{org_id}/members", response_model=list[MemberOut])
async def list_members(ctx: OrgContext = Depends(require("members.read"))) -> list[MemberOut]:
    rows = (
        await ctx.session.execute(
            select(OrganizationMember, User.email, User.display_name, Role.key)
            .join(User, User.id == OrganizationMember.user_id)
            .join(Role, Role.id == OrganizationMember.role_id)
            .where(OrganizationMember.org_id == ctx.org_id)
            .order_by(User.email)
        )
    ).all()
    return [
        MemberOut(id=str(m.id), user_id=str(m.user_id), email=e, display_name=d, role=r, status=m.status)
        for m, e, d, r in rows
    ]


@router.patch("/orgs/{org_id}/members/{member_id}", response_model=MemberOut)
async def change_member_role(
    member_id: uuid.UUID, body: RoleChange, ctx: OrgContext = Depends(require("members.manage_roles"))
) -> MemberOut:
    member, current_role = await _get_member(ctx, member_id)
    new_role = await _org_role(ctx.session, body.role)
    await _ensure_no_escalation(ctx, new_role)
    if current_role == OWNER_ROLE and new_role.key != OWNER_ROLE and await _owner_count(ctx) <= 1:
        raise Conflict("An organization must keep at least one owner")
    member.role_id = new_role.id
    await ctx.session.flush()
    await audit.record(
        ctx.actor,
        "member.role_changed",
        org_id=ctx.org_id,
        target_type="member",
        target_id=member.id,
        metadata={"from": current_role, "to": new_role.key},
    )
    if new_role.key != current_role:
        await notify.org(
            ctx.session, ctx.org_id, "member.role", permission="org.read", detail=new_role.key, only_user=member.user_id
        )
    user = (await ctx.session.execute(select(User).where(User.id == member.user_id))).scalar_one()
    await ctx.session.commit()
    return MemberOut(
        id=str(member.id),
        user_id=str(member.user_id),
        email=user.email,
        display_name=user.display_name,
        role=new_role.key,
        status=member.status,
    )


@router.delete("/orgs/{org_id}/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(member_id: uuid.UUID, ctx: OrgContext = Depends(require("org.read"))) -> None:
    member, role_key = await _get_member(ctx, member_id)
    is_self = member.user_id == ctx.actor.user.id
    if not is_self and "members.remove" not in ctx.permissions:
        raise Forbidden("Missing permission: members.remove")
    if role_key == OWNER_ROLE and await _owner_count(ctx) <= 1:
        raise Conflict("An organization must keep at least one owner")
    await audit.record(
        ctx.actor,
        "member.left" if is_self else "member.removed",
        org_id=ctx.org_id,
        target_type="member",
        target_id=member.id,
        metadata={"user_id": str(member.user_id), "role": role_key},
    )
    await ctx.session.delete(member)
    await ctx.session.commit()


# ---------- invitations ----------
@router.post(
    "/orgs/{org_id}/invitations",
    response_model=InviteOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(INVITE_CREATE))],
)
async def create_invitation(body: InviteCreate, ctx: OrgContext = Depends(require("members.invite"))) -> InviteOut:
    role = await _org_role(ctx.session, body.role)
    await _ensure_no_escalation(ctx, role)
    settings = get_settings()
    token = secrets.token_urlsafe(32)
    inv = Invitation(
        org_id=ctx.org_id,
        email=str(body.email).lower(),
        role_id=role.id,
        token_hash=_hash_token(token),
        invited_by=ctx.actor.user.id,
        expires_at=datetime.now(UTC) + timedelta(hours=settings.invitation_ttl_hours),
    )
    ctx.session.add(inv)
    await ctx.session.flush()
    await audit.record(
        ctx.actor,
        "invitation.created",
        org_id=ctx.org_id,
        target_type="invitation",
        target_id=inv.id,
        metadata={"email": inv.email, "role": role.key},
    )
    await ctx.session.commit()
    return InviteOut(
        id=str(inv.id),
        email=inv.email,
        role=role.key,
        expires_at=inv.expires_at,
        accept_url=f"{settings.web_base_url}/invite/{token}",
    )


@router.delete("/orgs/{org_id}/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_invitation(invitation_id: uuid.UUID, ctx: OrgContext = Depends(require("members.invite"))) -> None:
    inv = (
        await ctx.session.execute(
            select(Invitation).where(Invitation.id == invitation_id, Invitation.org_id == ctx.org_id)
        )
    ).scalar_one_or_none()
    if inv is None or inv.accepted_at is not None:
        raise NotFound("Invitation not found")
    inv.revoked_at = datetime.now(UTC)
    await audit.record(ctx.actor, "invitation.revoked", org_id=ctx.org_id, target_type="invitation", target_id=inv.id)
    await ctx.session.commit()


@router.post("/invitations/accept", response_model=OrgOut, dependencies=[Depends(rate_limit(INVITE_ACCEPT))])
async def accept_invitation(body: InviteAccept, actor: Actor = Depends(get_actor)) -> OrgOut:
    """Validated inside the database (c2c.accept_invitation): token, expiry, revocation, and that
    the invitation email matches the signed-in user's email."""
    await ensure_user(actor)
    try:
        org_id = (
            await actor.session.execute(text("SELECT c2c.accept_invitation(:h)"), {"h": _hash_token(body.token)})
        ).scalar_one()
    except DBAPIError as exc:
        if "invalid_invitation" in str(exc.orig):
            raise NotFound("Invitation is invalid, expired or for a different email") from exc
        raise
    await set_org_context(actor.session, org_id)
    await audit.record(actor, "invitation.accepted", org_id=org_id, target_type="organization", target_id=org_id)
    org, role_key = (
        await actor.session.execute(
            select(Organization, Role.key)
            .join(OrganizationMember, OrganizationMember.org_id == Organization.id)
            .join(Role, Role.id == OrganizationMember.role_id)
            .where(Organization.id == org_id, OrganizationMember.user_id == actor.user.id)
        )
    ).one()
    await actor.session.commit()
    return OrgOut(id=str(org.id), name=org.name, slug=org.slug, role=role_key)
