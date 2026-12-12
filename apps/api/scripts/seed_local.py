"""Create SYNTHETIC demo data on the LOCAL stack (spec E1-16, DECISION_LOG D-17).

    pnpm seed:local          (from the repo root; needs `pnpm supabase:start` and `pnpm api:dev`)

Everything goes through the real paths: accounts via Supabase Auth, organisations, invitations and
roles via the C2C API with each user's own token, so Row Level Security and permissions apply
exactly as for real customers. Names are invented; emails use example.com (reserved, undeliverable).
Logins are written to .local/demo-accounts.txt (git-ignored).

Safety: refuses to run unless ENVIRONMENT=development and every URL points at this machine.
"""

import os
import secrets
import sys
from pathlib import Path
from urllib.parse import urlparse

import httpx

ROOT = Path(__file__).resolve().parents[3]
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}

# (company, [(person label, role)]): the first person is the owner and invites the rest.
COMPANIES = [
    (
        "Harbor Logistics (Demo)",
        [("maya", "org_owner"), ("omar", "org_admin"), ("lena", "finance_manager"), ("raj", "standard_employee")],
    ),
    ("Bloom Bakery Co (Demo)", [("sofia", "org_owner"), ("tom", "department_manager"), ("ines", "read_only_viewer")]),
    ("Atlas Advisory (Demo)", [("kwame", "org_owner"), ("lena", "standard_employee")]),  # lena is in two orgs
]


def load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    env.update({k: v for k, v in os.environ.items() if k in env})
    return env


def must_be_local(env: dict[str, str], api: str) -> None:
    if env.get("ENVIRONMENT") != "development":
        sys.exit("Refusing: ENVIRONMENT must be 'development'.")
    for url in (env["SUPABASE_URL"], api):
        if urlparse(url).hostname not in LOCAL_HOSTS:
            sys.exit(f"Refusing: {url} is not on this machine.")


def main() -> None:
    env = load_env()
    api = env.get("SEED_API_URL", "http://127.0.0.1:8000")
    must_be_local(env, api)
    sb, admin_key = env["SUPABASE_URL"].rstrip("/"), env["SUPABASE_SECRET_KEY"]
    run = secrets.token_hex(2)
    tokens: dict[str, str] = {}
    logins: list[str] = []

    with httpx.Client(timeout=20) as http:
        admin = {"apikey": admin_key, "Authorization": f"Bearer {admin_key}"}

        def account(label: str) -> str:
            if label in tokens:
                return tokens[label]
            email, pw = f"demo-{label}-{run}@example.com", secrets.token_urlsafe(14)
            r = http.post(
                f"{sb}/auth/v1/admin/users", headers=admin, json={"email": email, "password": pw, "email_confirm": True}
            )
            r.raise_for_status()
            r = http.post(
                f"{sb}/auth/v1/token?grant_type=password",
                headers={"apikey": admin_key},
                json={"email": email, "password": pw},
            )
            r.raise_for_status()
            tokens[label] = r.json()["access_token"]
            logins.append(f"{email}  {pw}")
            return tokens[label]

        def call(label: str, method: str, path: str, body: dict | None = None) -> dict:
            r = http.request(method, f"{api}{path}", json=body, headers={"Authorization": f"Bearer {account(label)}"})
            if r.status_code >= 400:
                sys.exit(f"{method} {path} as {label} failed: {r.status_code} {r.text}")
            return r.json() if r.content else {}

        for company, people in COMPANIES:
            owner = people[0][0]
            org = call(owner, "POST", "/v1/orgs", {"name": company})
            for label, role in people[1:]:
                account(label)
                email = next(line.split()[0] for line in logins if line.startswith(f"demo-{label}-"))
                inv = call(owner, "POST", f"/v1/orgs/{org['id']}/invitations", {"email": email, "role": role})
                call(label, "POST", "/v1/invitations/accept", {"token": inv["accept_url"].rsplit("/", 1)[1]})
            print(f"  {company}: {len(people)} people")

    out = ROOT / ".local" / "demo-accounts.txt"
    out.parent.mkdir(exist_ok=True)
    with out.open("a", encoding="utf-8") as f:
        f.write(f"# demo run {run} (synthetic; local only)\n" + "\n".join(logins) + "\n")
    print(f"Created {len(logins)} demo accounts in {len(COMPANIES)} organisations. Logins: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
