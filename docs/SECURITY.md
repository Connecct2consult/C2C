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
  Supabase admin key lives only in the git-ignored root `.env`. Only that script, the API server
  (recovery codes) and the `reset-mfa` operator command read it.

- **Two-factor sign-in (D-27):**
  - Authenticator-app codes (TOTP) through Supabase Auth; the Security page sets it up and turns it off
    (turning off needs a current code).
  - Once on, the API refuses any session that has not passed the code step (`403 mfa_required`). It asks
    the database through `c2c.current_user_has_mfa()`, which answers only for the signed-in person; the API
    role cannot read Supabase's factor table.
  - Staff tools and deleting an organisation always need a two-factor session.
  - Authenticator-app two-factor is included free on every Supabase plan (checked 2026-12-14). SMS
    two-factor is a paid add-on and is not used.

- **Lost phone: recovery codes** (`c2c.mfa_recovery_codes`, migration `0006`):
  - After switching two-factor on, a person creates 10 one-time codes on the Security page. They are shown
    once, and only SHA-256 hashes are stored. Each code carries 80 random bits, so a stolen hash cannot be
    guessed back. Row-level security limits every row to its owner.
  - Creating codes needs a two-factor session. Creating a new set cancels the old one, and switching
    two-factor off deletes them.
  - At the code step, "Lost your phone?" accepts a recovery code
    (`POST /v1/me/mfa/recover`, the only endpoint a password-only session may use while two-factor is on).
    - **Valid code:** the API removes the person's factors through the Supabase admin API and cancels all
      their codes. The person can then log in with their password and set two-factor up again.
    - **Admin call fails:** the code is not used up.
  - Limits and records:
    - At most 5 attempts per person per 15 minutes.
    - Successes and failures are both recorded in the audit log.
  - The admin key (`SUPABASE_SECRET_KEY`) is read only by the API server and operator scripts. It never
    reaches the browser.

- **Operator procedure: phone and codes both lost.** Never on the strength of an email alone.
  1. Confirm the request comes from the account's email address. Reply to that address, not to a new one.
  2. Verify identity out of band: a video call matching a government photo ID to the account holder, or,
     for a client user, confirmation from that organisation's owner through a separate channel.
  3. Run, from `apps/api` with `MIGRATION_DATABASE_URL`, `SUPABASE_URL` and `SUPABASE_SECRET_KEY` set:
     `uv run python -m c2c_api.cli reset-mfa --email PERSON --reason "how identity was verified, ticket id"`.
     The reason is required, and the command records `mfa.reset_by_operator` in the audit log.
  4. Tell the person to set up two-factor and create new recovery codes straight away.

- **Staff screens** (`/app/platform`): only for people holding a staff role, which only the operator command
  can give. Staff see client organisation metadata (name, short name, member count, dates, status) and a
  staff-only activity log (`c2c.platform_audit_log()`: platform events only, no client activity, no IP
  addresses). Both need a two-factor session, and opening either is recorded.

- **Content Security Policy (D-30):**
  - Scripts still allow `'unsafe-inline'`. Next.js documents nonce-based CSP as incompatible with Partial
    Prerendering / Cache Components, which the app uses for fast pre-built page shells. Hashes cannot
    cover the per-request inline scripts either.
  - Mitigations:
    - React escapes all output.
    - The only raw-HTML insertions are the fixed theme script and JSON-LD, which escapes `<`.
    - Inputs are validated on the server.
    - Other directives are strict: `default-src 'self'`, `object-src 'none'`, `frame-src 'none'`,
      `frame-ancestors 'none'`, `base-uri 'self'` and `form-action 'self'`.
    - `frame-src` is `'none'` unless `CAL_BOOKING_URL` is set; then it allows only that booking calendar's
      origin, for the iframe on /book-consultation (E3-7). The site itself still can't be framed.
    - On https sites, `upgrade-insecure-requests` is added.
  - Founder accepted this trade-off on 2026-12-14; it is revisited at the Phase 11 security review.

Company files (E7-1, E7-2, decision D-34):
- Files are in a private bucket that only the API reaches, with `SUPABASE_SECRET_KEY`. There are no public or
  signed links: every open and download goes through the API, which checks the person's permission, and
  downloads are recorded (ids only, never names).
- Only PDF, DOCX, XLSX, CSV and TXT, judged by contents as well as name. Macros and archives that unpack too
  large are refused. Files are always sent as downloads, so none can run as a page of the site.
- With our own virus scanner (`CLAMAV_HOST`) every file is checked before it is saved. Without it only companies
  with made-up data may add files; an outside service, Cloudmersive, checks those when `CLOUDMERSIVE_API_KEY` is set
  (D-36). Anything but a clear "clean" answer refuses the file.
- Text is read in a separate process with a time and memory limit and none of the server's settings or keys.

Dependency alerts: GitHub Dependabot (`.github/dependabot.yml`) plus gitleaks in CI.

Pending (tracked in MASTER_BACKLOG): time-limited support access (E9-9, Phase 3); branch protection on `main` (needs a paid GitHub plan).
Full gitleaks scanning runs in CI only.
