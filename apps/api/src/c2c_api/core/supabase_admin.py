"""The few Supabase Auth admin calls the API needs (with the secret key, server-side only).

Only used to switch two-factor sign-in off for ONE user: when that user redeems a recovery code,
or when an operator resets it after verifying the person's identity (SECURITY.md).
"""

from uuid import UUID

import httpx

from c2c_api.core.config import get_settings
from c2c_api.core.errors import AppError


class AuthAdminUnavailable(AppError):
    status_code = 503
    code = "auth_admin_unavailable"


async def remove_mfa_factors(user_id: UUID, *, base_url: str | None = None, key: str | None = None) -> int:
    """Delete every two-factor factor of the user. Returns how many were removed."""
    settings = get_settings()
    base = (base_url or settings.supabase_url).rstrip("/")
    secret = key or (settings.supabase_secret_key.get_secret_value() if settings.supabase_secret_key else None)
    if not secret:
        raise AuthAdminUnavailable("Two-factor recovery is not configured on this server.")
    headers = {"apikey": secret, "Authorization": f"Bearer {secret}"}
    async with httpx.AsyncClient(base_url=f"{base}/auth/v1", headers=headers, timeout=10) as http:
        try:
            r = await http.get(f"/admin/users/{user_id}/factors")
            r.raise_for_status()
            factors = r.json()
            factors = factors.get("factors", []) if isinstance(factors, dict) else factors
            for factor in factors:
                d = await http.delete(f"/admin/users/{user_id}/factors/{factor['id']}")
                d.raise_for_status()
        except httpx.HTTPError as exc:
            raise AuthAdminUnavailable("Could not reach the sign-in service. Please try again.") from exc
    return len(factors)
