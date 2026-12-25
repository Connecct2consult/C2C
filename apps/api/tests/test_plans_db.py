"""Plans (E8-1, E8-4, E8-6) against a real PostgreSQL: published prices, no invented credits, monthly
credits given once per month, unused ones carried over or not, features checked by the API, agreed
terms kept when the plan changes, and staff permissions. Synthetic data."""

import asyncio
import re
import uuid
from pathlib import Path

import asyncpg
import pytest

from c2c_api import cli
from tests.conftest import TestUser
from tests.test_business_db import _join, _org
from tests.test_credits_db import _as, _ask, _credits, _fake
from tests.test_support_db import _staff

pytestmark = pytest.mark.db

ALL = ["ai_requests", "files", "reports"]


def _key(headers: dict[str, str], key: str | None = None) -> dict[str, str]:
    return {**headers, "Idempotency-Key": key or str(uuid.uuid4())}


async def _start(client, staff: TestUser, org: str, key: str | None = None, **body):  # type: ignore[no-untyped-def]
    return await client.post(
        f"/v1/platform/orgs/{org}/plan", json={"plan_key": "growth", **body}, headers=_key(staff.mfa_headers, key)
    )


async def _months_pass(admin_conn, org: str, months: int) -> None:  # type: ignore[no-untyped-def]
    """As if the plan had started earlier."""
    await admin_conn.execute(
        "UPDATE c2c.org_plans SET started_at = started_at - make_interval(months => $2) - interval '1 hour' "
        "WHERE org_id = $1 AND ended_at IS NULL",
        uuid.UUID(org),
        months,
    )


async def _in_step(admin_conn, org: str) -> bool:  # type: ignore[no-untyped-def]
    n = await admin_conn.fetchval("SELECT count(*) FROM c2c._credit_mismatches() WHERE org_id = $1", uuid.UUID(org))
    return n == 0


@pytest.fixture
async def staff(client, monkeypatch, database, admin_conn):  # type: ignore[no-untyped-def]
    person = await _staff(client, monkeypatch, database, "plan-admin", "platform_admin")
    before = await admin_conn.fetch("SELECT * FROM c2c.plans")
    yield person
    await cli.revoke(person.email)
    for p in before:  # leave the plans as they were for the other tests
        await admin_conn.execute(
            "UPDATE c2c.plans SET name = $2, monthly_cents = $3, monthly_credits = $4, carry_over = $5, "
            "features = $6, available = $7 WHERE key = $1",
            *(p[k] for k in ("key", "name", "monthly_cents", "monthly_credits", "carry_over", "features", "available")),
        )


async def _save(client, staff: TestUser, key: str, **changes):  # type: ignore[no-untyped-def]
    plans = (await client.get("/v1/platform/plans", headers=staff.mfa_headers)).json()
    plan = next(p for p in plans if p["key"] == key)
    body = {k: v for k, v in plan.items() if k not in ("key", "updated_at", "companies")} | changes
    return await client.put(f"/v1/platform/plans/{key}", json=body, headers=staff.mfa_headers)


async def test_plans_start_with_the_published_prices_and_no_invented_credits(client, staff) -> None:  # type: ignore[no-untyped-def]
    plans = (await client.get("/v1/platform/plans", headers=staff.mfa_headers)).json()
    config = Path(__file__).parents[2] / "web" / "src" / "lib" / "site" / "config.ts"
    published = {
        m[1]: tuple(None if v == "null" else int(v) * 100 for v in (m[2], m[3]))
        for m in re.finditer(r'key: "(\w+)", monthly: (\w+), setup: (\w+)', config.read_text(encoding="utf-8"))
    }
    assert len(published) == 5
    assert {p["key"]: (p["monthly_cents"], p["setup_cents"]) for p in plans} == published
    assert all(p["monthly_credits"] is None and p["features"] == ALL for p in plans)

    # Until the credits are decided the plan cannot start; enterprise also needs its price.
    org = await _org(client, TestUser("plan-none"), "No Credits Yet Co")
    r = await _start(client, staff, org)
    assert (r.status_code, r.json()["error"]["code"]) == (400, "plan_credits_missing")
    r = await _start(client, staff, org, plan_key="enterprise", monthly_credits=10)
    assert (r.status_code, r.json()["error"]["code"]) == (400, "plan_price_missing")
    r = await _start(client, staff, org, plan_key="nothing", monthly_credits=10)
    assert r.json()["error"]["code"] == "plan_not_available"


