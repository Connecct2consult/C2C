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
- **Web:** open-redirect guard on `?next=`; generic login error (no account enumeration); auth cookies managed by
  `@supabase/ssr`; security decisions made by the API, never the UI.

Pending (tracked in MASTER_BACKLOG): rate limiting (E1-13), MFA enrolment UI, security headers/CSP, pre-commit secret
scanning (gitleaks runs in CI only), platform-role APIs and support-access grants, dependency scanning.
