"""Two-factor recovery codes: the way back in when the phone with the authenticator app is lost.

* After switching two-factor on, the person creates 10 one-time codes and keeps them safe.
* At the sign-in code step they can type one of these instead. That switches two-factor OFF for
  their account (the factors are removed in Supabase), so they can sign in and set it up again
  on a new phone. All their remaining codes are then cancelled.
* If the codes are lost too, an operator can reset two-factor after checking the person's
  identity: `python -m c2c_api.cli reset-mfa --email ...` (see SECURITY.md).
"""

import base64
import hashlib
import re
import secrets
from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text

from c2c_api.core import audit, ratelimit, supabase_admin
from c2c_api.core.deps import Actor, get_actor, get_actor_before_mfa, require_mfa
from c2c_api.core.errors import AppError, Conflict
from c2c_api.modules.identity.router import ensure_user

router = APIRouter(prefix="/v1/me/mfa", tags=["identity"])

CODE_COUNT = 10


class InvalidRecoveryCode(AppError):
    status_code = 400
    code = "invalid_recovery_code"


def new_code() -> str:
    """80 random bits as 16 base32 characters, shown as XXXX-XXXX-XXXX-XXXX."""
    raw = base64.b32encode(secrets.token_bytes(10)).decode()
    return "-".join(raw[i : i + 4] for i in range(0, 16, 4))


def normalise(code: str) -> str:
    return re.sub(r"[^A-Z2-7]", "", code.upper())


def code_hash(code: str) -> bytes:
    return hashlib.sha256(normalise(code).encode()).digest()


class CodesStatus(BaseModel):
    remaining: int
    created_at: datetime | None


class NewCodes(BaseModel):
    codes: list[str]


class RecoverIn(BaseModel):
    code: str = Field(min_length=1, max_length=64)


class RecoverOut(BaseModel):
    factors_removed: int


@router.get("/recovery-codes", response_model=CodesStatus)
async def recovery_codes_status(actor: Actor = Depends(get_actor)) -> CodesStatus:
    row = (
        await actor.session.execute(
            text(
                "SELECT count(*) FILTER (WHERE used_at IS NULL), max(created_at) "
                "FROM c2c.mfa_recovery_codes WHERE user_id = :uid"
            ),
            {"uid": actor.user.id},
        )
    ).one()
    return CodesStatus(remaining=row[0] or 0, created_at=row[1])


@router.post("/recovery-codes", response_model=NewCodes)
async def create_recovery_codes(actor: Actor = Depends(get_actor)) -> NewCodes:
    """Replaces any earlier codes. Shown once: only hashes are kept."""
    require_mfa(actor)
    await ratelimit.check(ratelimit.MFA_CODES_CREATE, str(actor.user.id))
    if not (await actor.session.execute(text("SELECT c2c.current_user_has_mfa()"))).scalar():
        raise Conflict("Switch on two-factor sign-in first.")
    await ensure_user(actor)
    codes = [new_code() for _ in range(CODE_COUNT)]
    await actor.session.execute(text("DELETE FROM c2c.mfa_recovery_codes WHERE user_id = :uid"), {"uid": actor.user.id})
    await actor.session.execute(
        text("INSERT INTO c2c.mfa_recovery_codes (user_id, code_hash) VALUES (:uid, :h)"),
        [{"uid": actor.user.id, "h": code_hash(c)} for c in codes],
    )
    await audit.record(actor, "mfa.recovery_codes_created", target_type="user", target_id=actor.user.id)
    await actor.session.commit()
    return NewCodes(codes=codes)


@router.delete("/recovery-codes", status_code=204)
async def delete_recovery_codes(actor: Actor = Depends(get_actor)) -> None:
    """Called after someone switches two-factor off themselves, so old codes cannot linger and
    later switch off a new set-up. (While two-factor is on, get_actor already demands aal2.)"""
    await actor.session.execute(text("DELETE FROM c2c.mfa_recovery_codes WHERE user_id = :uid"), {"uid": actor.user.id})
    await actor.session.commit()


@router.post("/recover", response_model=RecoverOut)
async def recover_with_code(body: RecoverIn, actor: Actor = Depends(get_actor_before_mfa)) -> RecoverOut:
    """Password-signed-in person, past the code step with a recovery code: switch two-factor off."""
    await ratelimit.check(ratelimit.MFA_RECOVER, str(actor.user.id))
    used = (
        await actor.session.execute(
            text(
                "UPDATE c2c.mfa_recovery_codes SET used_at = now() "
                "WHERE user_id = :uid AND code_hash = :h AND used_at IS NULL RETURNING id"
            ),
            {"uid": actor.user.id, "h": code_hash(body.code)},
        )
    ).scalar_one_or_none()
    if used is None:
        await audit.record(actor, "mfa.recovery_failed", target_type="user", target_id=actor.user.id)
        await actor.session.commit()
        raise InvalidRecoveryCode("That recovery code is not valid or was already used.")
    # Remove the factors before committing: if Supabase cannot be reached, the code stays unused.
    removed = await supabase_admin.remove_mfa_factors(actor.user.id)
    await actor.session.execute(text("DELETE FROM c2c.mfa_recovery_codes WHERE user_id = :uid"), {"uid": actor.user.id})
    await audit.record(
        actor, "mfa.recovery_used", target_type="user", target_id=actor.user.id, metadata={"factors_removed": removed}
    )
    await actor.session.commit()
    return RecoverOut(factors_removed=removed)
