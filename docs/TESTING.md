# Testing

| Suite | Command | What it covers | Last run |
|---|---|---|---|
| API unit | `pnpm api:test` (part of) | Permission catalogue invariants (9 roles, payroll confidentiality, monotonic ladder); JWT rejection (expired, wrong audience/issuer/signature, no email, `alg=none`, garbage); liveness | 2026-12-12: **pass** |
| API DB (real PostgreSQL 16) | `pnpm api:test` | Migration applies; runtime role is not superuser and has no BYPASSRLS; registration, org creation; **cross-tenant isolation via API (404, indistinguishable from non-existent)**; **RLS blocks cross-tenant reads and inserts in raw SQL even with a forged org context**; no context → no rows; invitation single use, email binding, revocation, expiry; viewer cannot invite/manage; admin cannot escalate to owner; last owner protected; leaving removes access; audit trail written and append-only | 2026-12-12: **pass** |
| Web unit | `pnpm test:web` | Route protection list; open-redirect guard; nav permission filtering; API error parsing; credential validation | 2026-12-12: **pass** (23) |
| Web build/types/lint | `pnpm build:web`, `pnpm typecheck:web`, `pnpm lint:web` | Compiles, types, lint rules | 2026-12-12: **pass** |
| CI | `.github/workflows/ci.yml` | All of the above, plus mypy and gitleaks, on Linux with a pgvector service container | **Never run** — no GitHub repository yet |

Totals on 2026-12-12: **35 API tests, 23 web tests, all passing.**

## Not yet tested (honest gaps)
- End-to-end sign-up/login against Supabase Auth (blocked: Docker, see ENVIRONMENT_SETUP §3.1).
- Browser E2E (Playwright) of the web flows.
- PostgreSQL 17 (Supabase local) — tests ran on 16.
- mypy (blocked locally by Smart App Control; runs in CI).

## Rules
- DB tests run against real PostgreSQL, never SQLite (RLS must be exercised).
- All test data is synthetic (`example.com` addresses, random UUIDs).
