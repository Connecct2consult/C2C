# Connect2Consult (C2C) — Project Status

| | |
|---|---|
| **Last updated** | 2026-12-12 |
| **Current phase** | **Phase 1 — Foundation (M1): in progress.** Backend core done and tested; web shell built; local Supabase blocked by Docker |
| **Blocking** | Docker/WSL2 can't start (virtualization not available) |
| **Project folder** | `D:\AI-Lab\c2c` (git on `main`, **no commits yet**) |

## 1. Overall status

| Category | Detail |
|---|---|
| **Implemented and tested** | API core (config, logging, errors, JWT verification, tenant-scoped sessions, permission guards, audit); identity (`/v1/me`); organisations, members and invitations; PostgreSQL schema with RLS and 9 seeded roles; web unit-tested helpers |
| **Implemented, not yet tested end-to-end** | Web auth (Supabase login/register/callback), protected app shell, org creation, members and invitation UI. All of these need a running Supabase, which needs Docker |
| **Written, never run** | Supabase local config, Redis compose, GitHub Actions CI |
| **Simulated** | Nothing |
| **Pending in Phase 1** | i18n (`next-intl`), OpenAPI client generation, rate limiting, MFA enrolment UI, platform-role APIs (founder/admin gating), org rename/soft-delete, Playwright E2E, synthetic seed generator, pre-commit hooks, ARCHITECTURE.md / DATABASE_SCHEMA.md |

## 2. Phase tracker

| Phase | Name | Milestone | Status | Notes |
|---|---|---|---|---|
| 0 | Discovery & audit | — | ✅ Complete | Decisions approved 2026-12-12 |
| — | Environment & repo | M0 | 🟡 Partial | Done: location, git init, pnpm, uv. Blocked: Docker/WSL2 virtualization. Done: git identity. Pending: GitHub repo |
| 1 | Foundation | M1 | 🔄 In progress | See §3 |
| 4a/6a | AI walking skeleton | M2 | ⏳ Pending | Needs AI budget decision (D-09) |
| 2 | Website | M3 | ⏳ Pending | Needs brand assets + copy |
| 3–11 | Remaining phases | M4–M13 | ⏳ Pending | — |

## 3. Phase 1 acceptance criteria (EXECUTION_PLAN M1)

| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | Starts locally from a fresh clone with the README | 🟡 Partial | API serves (`/health` 200; `/health/ready` correctly reports 503 with no DB); web builds. Full stack not run: Docker blocked |
| 2 | `/health` reports DB/Redis connectivity | 🟡 Partial | DB check implemented and tested; Redis check comes with the worker (M2) |
| 3 | Register, verify, log in/out; MFA can be enabled | 🟡 Partial | Code written and type-checked; **not exercised against Supabase**. MFA UI pending |
| 4 | Create an org; invite a second user who joins with a role | ✅ API tested | `test_invitation_flow_and_single_use`, `test_register_create_org_and_list` |
| 5 | Cross-tenant isolation (API 404 + SQL RLS zero rows) | ✅ Tested | `test_customer_a_cannot_access_customer_b_via_api`, `test_rls_blocks_cross_tenant_reads_in_sql`, `test_rls_blocks_self_insertion_into_foreign_org` |
| 6 | Permission checks enforced | ✅ Tested | `test_viewer_cannot_invite_or_manage`, `test_admin_cannot_escalate_to_owner`, `test_last_owner_cannot_leave_or_be_demoted` |
| 7 | Auth events and role changes audited | 🟡 Partial | Org, invitation, role and membership events tested (`test_audit_trail_written_and_append_only`). Sign-in events live in Supabase's own log, not yet mirrored |
| 8 | CI green | ⏳ Not run | Workflow written; no GitHub repository yet |

Test totals: **35 API tests and 23 web tests, all passing** (2026-12-12). See TESTING.md.

## 4. Part 23 MVP checklist

| # | Criterion | Status |
|---|---|---|
| 2 | Users can register and authenticate | Code complete, not E2E-verified |
| 3 | Organisations can be created | ✅ API tested |
| 4 | Multi-tenancy works | ✅ API + RLS tested |
| 5 | Role permissions work | ✅ Tested for Phase 1 permissions |
| 18 | Audit logs work | ✅ Partial (tenancy events) |
| 20 | Documentation complete | In progress (11 of 14 Part 24 docs exist in some form) |
| all others | — | Pending |

## 5. Problems found this phase
1. **WSL2 can't start: virtualization isn't enabled.** This blocks Docker and therefore local Supabase. It also
   corrects my Phase 0 audit, which wrongly called the firmware reading normal.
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

## 6. External dependencies tracker

| Dependency | Needed for | Status |
|---|---|---|
| Virtualization for WSL2/Docker | M1 completion | **Blocked**: founder to check BIOS / VirtualMachinePlatform |
| Git identity + private GitHub repo | First commit, CI | Identity done; GitHub repo not created |
| Brand assets | M3 | Not provided |
| AI provider account(s) + dev budget (D-09) | M2 | Not decided |
| Stripe test keys | M8 | Not provided |
