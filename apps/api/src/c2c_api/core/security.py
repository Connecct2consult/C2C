"""Supabase JWT verification. The API trusts only tokens it can verify cryptographically."""

from dataclasses import dataclass
from functools import lru_cache
from uuid import UUID

import anyio
import jwt
from fastapi import Request
from jwt.types import Options

from c2c_api.core.config import Settings, get_settings
from c2c_api.core.errors import Unauthorized

_ASYMMETRIC_ALGS = ["RS256", "ES256", "EdDSA"]


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    id: UUID
    email: str
    claims: dict

    @property
    def aal(self) -> str:
        """Supabase "authenticator assurance level": aal1 = password only, aal2 = password plus a
        verified second factor in this session."""
        value = self.claims.get("aal")
        return value if value in ("aal1", "aal2") else "aal1"

    @property
    def mfa_verified(self) -> bool:
        return self.aal == "aal2"

    @property
    def session_id(self) -> UUID | None:
        """The Supabase sign-in session this token belongs to. Signing out deletes that session,
        so the API checks it still exists (core/deps.py)."""
        try:
            return UUID(str(self.claims["session_id"]))
        except (KeyError, ValueError):
            return None


@lru_cache
def _jwks_client(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(url, cache_keys=True, lifespan=600)


async def verify_token(token: str, settings: Settings) -> AuthenticatedUser:
    options: Options = {"require": ["exp", "sub", "aud", "iss"]}
    try:
        if settings.supabase_jwt_secret is not None:
            claims = jwt.decode(
                token,
                settings.supabase_jwt_secret.get_secret_value(),
                algorithms=["HS256"],
                audience=settings.supabase_jwt_audience,
                issuer=settings.supabase_issuer,
                options=options,
            )
        else:
            client = _jwks_client(settings.supabase_jwks_url)
            signing_key = await anyio.to_thread.run_sync(client.get_signing_key_from_jwt, token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=_ASYMMETRIC_ALGS,
                audience=settings.supabase_jwt_audience,
                issuer=settings.supabase_issuer,
                options=options,
            )
    except jwt.PyJWTError as exc:
        raise Unauthorized("Invalid or expired token") from exc

    try:
        user_id = UUID(str(claims["sub"]))
    except ValueError as exc:
        raise Unauthorized("Invalid token subject") from exc
    email = claims.get("email")
    if not isinstance(email, str) or not email:
        raise Unauthorized("Token has no email claim")
    return AuthenticatedUser(id=user_id, email=email.lower(), claims=claims)


async def get_current_user(request: Request) -> AuthenticatedUser:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise Unauthorized("Missing bearer token")
    return await verify_token(token.strip(), get_settings())
