# Deployment

| | |
|---|---|
| **Document** | DEPLOYMENT.md (Part 24, backlog E10-3) |
| **Updated** | 2026-12-24 |
| **Status** | Describes what runs today: a test link on free plans with made-up data. Production is Phase 11 and is not decided yet (CLOUD_PLATFORM_PLAN.md, D-28) |

Step-by-step commands live in [ENVIRONMENT_SETUP.md](ENVIRONMENT_SETUP.md) (laptop and test link),
[runbooks/BACKUP_AND_RESTORE.md](runbooks/BACKUP_AND_RESTORE.md) and
[runbooks/PILOT_RUNBOOK.md](runbooks/PILOT_RUNBOOK.md). This page says what runs where and how a
change gets there.

---

## 1. What runs where

| Part | Where | Plan | Address / name |
|---|---|---|---|
| Web app (Next.js, signed-in app + public pages) | Render web service, Frankfurt, runs a ready-made image | Free | `c2c-test-web-pbwl` → https://c2c-test-web-pbwl.onrender.com (every page asks for `PREVIEW_PASSWORD` first) |
| API (FastAPI) | Render web service, Frankfurt, runs a ready-made image | Free | `c2c-test-api-pbwl` → https://c2c-test-api-pbwl.onrender.com |
| Queue / cache (Redis) | Render Key Value, Frankfurt, reachable only from the two services | Free | `c2c-test-kv-pbwl` |
| Database, sign-in, file storage | Supabase project `c2c-test` (ref `xgfgtyyvniwavvlueeeo`, Frankfurt) | Free | API connects as `c2c_api` (cannot skip Row Level Security) through the session pooler |
| AI | Cloudflare Workers AI | Free (10,000 units a day; founder decided not to buy the paid plan) | `AI_PROVIDER=cloudflare` |
| Images | GitHub package registry | Free (public repository) | `ghcr.io/connecct2consult/c2c-api`, `c2c-web` |
| Public website | GitHub Pages (static files only, no app) | Free | `.github/workflows/pages.yml` |
| Website review preview | Netlify (password protected, no database or API) | Free | `netlify.toml` |
| Errors and uptime | Sentry, org `connect2consult-llc`, projects `c2c-api`, `c2c-web` | Free | Uptime check on the API's `/health/ready` every hour |

All services are defined in [`render.yaml`](../render.yaml) (Render Blueprint `c2c-test`). Secret
values are marked `sync: false` there and are typed into the Render dashboard, never into the
repository: this repository is public.

The test link holds **made-up data only** (D-17). Real client data waits for the founder's decisions
A10 and A11 in [SOFT_LAUNCH.md](SOFT_LAUNCH.md).

## 2. How a change gets live

```mermaid
flowchart LR
  A["push to main"] --> B["CI (ci.yml): API lint, types, tests, OpenAPI check;<br/>web lint, types, tests, build; browser tests"]
  A --> C["Images (images.yml): build c2c-api and c2c-web,<br/>tag :latest and :commit, push to ghcr.io"]
  C --> D["Manual deploy of each Render service<br/>(dashboard: Deploy latest reference, or the Render connector)"]
  A --> E["GitHub Pages (pages.yml): public website only"]
```

1. **CI** ([`ci.yml`](../.github/workflows/ci.yml)) must be green. It runs every check a reviewer
   would: ruff, mypy and pytest for the API, a check that `openapi.json` matches the code; eslint,
   TypeScript, vitest and a production build for the web app; Playwright browser tests against a
   local Supabase.
2. **Images** ([`images.yml`](../.github/workflows/images.yml)) build on GitHub, so Render spends no
   build minutes. The web image bakes in the public settings `TEST_SUPABASE_URL` and
   `TEST_SUPABASE_PUBLISHABLE_KEY` (repository variables, public by design).
3. **Deploy** is manual: Render does not redeploy on its own. Start a deploy of the API and the web
   service once both workflows are green. Deploy the API first when a change needs both.
   Before deploying a sleeping service, open it once (`/health`) and wait until it answers; then leave
   it alone until the deploy finishes. On 2026-12-26 a visit during a deploy woke the old version,
   which kept answering although Render said the new one was live. Afterwards check something only
   the new code has (for example a new field in `/openapi.json`); deploying again fixed it.
4. **Database changes** are applied by hand **before** deploying code that needs them (section 3).

