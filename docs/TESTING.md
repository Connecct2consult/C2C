# Testing

| Suite | Command | What it covers | Last run |
|---|---|---|---|
| Rate limiting | `pnpm api:test` with `TEST_REDIS_URL` | Per-user counting and Retry-After; other users unaffected; invitation-token guessing throttled (429 after 10); fails open when Redis is down; readiness reports Redis | 2026-12-12: **pass** |
| API unit | `pnpm api:test` (part of) | Permission catalogue invariants (9 roles, payroll confidentiality, monotonic ladder); JWT rejection (expired, wrong audience/issuer/signature, no email, `alg=none`, garbage); liveness; security headers; request-ID sanitising | 2026-12-12: **pass** |
| API DB (real PostgreSQL 16) | `pnpm api:test` | Migration applies; runtime role is not superuser and has no BYPASSRLS; registration, org creation; **cross-tenant isolation via API (404, indistinguishable from non-existent)**; **RLS blocks cross-tenant reads and inserts in raw SQL even with a forged org context**; no context → no rows; invitation single use, email binding, revocation, expiry; viewer cannot invite/manage; admin cannot escalate to owner; last owner protected; leaving removes access; audit trail written and append-only. **Org lifecycle:** rename audited, employee can't rename, DB trigger splits update/delete rights and makes slug immutable, delete needs typed confirmation and `org.delete`, deleted org vanishes for every member (data kept). **Platform staff:** customers get 403, the API role can't self-grant staff roles, CLI grant gives a metadata-only directory (still 404 on tenant endpoints), grants and listings audited, revoke removes access | 2026-12-12: **pass** |
| Web unit | `pnpm test:web` | Route protection list; open-redirect guard; nav permission filtering; API error parsing; credential validation; security headers; RTL direction; exact decimal money and date formatting; role labels exist | 2026-12-12: **pass** (35) |
| Web build/types/lint | `pnpm build:web`, `pnpm typecheck:web`, `pnpm lint:web` | Compiles, types, lint rules | 2026-12-12: **pass** |
| Browser E2E (Playwright, Edge locally / Chromium in CI) | `pnpm test:e2e` (needs Supabase + API running) | Signed-out redirect; open-redirect guard on login; owner creates org and invites a new person; a different signed-in user is refused and can switch account from the invitation page; invitee signs up via the link, returns to it, joins as Finance Manager, sees members read-only and no Settings; link is single-use; owner renames and deletes an org (wrong confirmation refused; deleting asks for two-factor first); two-factor: switch on with a real authenticator code, code step at every login, pages stay closed until it is entered, **the API refuses the password-only session (real Supabase factor table)**, wrong code refused, switch off with a code; owners reminded until it is on | 2026-12-13: **pass** (7) |
| Staff screens (browser) | `pnpm test:e2e` | Clients have no staff area; a staff role can only be given by the operator command; an employee sees the client list (name, member count, status) only after two-factor, cannot open a client's own pages, and has no activity log; an administrator's activity log shows plain-language staff events and no client names | 2026-12-13: **pass** |
| Staff activity log (API) | `pnpm api:test` | Staff events only, no customer activity or names; needs `platform.audit.read` and a two-factor session; viewing it is itself recorded | 2026-12-13: **pass** |
| Two-factor rules (API) | `pnpm api:test` | Password-only session refused once MFA is on; unfinished set-up does not lock out; one person's MFA does not affect another; the database helper cannot be asked about other accounts; deleting an org and staff tools need a two-factor session | 2026-12-13: **pass** |
| Manual E2E (browser, local Supabase) | see PROJECT_STATUS §1 | Sign-up, login, logout, protected redirects, org creation, invitation (wrong user refused, invitee accepted, read-only member view), tampered token, Supabase REST blocked | 2026-12-12: **pass** |
| CI | `.github/workflows/ci.yml` | All of the above, plus mypy and gitleaks, on Linux with a pgvector service container | **Never run** — no GitHub repository yet |

Totals on 2026-12-13: **58 API tests (3 need Redis), 41 web unit tests, 8 browser tests, all passing.** Also smoke-tested: the built web app serves security headers, redirects signed-out users to `/login?next=…`, and renders `lang`/`dir` from the locale.

## Not yet tested (honest gaps)
- (Done 2026-12-12: all 45 API tests also pass on Supabase's PostgreSQL 17 with `TEST_DATABASE_URL`.)
- mypy (blocked locally by Smart App Control; runs in CI).
- The CI `e2e` job (written, never run: no GitHub repo yet).

## Rules
- DB tests run against real PostgreSQL, never SQLite (RLS must be exercised).
- All test data is synthetic (`example.com` addresses, random UUIDs).
