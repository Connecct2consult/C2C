"""Unit tests that need no database."""

import uuid

import pytest

from c2c_api.core.permissions import PERMISSIONS, ROLES, Scope
from tests.conftest import make_token

# ---------- permission catalogue (spec Part 9) ----------


def test_role_permissions_exist_and_match_scope() -> None:
    for role, (scope, _, perms) in ROLES.items():
        for p in perms:
            assert p in PERMISSIONS, f"{role} references unknown permission {p}"
            assert PERMISSIONS[p][0] is scope, f"{role} has cross-scope permission {p}"


def test_exactly_nine_initial_roles() -> None:
    assert len(ROLES) == 9


def test_org_owner_holds_every_org_permission() -> None:
    org_perms = {k for k, (s, _) in PERMISSIONS.items() if s is Scope.ORGANIZATION}
    assert set(ROLES["org_owner"][2]) == org_perms


def test_role_ladder_is_monotonic() -> None:
    viewer = set(ROLES["read_only_viewer"][2])
    employee = set(ROLES["standard_employee"][2])
    admin = set(ROLES["org_admin"][2])
    assert viewer < employee < admin


def test_payroll_is_confidential_by_default() -> None:
    """Spec Part 9: a (non-finance) manager cannot access payroll by default."""
    holders = {r for r, (_, _, perms) in ROLES.items() if "payroll.read" in perms}
    assert holders == {"org_owner", "finance_manager"}


def test_platform_admin_cannot_see_company_financials() -> None:
    assert "platform.financials.read" not in ROLES["platform_admin"][2]
    assert "platform.financials.read" in ROLES["platform_owner"][2]


# ---------- authentication ----------


async def test_liveness(unit_client) -> None:  # type: ignore[no-untyped-def]
    r = await unit_client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
    assert len(r.headers["x-request-id"]) >= 8


async def test_missing_token_is_401(unit_client) -> None:  # type: ignore[no-untyped-def]
    r = await unit_client.get("/v1/me")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthorized"
    assert r.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize(
    "token",
    [
        make_token(exp_offset=-10),
        make_token(aud="anon"),
        make_token(iss="http://evil.test/auth/v1"),
        make_token(secret="some-other-secret-that-is-long-enough-000"),
        make_token(include_email=False),
        "not-a-jwt",
    ],
    ids=["expired", "wrong-audience", "wrong-issuer", "wrong-signature", "no-email", "garbage"],
)
async def test_invalid_tokens_are_rejected(unit_client, token: str) -> None:  # type: ignore[no-untyped-def]
    r = await unit_client.get("/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


async def test_unsigned_alg_none_token_is_rejected(unit_client) -> None:  # type: ignore[no-untyped-def]
    import jwt

    token = jwt.encode({"sub": str(uuid.uuid4()), "email": "x@example.com"}, None, algorithm="none")
    r = await unit_client.get("/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


async def test_security_headers_on_api_responses(unit_client) -> None:  # type: ignore[no-untyped-def]
    r = await unit_client.get("/v1/me")  # 401, but headers still apply
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["cache-control"] == "no-store"
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert "strict-transport-security" not in r.headers  # only in production


async def test_unsafe_request_id_is_replaced(unit_client) -> None:  # type: ignore[no-untyped-def]
    r = await unit_client.get("/health", headers={"X-Request-Id": "abc<script>defgh"})
    assert r.headers["x-request-id"] != "abc<script>defgh"
    r = await unit_client.get("/health", headers={"X-Request-Id": "client-req-1234"})
    assert r.headers["x-request-id"] == "client-req-1234"