To roll back, deploy the previous image: every image is also tagged with its commit
(`ghcr.io/connecct2consult/c2c-api:<sha>`). Point the Render service at that tag, deploy, and point it
back at `:latest` after the fix. A migration is rolled back only with its `downgrade`, and only if
the data allows it; restoring a backup is the last resort.

## 3. Database migrations

Alembic, files in `apps/api/migrations/versions/`, version row in `public.alembic_version`. The
runtime login `c2c_api` cannot change tables; migrations run as an owner login with
`MIGRATION_DATABASE_URL`.

- **Laptop:** `uv run python -m alembic upgrade head` in `apps/api` (ENVIRONMENT_SETUP.md, section 2).
- **Test link:** as `c2c_owner`, then hand ownership back to `postgres` (ENVIRONMENT_SETUP.md, "Database
  updates"). Migrations that touch Supabase's sign-in tables (for example 0003, 0027) need `postgres`
  ownership and may be applied with the Supabase connector instead: the same SQL as the migration,
  then the version row updated.
- Two sessions working at once agree the next migration number first.

## 4. Settings

The API reads its settings from environment variables (`apps/api/src/c2c_api/core/config.py`). The
web app reads `NEXT_PUBLIC_*` values at build time (they reach every browser) and the rest at run time.

| Setting | Service | Secret? | What it is |
|---|---|---|---|
| `ENVIRONMENT` | both | no | `staging` on the test link; shown in Sentry |
| `DATABASE_URL` | API | yes | Postgres as `c2c_api`, session pooler |
| `SUPABASE_URL` | API | no | Used to check sign-in tokens |
| `REDIS_URL` | API | from Render | Key Value connection |
| `CORS_ORIGINS`, `WEB_BASE_URL` | API | no | The web app's address |
| `AI_PROVIDER`, `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_AI_TOKEN` | API | token yes | AI (AI_AGENT_SPECIFICATIONS.md) |
| `SENTRY_DSN` | both | no (send-only key), kept out of the repository anyway | Error reports; off when unset |
| `PREVIEW_PASSWORD` | web | yes | The password every page asks for |
| `API_BASE_URL` | web | no | The API's address, used by the web server |
| `NEXT_PUBLIC_SITE_URL`, `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | web (build) | no, public by design | Baked into the image |

The root `.env.example` (API and shared) and `apps/web/.env.example` list the settings with made-up
values. Settings used only on the laptop or by later features (for example `CAL_WEBHOOK_SECRET`,
`SUPABASE_SECRET_KEY` for staff tools) are documented in `config.py` next to each field.

## 5. Scheduled jobs

| Job | When | What |
|---|---|---|
| [`backup.yml`](../.github/workflows/backup.yml) | 02:30 UTC daily | Copies the database, restores it into an empty Postgres built from our migrations, checks row counts, encrypts it with the founder's public key, keeps it 30 days. Skips until the two secrets exist (SOFT_LAUNCH A3) |
| [`keepalive.yml`](../.github/workflows/keepalive.yml) | 06:15 UTC daily | Wakes the API and checks it answers ready, so the Supabase project is used daily and the first morning visit is quick |
| Sentry uptime check | Hourly | `/health/ready` (API + database + Redis); alerts after 2 failures, 60-second limit because a sleeping service takes about a minute to wake |

## 6. Health checks and monitoring

- `GET /health`: the API process is up (Render's health check).
- `GET /health/ready`: the API can reach the database and Redis.
- Errors: API through sentry-sdk; web server errors through `onRequestError`; browser errors in the app
  through `/app/client-error`, forwarded by the web server. None sends personal data, cookies, query
  strings, request bodies or AI prompts (SOFT_LAUNCH A8).

## 7. Free-plan limits to know

- Render services sleep after 15 minutes without visits; the next visit takes about a minute. The
  workspace has 750 free instance hours a month, so the services are not kept awake around the clock.
- The Supabase free project pauses after 7 days without use (restore it in the dashboard) and has no
  backups of its own (section 5).
- Cloudflare's free AI allowance is about 35–40 AI requests a day for all companies together
  (SOFT_LAUNCH A6). When it runs out, the app says so and it resets at 00:00 UTC.
- Supabase's built-in email reaches only the founder's Supabase team (SOFT_LAUNCH B1).

## 8. Production (Phase 11, not decided)

Production needs the founder's decisions on hosting, a domain (B2), an email service (B1) and paid
plans where the free ones stop being enough. CLOUD_PLATFORM_PLAN.md section 3 lists when to upgrade.
Until then nothing in this document is production.
