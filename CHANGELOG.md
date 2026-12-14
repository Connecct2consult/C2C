# Changelog

## Unreleased — Phase 1 Foundation (in progress)
### Added since the first commit
- Two-factor recovery for a lost phone:
  - 10 one-time recovery codes on the Security page, shown once; only hashes are stored (migration `0006`).
  - "Lost your phone?" at the code step switches two-factor off with a code.
  - Operator `reset-mfa` command with a required reason, plus an identity-check procedure (SECURITY.md).
- In-app "page not found" screen that keeps the sidebar.
- Web types generated from the API's OpenAPI description (`pnpm api:types`); CI fails if they are stale.
- CSP adds `frame-src 'none'`, and `upgrade-insecure-requests` on https sites. Founder kept fast
  pre-built pages over strict nonces (D-30).
- Next.js dev-only "instant navigation" checker limited to opted-in pages: it crashed inside Next 16.5.1.
- Playwright waits up to 15 s per check.
- C2C staff screens: staff home (role and what it allows), client organisation list, staff activity
  log (new `GET /v1/platform/audit`). Metadata only; two-factor required; every opening recorded.
- Two-factor sign-in with an authenticator app: Security page, code step at login, API refuses
  password-only sessions once it is on; staff tools and organisation deletion need it (D-27).
- Rate limiting per user in Redis (429 + Retry-After, fail-open, readiness check); Redis in CI.
- Organisation settings screen: rename, and delete with typed confirmation (owners only).
- Invitation flow keeps the invitation through sign-up; the invitation page shows who is signed in and
  lets them switch account.
- `pnpm seed:local`: synthetic demo companies and people via the real sign-up and API paths.
- Playwright browser tests (`pnpm test:e2e`) and a CI `e2e` job (not yet run).
- Organisation rename and soft delete (typed-name confirmation), with a DB trigger that separates
  `org.update` from `org.delete` and makes slugs immutable (migration `0002`).
- Platform staff roles: granted only via `python -m c2c_api.cli`. `/v1/me` reports the platform role.
  `GET /v1/platform/orgs` gives a metadata-only directory. All of it audited.
- Security headers on API and web. Client request IDs restricted to a safe charset.
- `next-intl` with all interface text in `messages/en.json`; `lang`/`dir` from the locale; money, number
  and date formatting helpers.
- Sign-up errors made generic (no account enumeration).
- Pre-commit hook (`.githooks/`), `.gitattributes` (LF), gitleaks allowlist for test constants.
- Docs: DATABASE_SCHEMA.md; decisions D-25 (proposed) and D-26.

### In the first commit
- Monorepo: pnpm workspace (`apps/web`), uv project (`apps/api`), Supabase local config, Redis compose, CI workflow.
- API: settings, structured logging with request IDs, consistent error envelope, Supabase JWT verification
  (JWKS or HS256), tenant-scoped DB sessions, permission guards, append-only audit writer.
- API endpoints: `/health`, `/health/ready`, `/v1/me`, organisations (create/list/get), members (list/change role/
  remove/leave), invitations (create/revoke/accept).
- Database: schema `c2c` with users, organizations, roles, permissions, members, platform role assignments,
  invitations, audit logs; Row Level Security on all tenant tables; 9 seeded roles, 28 permissions.
- Web: design tokens (draft), light/dark toggle, placeholder wordmark, login/register, auth callback, protected app
  shell, organisation creation, members table with role changes, invitation creation and acceptance.
- Tests: 35 API tests (incl. cross-tenant API + SQL-level RLS suite) and 23 web unit tests.
- Now: 45 API tests and 35 web tests (API suite also passes on PostgreSQL 17).
- 2026-12-12: full local stack running; sign-up, login, org creation and invitations verified in the browser. Fixed a Next.js prerender warning in the Supabase client (`io()`), moved the dev badge off the sidebar controls.

## Phase 0 — 2026-12-12
- Discovery audit and planning documents in `docs/`.
