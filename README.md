# Connect2Consult (C2C)

AI-native consulting and business-operations platform. Governing spec: *C2C Master Execution Plan v1.0*.
Current status: **Phase 1 (Foundation) in progress** — see [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md).

## Repository layout

```text
apps/api/          FastAPI modular monolith (Python 3.12, uv) — identity, tenancy, RBAC, audit
apps/web/          Next.js 16 app (TypeScript, Tailwind 4) — public site, auth, client portal shell
infrastructure/    Supabase local stack config (Postgres + Auth + Storage)
scripts/           Database bootstrap SQL
docs/              Audit, architecture, backlog, status, decisions, plan, setup, testing, security
```

## Quick start

Full instructions, including Windows-specific notes: [docs/ENVIRONMENT_SETUP.md](docs/ENVIRONMENT_SETUP.md).

```bash
pnpm install                          # web + Supabase CLI
(cd apps/api && uv sync)              # API

pnpm api:test                         # API tests (embedded Postgres; no Docker needed)
pnpm test:web && pnpm build:web       # web tests and build

# Needs Docker running:
pnpm supabase:start && docker compose up -d
pnpm api:migrate                      # then run scripts/db-bootstrap.sql once
pnpm api:dev                          # http://127.0.0.1:8000/docs
pnpm dev:web                          # http://localhost:3000
pnpm seed:local                       # optional: synthetic demo data
pnpm test:e2e                         # browser tests
```

## Ground rules
- No secrets in git: copy `.env.example` → `.env` (root) and `apps/web/.env.example` → `apps/web/.env.local`.
- Synthetic data only — never real client files (DECISION_LOG D-17).
- The browser never reads data directly; FastAPI is the only data gateway and PostgreSQL RLS is the second wall (D-06).
