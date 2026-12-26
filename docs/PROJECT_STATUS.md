# Connect2Consult (C2C) — Project Status

| | |
|---|---|
| **Last updated** | 2026-12-24 (header and phase tracker; sections 1 and 3 still describe 2026-12-17) |
| **Current phase** | **Phase 5 — AI employees: in progress** (instructions v2, 50-case evaluation with answer checks, AI tools on real records). Phase 4 (AI orchestration) and Phase 6 (tasks and approvals) are built. Phases 1–3 complete; website live on GitHub Pages, hidden from search engines until switched on |
| **Soft launch** | Pilot checklist with owners and status: [SOFT_LAUNCH.md](SOFT_LAUNCH.md) (started 2026-12-22) |
| **Blocking** | File upload for real clients (E7-1) waits for a server for the virus scanner (the founder's Oracle account); test companies can use it. The soft launch waits for founder decisions: see [SOFT_LAUNCH.md](SOFT_LAUNCH.md) A10, A11 and B1 |
| **Project folder** | `D:\AI-Lab\c2c` (git on `main`, pushed to GitHub repo `Connecct2consult/C2C`, public since 2026-12-17) |

## 1. Overall status

| Category | Detail |
|---|---|
| **Implemented and tested** | API core (config, logging, errors, JWT verification, tenant-scoped sessions, permission guards, audit, security headers, Redis rate limiting, two-factor enforcement); two-factor sign-in screens (Security page, code step at login); C2C staff screens (staff home, client organisations, staff activity log); organisation settings screen (rename, delete); local sample-data generator; identity (`/v1/me` incl. platform role); organisations (create, rename, soft delete), members and invitations; platform staff roles (operator CLI) and metadata-only staff directory; PostgreSQL schema with RLS and 9 seeded roles; web helpers, security headers, i18n and formatting |
| **Verified end-to-end (2026-12-12, local Supabase)** | Sign-up and login (UI and Supabase API, ES256 tokens via JWKS); tampered token rejected; protected pages redirect to login and back; org creation; invite created, refused for the wrong signed-in user, accepted by the invitee; invitee sees members read-only; logout; Supabase REST can't reach app tables |
| **CI on GitHub** | Green since 2026-12-15 (run #17, commit `596a80a`): API lint/types/tests, web lint/types/tests/build, secret scan, and 9 browser tests against a full local stack |
| **Simulated** | Nothing |
| **Pending in Phase 1** | Nothing. Moved out: time-limited support access (Phase 3, E9-9); branch protection (needs a paid GitHub plan) |

## 2. Phase tracker

| Phase | Name | Milestone | Status | Notes |
|---|---|---|---|---|
| 0 | Discovery & audit | — | ✅ Complete | Decisions approved 2026-12-12 |
| — | Environment & repo | M0 | ✅ Done | Folder, git, pnpm, uv, Docker/WSL2, private GitHub repo. Branch protection deferred (paid plan) |
| 1 | Foundation | M1 | ✅ Complete | All Phase 1 acceptance criteria met; CI green on GitHub (2026-12-15) |
| 4 | AI orchestration | M2, M4 | ✅ Built (2026-12-18 to 12-20) | AI gateway on Cloudflare Workers AI free plan with a simulated provider and free test backups for made-up-data companies only (D-09); AI employees and the Executive-to-specialist hand-off; live progress; request limits and recovery; usage records; prompt versions; agent memory; staff execution log; credits wallet and ledger (E4-1 to E4-8, E2-7). Acceptance evidence: section 4 |
| 2 | Website | M3 | 🟢 Live (GitHub Pages) | 12 public pages, sign-in pages restyled, contact and booking forms saved to the database, staff screen for requests. Wording approved by the founder 2026-12-17; live at https://connecct2consult.github.io/C2C/, hidden from search engines until switched on. Still open: office address, contact details, legal company name, team profiles, and the legal review of the privacy and terms pages. See [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md) and MASTER_BACKLOG E3 |
| 3 | Dashboards | M9 | ✅ Complete (Phase 3 scope) | All five Phase 3 acceptance criteria met (section 3, 2026-12-17). Built: app frame, business records (clients, projects, requests, deliverables), company overview, founder overview and sales pipeline, support access, admin users and health, notifications and search, metric definitions and saved reports. The AI, approvals, knowledge, billing and finance parts of the three dashboards are labelled on screen with the phase that brings them (4–9); M9 is fully closed when those phases add them |
| 5 | AI employees | M5 | 🟡 In progress | Instructions v2 and a 50-case evaluation with answer checks; routine runs on NVIDIA, final checks on Cloudflare only; AI tools on company records (E5-6) |
| 6 | Tasks and approvals | M6 | ✅ Built | Command Center in three panels, follow-ups with conversation history, download as PDF, Word or Excel, approvals with levels and no self-approval, approvals inbox and notifications, credits and usage page (E6-1 to E6-6, E8-5). Attachments from Files on the test link since 2026-12-26 (E6-2) |
| 7 | Knowledge and documents | M7 | 🔄 In progress | Files page and text reading built (E7-1, E7-2), open to test companies only until a virus scanner runs (Oracle). Search inside files by meaning and words, only within what each person may see, and file versions on the test link since 2026-12-26 (E7-3 to E7-5, 2026-12-25). AI employees answer from those files and name the file each fact came from (E7-6), also on the test link since 2026-12-26; text in pictures and scanned pages is read too (E7-7). **Left:** the virus scanner, and the final Cloudflare check of all AI cases |
| 8 | Billing | M8 | ⏳ Not started | Billing by hand during the pilot (SOFT_LAUNCH A9) |
| 9–11 | Integrations, hardening, going live | M10–M13 | ⏳ Pending | Soft-launch work (E10, E13) is tracked in [SOFT_LAUNCH.md](SOFT_LAUNCH.md) |

## 3. Phase 3 acceptance criteria (final check, 2026-12-17)

| # | Criterion (spec Phase 3, EXECUTION_PLAN M9) | Status | Evidence |
|---|---|---|---|
| 1 | Each dashboard shows real backend data | ✅ Tested | Company overview, staff overview, sales pipeline, admin health and reports are counted from database records on each request: `test_dashboard_shows_only_real_open_work`, `test_summary_and_founder_overview`, `test_admin_users_and_health`, `test_report_counts_lists_and_links`. No sample or made-up numbers anywhere |
| 2 | Role restrictions work | ✅ Tested | Per role (viewer, staff, admin, owner): `test_role_permissions`, `test_report_roles`, `test_lead_rules_activities_and_deletion`. Staff need two-factor: `test_only_staff_with_two_factor_reach_the_pipeline`. Organisations never see each other's data, also in the database itself: `test_other_organisations_cannot_see_or_link_records`, `test_database_hides_records_without_context`, `test_reports_stay_inside_their_organisation`, `test_database_hides_leads_without_staff_permission`, `test_database_keeps_support_read_only_and_time_limited`, `test_search_stays_inside_each_persons_organisations`. Customers see no staff number definitions: `test_metric_definitions_hide_staff_areas_from_customers` |
| 3 | Create, read, update and delete work | ✅ Tested | Clients, projects, requests, deliverables, leads and activities, support access, reports, notification settings: API tests above, and in the browser `business-records`, `sales-pipeline`, `support-access`, `reports`, `notifications-search` |
| 4 | No made-up production numbers; every number has a definition | ✅ Tested | 30 definitions (meaning, formula, source tables, time rule) on "How numbers are calculated", summarised in [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md#metric-definitions). A unit test fails if any dashboard or report number has no definition. Data that is not connected yet (revenue, costs, churn, AI usage, approvals, billing, finance) is shown as "Coming in later phases" with its phase, never as a number |
| 5 | Layouts work on phone, tablet and desktop | ✅ Tested | All 24 app pages checked at 375, 768 and 1024+ pixels wide on 2026-12-17. One bug found and fixed: on the Website requests page (and possibly other wide tables), hidden screen-reader labels pushed the whole page wider than a phone screen; every table box now keeps them inside. Browser tests check phone width on 7 pages, now including Website requests |

Spec Parts 10–12 also list modules that belong to later phases. They are labelled on screen, not faked: AI employees and agent monitoring (Phases 4–5), tasks and approvals (6), knowledge (7), billing, credits, plans and feature switches (8), finance from connected accounts and integrations (9), background jobs and error monitoring (4, 11).

Test totals (2026-12-17): **116 API tests run locally (3 rate-limit tests skipped there; GitHub runs them with a test Redis), 130 web unit tests, 16 browser tests.**

## 3a. Phase 1 acceptance criteria (EXECUTION_PLAN M1)

| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | Starts locally from a fresh clone with the README | ✅ Done locally | Full stack ran 2026-12-12: Supabase + Redis + API (`/health/ready` ok) + web. Not yet tried from a fresh clone on another machine |
| 2 | `/health` reports DB/Redis connectivity | ✅ Done | `/health/ready` checks the database and Redis |
| 3 | Register, verify, log in/out; MFA can be enabled | ✅ Verified locally | Register, log in, log out and two-factor sign-in (switch on, code at login, switch off) tested in the browser against local Supabase. Email confirmation is off locally |
| 4 | Create an org; invite a second user who joins with a role | ✅ API tested + verified in browser | `test_invitation_flow_and_single_use`, `test_register_create_org_and_list` |
| 5 | Cross-tenant isolation (API 404 + SQL RLS zero rows) | ✅ Tested | `test_customer_a_cannot_access_customer_b_via_api`, `test_rls_blocks_cross_tenant_reads_in_sql`, `test_rls_blocks_self_insertion_into_foreign_org` |
| 6 | Permission checks enforced | ✅ Tested | `test_viewer_cannot_invite_or_manage`, `test_admin_cannot_escalate_to_owner`, `test_last_owner_cannot_leave_or_be_demoted` |
| 7 | Auth events and role changes audited | 🟡 Partial | Org, invitation, role and membership events tested (`test_audit_trail_written_and_append_only`). Sign-in events live in Supabase's own log, not yet mirrored |
| 8 | CI green | ✅ Green | GitHub Actions run #17 (2026-12-15) |

Test totals: **77 API tests, 61 web unit tests and 9 Playwright browser tests** (2026-12-15). See TESTING.md.

## 4. Part 23 MVP checklist (product acceptance criteria)

Checked 2026-12-24 (SOFT_LAUNCH B4). Spec Part 23: the MVP is not complete just because the interface
looks finished, and features that need outside credentials are marked pending, not complete. Tests
named here run in CI on every push (`apps/api/tests/`, `apps/web/e2e/`, `apps/web/src/lib/__tests__/`).

| # | Criterion | Status | Evidence, or why pending |
|---|---|---|---|
| 1 | Public website works | ✅ Live | GitHub Pages, https://connecct2consult.github.io/C2C/ (`pages.yml`); enquiry and booking: `test_website_db.py` (`test_visitor_can_submit_without_signing_in`, `test_invalid_enquiries_are_rejected`), `enquiry-static.test.ts`, `booking.test.ts`, `seo.test.ts`. Hidden from search engines until the founder switches it on; legal review open (SOFT_LAUNCH A1) |
| 2 | Users can register and authenticate | ✅ Tested | `auth-and-invitations.spec.ts`, `mfa.spec.ts` (two-factor on, required, recovery codes), `password.spec.ts` (change password), `test_security_critical_db.py` (signed-out tokens refused). Real clients' sign-up and reset emails wait for an email service (SOFT_LAUNCH B1) |
| 3 | Organisations can be created | ✅ Tested | `test_register_create_org_and_list`, `test_org_name_validation`, `test_owner_can_rename_and_it_is_audited`, `test_delete_requires_confirmation_and_permission`; browser: "owner creates an organisation, invites a new person…", "owner renames and deletes an organisation" |
| 4 | Multi-tenancy works | ✅ Tested | `test_tenancy_db.py`: `test_customer_a_cannot_access_customer_b_via_api`, `test_rls_blocks_cross_tenant_reads_in_sql`, `test_rls_blocks_self_insertion_into_foreign_org`, `test_no_context_means_no_rows`, `test_runtime_role_cannot_bypass_rls`, `test_unknown_org_and_foreign_org_look_identical` |
| 5 | Role permissions work | ✅ Tested | `test_viewer_cannot_invite_or_manage`, `test_admin_cannot_escalate_to_owner`, `test_last_owner_cannot_leave_or_be_demoted`, `test_employee_cannot_rename`, `test_platform_roles_cannot_be_self_granted_through_api_role`, `test_viewer_cannot_create_and_input_is_checked` |
| 6 | Client dashboard works | ✅ Tested | `test_dashboard_shows_only_real_open_work` (`test_business_db.py`), `dashboard.spec.ts`, `business-records.spec.ts`, `reports.spec.ts`. Knowledge and billing panels are labelled with the phase that brings them |
| 7 | Founder dashboard works | ✅ Tested (Phase 3 scope) | `test_summary_and_founder_overview` (`test_sales_db.py`), `sales-pipeline.spec.ts`, `staff.spec.ts`. C2C's own financial figures (`platform.financials.read`) are not built yet |
| 8 | Admin dashboard works | ✅ Tested | `test_admin_users_and_health` (`test_support_db.py`), `test_staff_activity_log_shows_staff_events_only`, `support-access.spec.ts` |
| 9 | Five initial AI employees are functional | 🟡 In progress | Built and running on Cloudflare (`command-center.spec.ts`, `test_tasks_db.py`). The 50-case final check on Cloudflare is under way: 23 run so far (19 pass, 2 failed on layout only, 2 test faults since fixed); the rest run after the daily allowance resets. Not marked done until it finishes |
| 10 | AI Command Center works | ✅ Tested | `command-center.spec.ts` (ask, watch progress, read the answer), `test_live_progress_stream`, `test_failure_then_retry_runs_only_unfinished_steps`, `test_export_db.py` (PDF, Word, Excel) |
| 11 | Tasks persist in the database | ✅ Tested | `test_executive_delegates_tools_are_checked_and_all_is_saved`, `test_only_the_creator_sees_a_task`, `test_ai_log_db.py` |
| 12 | Agent collaboration works | ✅ Tested | Executive plans and hands work to specialists, single hop: `test_executive_delegates_tools_are_checked_and_all_is_saved`; follow-ups with history: `test_follow_ups_db.py` |
| 13 | Approvals work | ✅ Tested (flow) | `test_approvals_db.py` (levels, no self-approval), `approvals.test.ts`; notifications: `notifications-search.spec.ts`. Tested with simulated AI answers: no AI employee has the `actions.propose` tool yet, so none asks for an approval today |
| 14 | Knowledge Hub works | ⏳ Pending (outside credentials) | Files can be added and read as text (test companies only, E7-1 and E7-2); AI search, citations and pictures (E7-3 to E7-7) on the test link since 2026-12-26; files of test companies are checked for viruses by Cloudmersive since 2026-12-26 (D-36); our own scanner, needed for real clients, waits for the founder's Oracle account |
| 15 | Usage is tracked | ✅ Tested | `test_every_call_is_recorded_and_shown_to_billing_people_only` (`test_usage_db.py`), `test_credits_db.py`, `credits.spec.ts` |
| 16 | Subscription plans are configured | 🟡 Built + tested; monthly credits not decided | Five plans with the published prices, changed on the staff page Plans (`test_plans_db.py`, `plans.spec.ts`). The founder still decides each plan's monthly AI credits. Payment is by hand until Stripe (SOFT_LAUNCH A9) |
| 17 | Stripe test billing works | ⏳ Pending (outside credentials) | Needs a Stripe test account (backlog E0-7); Phase 8 |
| 18 | Audit logs work | ✅ Tested | `test_audit_trail_written_and_append_only`, `test_db_trigger_separates_update_and_delete`, `test_staff_activity_log_shows_staff_events_only`; support access: "sees every look" in `support-access.spec.ts` |
| 19 | Security tests pass | 🟡 5 of 8 Part 18 scenarios pass | TESTING.md "Part 18 critical tests": 1, 3, 4, 5, 7 pass; 2 partly (company finance records not built); 6 waits for billing; 8 waits for files. Security headers: `security-headers.test.ts` |
| 20 | Documentation is complete | ✅ Written | All Part 24 documents exist and were checked against the code. Added 2026-12-24: API_DOCUMENTATION.md, INTEGRATIONS.md, DEPLOYMENT.md, AI_AGENT_SPECIFICATIONS.md. They need updating as Phases 5–8 continue |

**Summary:** 15 done, 2 in progress (9, 19), 3 pending (14, 16, 17: they need outside accounts
and Phases 7–8; none blocks a small pilot with billing by hand).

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
| Git identity + private GitHub repo | First commit, CI | ✅ Done |
| Brand assets | M3 | Not provided |
| AI provider account(s) + dev budget (D-09) | M2 | Proposed 2026-12-17 (D-09): free open models, NVIDIA trial for development, Cloudflare Workers AI for client data; awaiting founder approval |
| Stripe test keys | M8 | Not provided |