async def test_monthly_credits_are_given_once_each_and_carry_over(client, staff, admin_conn) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("plan-owner")
    org = await _org(client, owner, "Carry Co")
    url = f"/v1/orgs/{org}/plan"
    assert (await client.get(url, headers=owner.headers)).json() is None
    assert (await _save(client, staff, "growth", monthly_credits=40)).status_code == 200

    key = str(uuid.uuid4())
    assert (await _start(client, staff, org, key)).json() == {"applied": True}
    assert (await _start(client, staff, org, key)).json() == {"applied": False}  # the same form sent twice
    credits = await _credits(client, owner, org)
    assert credits["balance"] == 45  # 5 introductory + 40
    assert credits["transactions"][0]["reason"].startswith("Growth plan: credits for the month from ")
    plan = (await client.get(url, headers=owner.headers)).json()
    assert (plan["plan_name"], plan["monthly_cents"], plan["monthly_credits"]) == ("Growth", 149900, 40)
    assert plan["next_credits_at"][:10] > plan["started_at"][:10]

    # Two months later, several pages opened at the same moment give two months of credits, once.
    await _months_pass(admin_conn, org, 2)
    seen = await asyncio.gather(*(_credits(client, owner, org) for _ in range(5)))
    assert {c["balance"] for c in seen} == {125}
    assert (await _credits(client, owner, org))["balance"] == 125
    assert await _in_step(admin_conn, org)

    # The staff list shows the plan; changing the plan's terms does not change what this customer agreed.
    assert (await _save(client, staff, "growth", monthly_credits=1, monthly_cents=100, name="Grow")).status_code == 200
    rows = (await client.get("/v1/platform/orgs", headers=staff.mfa_headers)).json()
    row = next(o for o in rows if o["id"] == org)
    assert (row["plan_name"], row["plan_credits"], row["credits_balance"]) == ("Growth", 40, 125)
    assert (await client.get(url, headers=owner.headers)).json()["monthly_cents"] == 149900
    plans = (await client.get("/v1/platform/plans", headers=staff.mfa_headers)).json()
    assert next(p for p in plans if p["key"] == "growth")["companies"] == 1

    # Ending it: no more credits come, those already given stay.
    end = f"/v1/platform/orgs/{org}/plan/end"
    assert (await client.post(end, json={"reason": "Pilot over"}, headers=staff.mfa_headers)).status_code == 204
    assert (await client.post(end, json={"reason": "Pilot over"}, headers=staff.mfa_headers)).status_code == 404
    assert (await client.get(url, headers=owner.headers)).json() is None
    assert (await _credits(client, owner, org))["balance"] == 125

    log = await admin_conn.fetch("SELECT action FROM c2c.audit_logs WHERE target_id = $1 ORDER BY id", org)
    assert [r["action"] for r in log if "plan" in r["action"]] == ["platform.plan.started", "platform.plan.ended"]


async def test_unused_plan_credits_expire_but_other_credits_never_do(  # type: ignore[no-untyped-def]
    client, monkeypatch, staff, admin_conn
) -> None:
    _fake(monkeypatch)
    owner = TestUser("plan-expire")
    org = await _org(client, owner, "Expire Co")
    await _save(client, staff, "growth", monthly_credits=20, carry_over=False)
    assert (await _start(client, staff, org)).status_code == 200
    assert (await _ask(client, owner, org)).status_code in (200, 201, 202)
    used = 25 - (await _credits(client, owner, org))["balance"]
    assert 0 < used < 20

    await _months_pass(admin_conn, org, 1)
    credits = await _credits(client, owner, org)
    assert credits["balance"] == 25  # 5 introductory kept, 20 new; what was left of the first 20 is gone
    expired = next(t for t in credits["transactions"] if t["kind"] == "expire")
    assert expired["amount"] == pytest.approx(20 - used)
    assert await _in_step(admin_conn, org)

    # Two more whole months without a visit: still one month's credits plus the introductory ones.
    await _months_pass(admin_conn, org, 2)
    assert (await _credits(client, owner, org))["balance"] == 25
    assert await _in_step(admin_conn, org)


async def test_due_credits_arrive_when_a_request_needs_them(client, monkeypatch, staff, admin_conn) -> None:  # type: ignore[no-untyped-def]
    """Nobody opened the credits page: the request itself brings the new month's credits."""
    _fake(monkeypatch)
    owner = TestUser("plan-due")
    org = await _org(client, owner, "Due Co")
    assert (await _start(client, staff, org, monthly_credits=10, monthly_cents=0, note="Pilot")).status_code == 200
    r = await client.post(
        f"/v1/platform/orgs/{org}/credits", json={"amount": -15, "reason": "used up"}, headers=staff.mfa_headers
    )
    assert r.json()["balance"] == 0
    r = await _ask(client, owner, org)
    assert (r.status_code, r.json()["error"]["code"]) == (402, "credits_insufficient"), r.text
    await _months_pass(admin_conn, org, 1)
    assert (await _ask(client, owner, org)).status_code in (200, 201, 202)
    assert 0 < (await _credits(client, owner, org))["balance"] < 10
    assert await _in_step(admin_conn, org)


