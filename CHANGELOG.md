# Changelog

## Unreleased — Phase 1 Foundation (in progress)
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

## Phase 0 — 2026-12-12
- Discovery audit and planning documents in `docs/`.
