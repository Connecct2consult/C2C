# Connect2Consult (C2C) — Project Status

| | |
|---|---|
| **Last updated** | 2026-12-13 |
| **Current phase** | **Phase 1 — Foundation (M1): in progress.** Backend core done and tested; web shell built; local Supabase blocked by Docker |
| **Blocking** | Nothing. Docker, local Supabase (Postgres 17, Auth) and Redis run since 2026-12-12 |
| **Project folder** | `D:\AI-Lab\c2c` (git on `main`; first commit `5bfdf7a`, not pushed — no GitHub repo yet) |

## 1. Overall status

| Category | Detail |
|---|---|
| **Implemented and tested** | API core (config, logging, errors, JWT verification, tenant-scoped sessions, permission guards, audit, security headers, Redis rate limiting, two-factor enforcement); two-factor sign-in screens (Security page, code step at login); C2C staff screens (staff home, client organisations, staff activity log); organisation settings screen (rename, delete); local sample-data generator; identity (`/v1/me` incl. platform role); organisations (create, rename, soft delete), members and invitations; platform staff roles (operator CLI) and metadata-only staff directory; PostgreSQL schema with RLS and 9 seeded roles; web helpers, security headers, i18n and formatting |
| **Verified end-to-end (2026-12-12, local Supabase)** | Sign-up and login (UI and Supabase API, ES256 tokens via JWKS); tampered token rejected; protected pages redirect to login and back; org creation; invite created, refused for the wrong signed-in user, accepted by the invitee; invitee sees members read-only; logout; Supabase REST can't reach app tables |
| **Written, never run** | GitHub Actions CI (no GitHub repo yet) |
| **Simulated** | Nothing |
| **Pending in Phase 1** | Engineering items done 2026-12-14: two-factor recovery codes and operator reset, in-app 404 page, API types generated from OpenAPI (checked in CI), tighter CSP, dev-only "instant navigation" warnings silenced. CSP decision D-30 accepted (keep fast pages). Still open: a GitHub repository (E0-4), the first CI run |

## 2. Phase tracker

| Phase | Name | Milestone | Status | Notes |
|---|---|---|---|---|
| 0 | Discovery & audit | — | ✅ Complete | Decisions approved 2026-12-12 |
| — | Environment & repo | M0 | 🟡 Partial | Done: location, git init, pnpm, uv. Blocked: Docker/WSL2 virtualization. Done: git identity. Pending: GitHub repo |
| 1 | Foundation | M1 | 🔄 In progress | See §3 |
| 4a/6a | AI walking skeleton | M2 | ⏳ Pending | Needs AI budget decision (D-09) |
| 2 | Website | M3 | 🟡 Built, ready for founder review | 12 public pages, sign-in pages restyled, contact and booking forms saved to the database, staff screen for requests. Draft wording and placeholders until the founder supplies logo, copy, contact details and legal review. See [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md) and MASTER_BACKLOG E3 |
| 3–11 | Remaining phases | M4–M13 | ⏳ Pending | — |

## 3. Phase 1 acceptance criteria (EXECUTION_PLAN M1)

| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | Starts locally from a fresh clone with the README | ✅ Done locally | Full stack ran 2026-12-12: Supabase + Redis + API (`/health/ready` ok) + web. Not yet tried from a fresh clone on another machine |
| 2 | `/health` reports DB/Redis connectivity | 🟡 Partial | DB check implemented and tested; Redis check comes with the worker (M2) |
| 3 | Register, verify, log in/out; MFA can be enabled | ✅ Verified locally | Register, log in, log out and two-factor sign-in (switch on, code at login, switch off) tested in the browser against local Supabase. Email confirmation is off locally |
| 4 | Create an org; invite a second user who joins with a role | ✅ API tested + verified in browser | `test_invitation_flow_and_single_use`, `test_register_create_org_and_list` |
| 5 | Cross-tenant isolation (API 404 + SQL RLS zero rows) | ✅ Tested | `test_customer_a_cannot_access_customer_b_via_api`, `test_rls_blocks_cross_tenant_reads_in_sql`, `test_rls_blocks_self_insertion_into_foreign_org` |
| 6 | Permission checks enforced | ✅ Tested | `test_viewer_cannot_invite_or_manage`, `test_admin_cannot_escalate_to_owner`, `test_last_owner_cannot_leave_or_be_demoted` |
| 7 | Auth events and role changes audited | 🟡 Partial | Org, invitation, role and membership events tested (`test_audit_trail_written_and_append_only`). Sign-in events live in Supabase's own log, not yet mirrored |
| 8 | CI green | ⏳ Not run | Workflow written; no GitHub repository yet |

Test totals: **58 API tests, 41 web unit tests and 8 Playwright browser tests, all passing** (2026-12-13). See TESTING.md.

## 4. Part 23 MVP checklist

| # | Criterion | Status |
|---|---|---|
| 2 | Users can register and authenticate | ✅ Verified locally, including two-factor sign-in |
| 3 | Organisations can be created | ✅ API tested |
| 4 | Multi-tenancy works | ✅ API + RLS tested |
| 5 | Role permissions work | ✅ Tested for Phase 1 permissions |
| 18 | Audit logs work | ✅ Partial (tenancy events) |
| 20 | Documentation complete | In progress (12 of 14 Part 24 docs exist in some form) |
| all others | — | Pending |

## 5. Problems found this phase
1. **WSL2 can't start.** The message blames virtualization, but the cause is that Windows features enabled on
   2026-12-12 need a full restart; the PC last truly restarted on 2026-11-15. No BIOS change needed.
2. **Smart App Control (enforce)** blocks unsigned native binaries. Worked around: `python -m` launchers and
   pure-Python SQLAlchemy. mypy can't run locally (D-22).
3. ~~Git identity was the placeholder "Your Name"~~ — **resolved 2026-12-12** (set to the founder's name and account email).
4. `D:\AI-Lab\c2c\freellmapi\` is an unrelated project (about 1,650 files) that the app copied in from this
   session's old scratch folder. **Kept on purpose as a superseded folder (founder decision 2026-12-12).** It's
   excluded from git through `.git/info/exclude` and is not part of C2C.
5. The old folder `C:\Users\DELL\C2C AI` (with a stale copy of the Phase 0 docs) no longer exists; it was found
   removed on 2026-12-12. The live documents are in `D:\AI-Lab\c2c\docs`.
6. A bug was caught by the RLS tests and fixed: the audit insert used `RETURNING`, which would have failed for any
   user without `audit.read`.

7. D-25 (proposed) narrows approved D-18: one English locale now, URL locale prefixes with the Phase 2 website. **Needs the founder's OK.**

## 6. External dependencies tracker

| Dependency | Needed for | Status |
|---|---|---|
| Full Windows restart for WSL2/Docker | M1 completion | ✅ Done 2026-12-12 |
| Git identity + private GitHub repo | First commit, CI | Identity done; GitHub repo not created |
| Brand assets | M3 | Not provided |
| AI provider account(s) + dev budget (D-09) | M2 | Not decided |
| Stripe test keys | M8 | Not provided |
