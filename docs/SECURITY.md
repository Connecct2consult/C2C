# Security (Phase 1 state)

Implemented and tested:
- **Authentication:** Supabase JWTs verified server-side (signature, `exp`, `aud`, `iss`, required `email`). Asymmetric
  JWKS by default; HS256 only if a legacy secret is configured. `alg=none` is rejected.
- **Tenant isolation, two layers:**
  1. The API never trusts a client-supplied org id. Membership is verified per request; non-members get 404.
  2. PostgreSQL RLS on every tenant table, keyed on transaction-local `app.current_user_id` / `app.current_org_id`.
     The API connects as `c2c_api` (non-owner, NOBYPASSRLS).
- App tables live in schema `c2c`, which Supabase's auto-generated REST API does not expose. `anon`/`authenticated`
  have all privileges revoked.
- **RBAC:** permission-based guards; roles are bundles. No privilege escalation: you can only grant roles whose
  permissions you hold. The last owner cannot leave or be demoted.
- **Invitations:** 256-bit random tokens, stored only as SHA-256 hashes, single-use, 7-day expiry, bound to the
  invitee's email, revocable.
- **Audit:** append-only `audit_logs` (the API role has INSERT/SELECT only), covering org creation, invitations, role
  changes, removals and leaving.
- **Web:** open-redirect guard on `?next=`; generic login and sign-up errors (no account enumeration); auth cookies
  managed by `@supabase/ssr`; security decisions made by the API, never the UI.
- **Headers:**
  - API: `nosniff`, `DENY` framing, `no-referrer`, a `default-src 'none'` CSP, `Cache-Control: no-store` on `/v1/*`,
    HSTS in production.
  - Web: a CSP (`frame-ancestors 'none'`, `object-src 'none'`, `form-action 'self'`), the same framing and nosniff
    rules, HSTS in production, no `X-Powered-By`.
  - Client request IDs are accepted only in a safe charset.
- **Organisation lifecycle:** renaming needs `org.update` and deleting needs `org.delete`, enforced by a DB trigger as
  well as the API. Delete is a soft delete that needs the typed org name. Slugs can't change.
- **Platform staff (D-26):** roles are granted only by an operator CLI with owner credentials. Staff see org metadata,
  never tenant content. Grants, revokes and listings are audited.
- **Pre-commit hook** (`.githooks/pre-commit`): refuses spreadsheets, bank exports, keys and `.env` files, plus
  obvious live secrets. Runs ruff and eslint.

- **Rate limiting (Redis):**
  - Per signed-in user, never per IP: all browser traffic reaches the API through the Next.js server.
  - Limits: 300 requests/min overall; 10 org creations/hour; 30 invitations/hour; 10 invitation acceptances per 10 min
    (stops token guessing).
  - Over the limit returns 429 with `Retry-After`.
  - If Redis is down, requests are allowed and a warning is logged (fail-open); `/health/ready` reports it.
  - Redis is required outside development.
- **Local seed script** refuses to run unless `ENVIRONMENT=development` and every URL is on this machine. The
  Supabase admin key lives only in the git-ignored root `.env`, and only that script reads it.

- **Two-factor sign-in (D-27):**
  - Authenticator-app codes (TOTP) through Supabase Auth; the Security page sets it up and turns it off
    (turning off needs a current code).
  - Once on, the API refuses any session that has not passed the code step (`403 mfa_required`). It asks
    the database through `c2c.current_user_has_mfa()`, which answers only for the signed-in person; the API
    role cannot read Supabase's factor table.
  - Staff tools and deleting an organisation always need a two-factor session.
  - Not yet: recovery codes or a second factor for a lost phone (operator procedure needed first).

- **Staff screens** (`/app/platform`): only for people holding a staff role, which only the operator command
  can give. Staff see client organisation metadata (name, short name, member count, dates, status) and a
  staff-only activity log (`c2c.platform_audit_log()`: platform events only, no client activity, no IP
  addresses). Both need a two-factor session, and opening either is recorded.

Pending (tracked in MASTER_BACKLOG): MFA recovery codes, a strict nonce-based CSP
(scripts currently allow `'unsafe-inline'`), time-limited support access, dependency scanning. Full gitleaks scanning
runs in CI only.
