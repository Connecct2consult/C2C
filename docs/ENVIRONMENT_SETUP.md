# Environment Setup

Last verified: 2026-12-12 on the founder's Dell Latitude 7420 (Windows 11 Pro).

## 1. Tools

| Tool | Version verified | Install |
|---|---|---|
| Git | 2.56 | already installed |
| Node.js | 24.10 | already installed |
| pnpm | 12.29 | `corepack enable --install-directory "$env:APPDATA\npm" pnpm` (no admin needed) |
| Python | 3.12.10 | already installed |
| uv | 0.13.15 | `python -m pipx install uv` |
| Docker Desktop | 29.10 | installed — **engine cannot start yet**, see §3 |
| Supabase CLI | 3.6.0 | project dev dependency (`pnpm install`) |

## 2. Environment variables
- Root `.env` (API): copy `.env.example`. `DATABASE_URL` uses the non-owner `c2c_api` role; migrations use
  `MIGRATION_DATABASE_URL` (owner). Never put real secrets in git.
- `apps/web/.env.local`: copy `apps/web/.env.example`. Get the local publishable key from `pnpm supabase:status`.

## 3. Known blockers on this machine

### 3.1 Docker / WSL2 — virtualization not available (BLOCKING local Supabase)
`wsl --status` reports: *"WSL2 is unable to start since virtualization is not enabled on this machine."* The founder
must check, with admin rights:
1. In an elevated PowerShell: `dism /online /get-featureinfo /featurename:VirtualMachinePlatform`. If it is disabled,
   run `wsl --install --no-distribution` again (elevated) and reboot.
2. If it is enabled, turn on **Intel Virtualization Technology** (and VT-d) in the Dell BIOS: press F2 at boot, then
   *Virtualization Support*.
3. Start Docker Desktop. Under *Settings → Resources → Advanced*, set the disk image location to `D:\Docker`.

Until then: API and web tests run fully (the API suite uses an embedded PostgreSQL), but sign-in through local
Supabase cannot be exercised end-to-end.

### 3.2 Smart App Control (enforce mode) blocks unsigned native binaries
Windows Smart App Control is **on** (`VerifiedAndReputablePolicyState = 1`). It blocks unsigned `.exe` launchers and
compiled Python extensions in project virtual environments. Workarounds already applied:
- Always use `uv run python -m <tool>` (pytest, ruff, alembic, uvicorn) instead of `.venv\Scripts\*.exe`.
- SQLAlchemy is built as pure Python (`[tool.uv] no-binary-package`). Behaviour is identical; it is somewhat slower.
- **mypy does not run locally** (its `librt` dependency is compiled-only). It runs in CI on Linux.
- Next.js/SWC, Node, PostgreSQL (pgserver) and the Supabase CLI binaries are allowed.

Turning Smart App Control off is the founder's security decision. Windows cannot re-enable it without a reset.

### 3.3 Git identity — resolved 2026-12-12
Global `user.name` is currently the placeholder `"Your Name"` and no email is set. Fix before the first commit:
`git config --global user.name "<name>"` and `git config --global user.email "<email>"`.

## 4. One-time repo setup
```bash
git config core.hooksPath .githooks   # enables the pre-commit checks
```

## 5. Running locally (once Docker works)
```bash
pnpm install && (cd apps/api && uv sync)
pnpm supabase:start                    # Postgres 17 + pgvector, Auth, Storage, Studio (54321-54324)
docker compose up -d                   # Redis
pnpm api:migrate                       # MIGRATION_DATABASE_URL from .env
psql "postgresql://postgres:postgres@127.0.0.1:54322/postgres" -v app_password="'<pick>'" -f scripts/db-bootstrap.sql
pnpm api:dev                           # http://127.0.0.1:8000/docs
pnpm dev:web                           # http://localhost:3000
```
To make yourself platform owner (after signing in once):
```bash
cd apps/api && MIGRATION_DATABASE_URL=... uv run python -m c2c_api.cli grant-platform-role --email <you> --role platform_owner
```
Local Supabase has email confirmation disabled, so sign-up logs straight in. Emails it would send are visible in Mailpit
at http://127.0.0.1:54324.
