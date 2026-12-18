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

### 3.1 Docker / WSL2 — RESOLVED 2026-12-12 by a full restart
`wsl --status` says *"virtualization is not enabled"*, but the real cause is different:
- Virtualization **is** on in the BIOS. Windows' own virtualization-based security is running, which is
  impossible without it. When Windows itself runs on the hypervisor, it reports the CPU's virtualization
  flags as "False"; that is normal and misleading.
- The Windows features *Virtual Machine Platform*, *Windows Subsystem for Linux* and *Hyper-V* were
  switched on at 7:40 PM on 2026-12-12. Windows logged "a reboot is necessary" for each.
- The last full restart was **2026-11-15**. "Shut down" with Fast Startup on doesn't count as a restart,
  so the features (and pending Windows updates, e.g. KB5135566) were never finished.

**Fix:** Start → Power → **Restart** (not Shut down), and let Windows finish installing. Afterwards
`Get-Service vmcompute` should exist and `wsl --status` should stop complaining. Then start Docker Desktop
and set its disk location to `D:\Docker`. No BIOS change is needed.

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
export MIGRATION_DATABASE_URL="$(grep -E '^MIGRATION_DATABASE_URL=' .env | cut -d= -f2- | tr -d '"')"   # Git Bash: alembic reads it only as a real env var
pnpm api:migrate
psql "postgresql://postgres:postgres@127.0.0.1:54322/postgres" -v app_password="'<pick>'" -f scripts/db-bootstrap.sql
pnpm api:dev                           # http://127.0.0.1:8000/docs
pnpm dev:web                           # http://localhost:3000
```
Sample data (3 made-up companies, 8 people; logins go to `.local/demo-accounts.txt`):
```bash
pnpm seed:local
```
Browser tests (with Supabase and the API running):
```bash
pnpm test:e2e
```
API tests including rate limiting: set `TEST_REDIS_URL=redis://127.0.0.1:6379/15` before `pnpm api:test`.

To make yourself platform owner (after signing in once):
```bash
cd apps/api && MIGRATION_DATABASE_URL=... uv run python -m c2c_api.cli grant-platform-role --email <you> --role platform_owner
```
Local Supabase has email confirmation disabled, so sign-up logs straight in. Emails it would send are visible in Mailpit
at http://127.0.0.1:54324.

## 6. Test link (Render + Supabase cloud, free plans)
Set up 2026-12-18 for the founder to try the dashboard. Not production (Phase 11). Made-up data only (D-17).

- **Dashboard:** https://c2c-test-web-pbwl.onrender.com: every page asks for a password first (any user name; the password is in the service's Environment page on Render, `PREVIEW_PASSWORD`). Search engines are told to stay away (`robots.txt`).
- **API:** https://c2c-test-api-pbwl.onrender.com (data only for signed-in users, as locally).
- **Render:** Blueprint `c2c-test` from `render.yaml` (workspace "My Workspace", Frankfurt): `c2c-test-web-pbwl`, `c2c-test-api-pbwl`, `c2c-test-kv-pbwl`.
- **Builds happen on GitHub, not Render** (since 2026-12-18, when Render's free build minutes ran out): `.github/workflows/images.yml` builds `ghcr.io/connecct2consult/c2c-api` and `c2c-web` (public images, free for a public repository) on each push to main that touches the apps, and the two Render services run those images. Render does not redeploy them by itself: when the workflow is green, start a deploy of each service (Render dashboard: Manual Deploy → Deploy latest reference, or the Render connector's `trigger_deploy`); this uses no build minutes. The web image needs the repository variables `TEST_SUPABASE_URL` and `TEST_SUPABASE_PUBLISHABLE_KEY` (GitHub: Settings → Secrets and variables → Actions → Variables; public by design).
- **AI on the test link:** `AI_PROVIDER=cloudflare` with `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_AI_TOKEN` set on the API service (the token typed in by the founder, never stored in the repository). Checked 2026-12-18: a real request ran plan → Finance AI → answer in about 33 seconds, 173 of the 10,000 free daily units, figures correct.
- **Supabase:** project `c2c-test` (ref `xgfgtyyvniwavvlueeeo`, Frankfurt). The API connects as `c2c_api` (no power to skip Row Level Security) through the session pooler `aws-1-eu-central-1.pooler.supabase.com:5432`. The founder's other, empty project is not used.
- **Database updates (new migrations):** the MCP connection cannot set the `postgres` password, so migrations run as the login `c2c_owner` (password kept outside the repository), and afterwards ownership goes back to `postgres`, as locally. Supabase lets only `postgres` read its sign-in tables, which the two-factor checks need:
  (Migration 0012 went in through the Supabase connector's `apply_migration` instead, because `c2c_owner` can no longer read `alembic_version` after the hand-back: the same SQL as the migration, then the version row updated.)
  1. `MIGRATION_DATABASE_URL=postgresql+asyncpg://c2c_owner.xgfgtyyvniwavvlueeeo:<password>@aws-1-eu-central-1.pooler.supabase.com:5432/postgres uv run python -m alembic upgrade head` (in `apps/api`)
  2. In the Supabase SQL editor: `REASSIGN OWNED BY c2c_owner TO postgres;`
- **Free-plan limits:** the services sleep after 15 minutes without visits (the next visit takes about a minute); the Supabase project pauses after 7 days without use (restore it in the Supabase dashboard); Render gives a limited number of free instance hours a month (builds no longer use Render's build minutes).
- **Sign-up emails:** Supabase's built-in mail sends the confirmation emails. Authentication → URL Configuration → Site URL must be the dashboard address, or the email links point to localhost.