async def test_the_api_refuses_what_the_plan_does_not_include(client, monkeypatch, staff) -> None:  # type: ignore[no-untyped-def]
    _fake(monkeypatch)
    owner = TestUser("plan-features")
    org = await _org(client, owner, "Features Co")
    report = {"title": "June", "period_start": "2026-06-01", "period_end": "2026-06-30"}

    async def tries() -> dict[str, str]:
        out = {
            "ai_requests": await client.post(
                f"/v1/orgs/{org}/tasks", json={"request": "What is 2 + 2?"}, headers=owner.headers
            ),
            "reports": await client.post(f"/v1/orgs/{org}/reports", json=report, headers=owner.headers),
            "files": await client.post(
                f"/v1/orgs/{org}/files", content=b"x", headers={**owner.headers, "X-File-Name": "a.txt"}
            ),
        }
        return {
            k: "no" if r.status_code == 403 and r.json()["error"]["code"] == "not_in_plan" else "yes"
            for k, r in out.items()
        }

    assert await tries() == {"ai_requests": "yes", "reports": "yes", "files": "yes"}  # no plan: everything
    for missing in ALL:
        rest = [f for f in ALL if f != missing]
        assert (await _save(client, staff, "growth", features=rest, monthly_credits=5)).status_code == 200
        assert (await _start(client, staff, org)).status_code == 200
        assert await tries() == {f: "no" if f == missing else "yes" for f in ALL}
    # What was already there can still be read.
    assert len((await client.get(f"/v1/orgs/{org}/tasks", headers=owner.headers)).json()) > 0
    r = await _save(client, staff, "growth", features=["everything"])
    assert r.status_code == 422


async def test_who_may_see_and_change_plans(client, monkeypatch, database, staff, app_conn, admin_conn) -> None:  # type: ignore[no-untyped-def]
    owner, employee, stranger = TestUser("plan-o2"), TestUser("plan-e2"), TestUser("plan-s2")
    org = await _org(client, owner, "Private Terms Co")
    await _join(client, owner, org, employee, "standard_employee")
    await client.get("/v1/me", headers=stranger.headers)
    assert (await _start(client, staff, org, monthly_credits=7, note="Friend price")).status_code == 200
    url = f"/v1/orgs/{org}/plan"
    assert (await client.get(url, headers=owner.headers)).status_code == 200
    assert "Friend price" not in (await client.get(url, headers=owner.headers)).text
    assert (await client.get(url, headers=employee.headers)).status_code == 403
    assert (await client.get(url, headers=stranger.headers)).status_code == 404

    # Customers cannot use the staff side, nor can staff without two-factor or the right role.
    for headers in (owner.headers, owner.mfa_headers, staff.headers):
        assert (await client.get("/v1/platform/plans", headers=headers)).status_code == 403
        r = await client.post(f"/v1/platform/orgs/{org}/plan", json={"plan_key": "scale"}, headers=_key(headers))
        assert r.status_code == 403
        r = await client.post(f"/v1/platform/orgs/{org}/plan/end", json={"reason": "free"}, headers=headers)
        assert r.status_code == 403

    # Nor can the database role be used to get around it.
    org_uuid = uuid.UUID(org)
    for query in (
        "SELECT * FROM c2c.platform_plan_start(c2c.current_org_id(), 'scale', 0, 99999, '', 'steal-credits')",
        "SELECT c2c.platform_plan_end(c2c.current_org_id(), 'free')",
        "SELECT c2c._plan_renew(c2c.current_org_id())",
        "UPDATE c2c.org_plans SET monthly_credits = 99999",
        "SELECT note FROM c2c.org_plans",
        "SELECT * FROM c2c.plans",
    ):
        async with app_conn.transaction():
            await _as(app_conn, owner, org)
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                async with app_conn.transaction():
                    await app_conn.fetch(query)
    async with app_conn.transaction():
        await _as(app_conn, stranger, org)
        assert await app_conn.fetch("SELECT id FROM c2c.org_plans") == []
    assert await admin_conn.fetchval("SELECT count(*) FROM c2c.org_plans WHERE org_id = $1", org_uuid) == 1


