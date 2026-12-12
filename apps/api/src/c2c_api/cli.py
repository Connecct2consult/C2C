"""Operator commands. Run with the schema-owner connection (MIGRATION_DATABASE_URL), never via the API.

    uv run python -m c2c_api.cli grant-platform-role --email founder@example.com --role platform_owner
    uv run python -m c2c_api.cli revoke-platform-role --email someone@example.com

Platform roles cannot be granted through the API at all, so a compromised API session cannot make
itself staff. The user must have signed in once (so their c2c.users row exists). Every change is
written to the audit log.
"""

import argparse
import asyncio
import json
import os
import sys

import asyncpg

from c2c_api.core.permissions import ROLES, Scope

PLATFORM_ROLES = sorted(k for k, (scope, _name, _perms) in ROLES.items() if scope == Scope.PLATFORM)


def _dsn() -> str:
    url = os.environ.get("MIGRATION_DATABASE_URL")
    if not url:
        sys.exit("MIGRATION_DATABASE_URL is not set (owner connection required).")
    return url.replace("postgresql+asyncpg://", "postgresql://", 1)


async def _audit(conn: asyncpg.Connection, action: str, user_id: object, meta: dict[str, str]) -> None:
    await conn.execute(
        "INSERT INTO c2c.audit_logs (actor_user_id, action, target_type, target_id, metadata) "
        "VALUES (NULL, $1, 'user', $2, $3::jsonb)",
        action,
        str(user_id),
        json.dumps({**meta, "via": "cli"}),
    )


async def grant(email: str, role: str) -> str:
    conn = await asyncpg.connect(_dsn())
    try:
        async with conn.transaction():
            uid = await conn.fetchval("SELECT id FROM c2c.users WHERE email = $1 AND deleted_at IS NULL", email.lower())
            if uid is None:
                raise SystemExit(f"No user {email}. They must sign in once first.")
            role_id = await conn.fetchval("SELECT id FROM c2c.roles WHERE key = $1 AND scope = 'platform'", role)
            if role_id is None:
                raise SystemExit(f"Unknown platform role {role}. Choose from: {', '.join(PLATFORM_ROLES)}")
            await conn.execute(
                "INSERT INTO c2c.platform_role_assignments (user_id, role_id) VALUES ($1, $2) "
                "ON CONFLICT (user_id) DO UPDATE SET role_id = EXCLUDED.role_id",
                uid,
                role_id,
            )
            await _audit(conn, "platform.role_granted", uid, {"email": email.lower(), "role": role})
    finally:
        await conn.close()
    return f"Granted {role} to {email}"


async def revoke(email: str) -> str:
    conn = await asyncpg.connect(_dsn())
    try:
        async with conn.transaction():
            uid = await conn.fetchval(
                "DELETE FROM c2c.platform_role_assignments a USING c2c.users u "
                "WHERE a.user_id = u.id AND u.email = $1 RETURNING a.user_id",
                email.lower(),
            )
            if uid is None:
                return f"{email} had no platform role"
            await _audit(conn, "platform.role_revoked", uid, {"email": email.lower()})
    finally:
        await conn.close()
    return f"Revoked platform role from {email}"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="c2c_api.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("grant-platform-role")
    g.add_argument("--email", required=True)
    g.add_argument("--role", required=True, choices=PLATFORM_ROLES)
    r = sub.add_parser("revoke-platform-role")
    r.add_argument("--email", required=True)
    args = parser.parse_args(argv)
    result = asyncio.run(grant(args.email, args.role) if args.cmd == "grant-platform-role" else revoke(args.email))
    print(result)


if __name__ == "__main__":
    main()