async def test_a_company_can_have_its_own_features(client, staff, admin_conn) -> None:  # type: ignore[no-untyped-def]
    """E8-6: staff agree a feature list with one company. Others on the same plan keep the plan's own,
    later changes to the plan leave it alone, and the database refuses features it does not know."""
    assert (await _save(client, staff, "growth", features=ALL, monthly_credits=5)).status_code == 200
    owner = TestUser("plan-own")
    own = await _org(client, owner, "Own Terms Co")
    other = await _org(client, TestUser("plan-std"), "Standard Co")
    r = await _start(client, staff, own, features=["reports", "files", "reports"])
    assert r.status_code == 200, r.text
    assert (await _start(client, staff, other)).status_code == 200

    plan = (await client.get(f"/v1/orgs/{own}/plan", headers=owner.headers)).json()
    assert plan["features"] == ["files", "reports"]  # sorted, no repeats
    r = await client.post(f"/v1/orgs/{own}/tasks", json={"request": "What is 2 + 2?"}, headers=owner.headers)
    assert r.status_code == 403 and r.json()["error"]["code"] == "not_in_plan"
    standard = await admin_conn.fetchval(
        "SELECT features FROM c2c.org_plans WHERE org_id = $1 AND ended_at IS NULL", uuid.UUID(other)
    )
    assert sorted(standard) == ALL

    # Changing the plan later is for companies that start it from then on.
    assert (await _save(client, staff, "growth", features=["reports"], monthly_credits=5)).status_code == 200
    assert (await client.get(f"/v1/orgs/{own}/plan", headers=owner.headers)).json()["features"] == ["files", "reports"]

    # An empty list means none; an unknown name is refused by the API and by the database.
    assert (await _start(client, staff, own, features=[])).status_code == 200
    assert (await client.get(f"/v1/orgs/{own}/plan", headers=owner.headers)).json()["features"] == []
    assert (await _start(client, staff, own, features=["everything"])).status_code == 422
    with pytest.raises(asyncpg.CheckViolationError):
        await admin_conn.execute(
            "UPDATE c2c.org_plans SET features = ARRAY['everything'] WHERE org_id = $1", uuid.UUID(own)
        )
    audit = await admin_conn.fetchval(
        "SELECT metadata FROM c2c.audit_logs WHERE action = 'platform.plan.started' AND target_id = $1"
        " ORDER BY created_at LIMIT 1",
        own,
    )
    assert '"features"' in str(audit)


async def test_changing_only_the_features_keeps_price_credits_and_month(client, staff, admin_conn) -> None:  # type: ignore[no-untyped-def]
    """E8-6: switching a feature off is not a new plan: no credits are given again, price and month
    stay, the audit log has the old and new list, and other companies are not touched."""
    assert (await _save(client, staff, "growth", features=ALL, monthly_credits=5)).status_code == 200
    owner = TestUser("plan-feat-only")
    org = await _org(client, owner, "Feature Change Co")
    other = await _org(client, TestUser("plan-feat-other"), "Untouched Co")
    assert (await _start(client, staff, org, monthly_cents=12345)).status_code == 200
    assert (await _start(client, staff, other)).status_code == 200

    def row(o: str):  # type: ignore[no-untyped-def]
        return admin_conn.fetchrow(
            "SELECT id, monthly_cents, monthly_credits, months_given, started_at, features FROM c2c.org_plans"
            " WHERE org_id = $1 AND ended_at IS NULL",
            uuid.UUID(o),
        )

    before, credits_before, other_before = await row(org), await _credits(client, owner, org), await row(other)
    url = f"/v1/platform/orgs/{org}/plan/features"
    body = {"features": ["reports", "files"], "reason": "Agreed on the phone: no AI for now"}
    assert (await client.put(url, json=body, headers=staff.headers)).status_code == 403  # two-factor first
    r = await client.put(url, json=body, headers=staff.mfa_headers)
    assert r.status_code == 204, r.text

    after = await row(org)
    assert list(after["features"]) == ["files", "reports"]
    for k in ("id", "monthly_cents", "monthly_credits", "months_given", "started_at"):
        assert after[k] == before[k], k  # the same plan row, price, credits and month
    assert await _credits(client, owner, org) == credits_before  # no credits given
    assert await row(other) == other_before
    r = await client.post(f"/v1/orgs/{org}/tasks", json={"request": "What is 2 + 2?"}, headers=owner.headers)
    assert r.status_code == 403 and r.json()["error"]["code"] == "not_in_plan"
    meta = await admin_conn.fetchval(
        "SELECT metadata FROM c2c.audit_logs WHERE action = 'platform.plan.features_changed' AND target_id = $1",
        org,
    )
    assert '"ai_requests"' in str(meta) and "phone" in str(meta)

    assert (await client.put(url, json={**body, "reason": "x"}, headers=staff.mfa_headers)).status_code == 422
    bad = {**body, "features": ["everything"]}
    assert (await client.put(url, json=bad, headers=staff.mfa_headers)).status_code == 422
    nobody = await _org(client, TestUser("plan-feat-none"), "No Plan Co")
    r = await client.put(f"/v1/platform/orgs/{nobody}/plan/features", json=body, headers=staff.mfa_headers)
    assert r.status_code == 404
    r = await client.put(url, json=body, headers=owner.headers)
    assert r.status_code == 403  # a company's own owner cannot do it
    listed = {o["id"]: o for o in (await client.get("/v1/platform/orgs", headers=staff.mfa_headers)).json()}
    assert listed[org]["plan_features"] == ["files", "reports"]
