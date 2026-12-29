# Database Schema

Source of truth: `apps/api/migrations/versions/`. This page explains it. Last updated 2026-12-12 (migrations `0001_foundation`, `0002_org_lifecycle_platform`).

## Roles and access model
| Role | Used by | Rights |
|---|---|---|
| Schema owner (e.g. `postgres`) | Alembic migrations, the operator CLI (`python -m c2c_api.cli`) | Owns every table; not subject to RLS |
| `c2c_app` (NOLOGIN group) | — | Least-privilege grants below; **NOBYPASSRLS** |
| `c2c_api` (LOGIN, member of `c2c_app`) | The FastAPI runtime | Inherits `c2c_app`; created by `scripts/db-bootstrap.sql` |
| Supabase `anon` / `authenticated` | Supabase's auto REST API | **No access** to schema `c2c` (revoked) |

The API sets per-transaction context with `set_config('app.current_user_id' | 'app.current_org_id', …, true)`. Policies read it through `c2c.current_user_id()` and `c2c.current_org_id()`.

## Tables (schema `c2c`)
| Table | Purpose | Key rules |
|---|---|---|
| `users` | Mirror of Supabase `auth.users` (same id) | Email lowercase, unique. A user sees themselves, plus users who share the *current* org |
| `organizations` | Tenants | Soft delete via `deleted_at`. `slug`, `id` and `created_by` are immutable (trigger). Renaming needs `org.update`; deleting needs `org.delete` (trigger `guard_org_update`) |
| `roles`, `permissions`, `role_permissions` | RBAC catalogue: 9 roles, 28 permissions (seeded) | Read-only to the API |
| `organization_members` | User ↔ org ↔ role | Unique (org, user). Org-scope roles only (trigger `check_role_scope`) |
| `platform_role_assignments` | C2C staff roles (one per user) | Platform-scope roles only. The API can only read its own row. Granting happens **only** through the operator CLI |
| `invitations` | Pending membership | Only the SHA-256 of the token is stored. Single use, expiry, revocable, bound to the invitee's email. Accepted through `c2c.accept_invitation()` |
| `mfa_recovery_codes` | Two-factor recovery codes (migration 0006) | Only SHA-256 hashes; one-time (`used_at`); each person sees and changes only their own rows. Cancelled when used, replaced, or two-factor is switched off |
| `audit_logs` | Append-only trail | The API holds INSERT/SELECT only. Reading needs `audit.read` in the current org |
| `website_enquiries` | Contact and consultation forms from the public website (migration 0005) | No org_id: prospects are not tenants (D-29). The API has no direct access; only `submit_website_enquiry()` (anyone, with a per-email flood guard) and `platform_website_enquiries()` (staff with `platform.enquiries.read`) |
| `clients`, `projects`, `service_requests`, `deliverables` | A customer organisation's own business records (migration 0007) | Each row belongs to one org. Links use composite keys (org_id, id), so a record can never point into another org. Status lists are fixed by CHECK constraints. Projects, requests and deliverables have `completed_at` (0034): when the status became a finished one, set only by a trigger, kept while it stays finished, cleared when reopened; empty for work finished before 0034 |
| `sales_leads`, `sales_activities` | C2C's own sales pipeline (migration 0008) | No org_id (C2C's prospects, not tenant data; D-31). Staff only, by `platform.sales.*`. A trigger records when the stage changed and when the lead closed (won or lost) |
| `support_grants` | Time-limited read access for C2C support (migration 0009, D-32) | Opened by an org owner or admin (`support.manage`) with a reason, for at most 7 days; can be ended early. No DELETE grant, so the history stays |
| `notifications`, `notification_preferences` | In-app notifications and per-person on/off settings (migration 0010, D-33) | The API cannot insert notifications directly: `notify_org()` and `notify_staff()` choose the recipients. Each person reads and marks only their own |
| `business_reports` | Saved reports: a snapshot of an org's own records for chosen dates, with the ids of the records behind each number (migration 0011) | At most 366 days; content under 1 MB. No UPDATE grant: a report is never edited after it is made |
| `agents` | Registry of AI employees: role, instructions (`system_prompt`, `prompt_version`), model size, allowed tools and limits (migration 0012). Seeded with Executive, Finance, FP&A, Business Analyst and Marketing AI | Catalogue, no customer data: read-only for the API, no RLS (like `roles`) |
| `tasks` | One request to the AI team: status (queued, running, needs_input, completed, failed), final answer, error, token and usage totals, `simulated` flag (0012) | Request 5–4,000 characters. Only status, result and usage columns can be updated |
| `plans`, `org_plans` | What C2C sells, and the plan each company is on with the terms it agreed (0031) | Plans change only through staff functions; one open plan per company, ended ones stay; members see their own with `billing.read`, never the staff note. Since 0035 `features` can be agreed with that one company (`platform_plan_start`'s `p_features`; empty = the plan's own) and a CHECK keeps it to known features |
| `task_steps` | Each step of a task: Executive plan, one specialist, Executive summary, with model, tokens, usage units, tool calls and model calls (0012) | One row per position; finished steps are never run again when a task is retried |
| `task_events` | Append-only timeline of a task (step started, tool used or blocked, failed ...) (0012) | No UPDATE or DELETE grant |
| `task_attachments` | Company files attached to a request, in order (`position` 1–5), by `task_id` and `document_id` (0041) | Seen only by the person who asked, and only while they may see the file and its request. Added only by that person, to their own request while it is queued, from their own company's files. No UPDATE or DELETE grant; deleting the file removes the row (cascade), never the request |
| `financial_records` | A company's own income and expenses entered by hand (0042): `entry_date` (2000 or later), `kind` (`income` or `expense`), `category` (1–80 characters), `amount` numeric(14,2) above zero, `currency` (three capital letters), optional `description` (up to 1,000), optional `client_id` and `project_id` of the same company (composite foreign keys; deleting the client or project only empties the link), `created_by` | Seen with `finance.records.read`; added, changed and removed with `finance.records.write`, in the current company only. No support-access rule: C2C staff never see them. Changes are audited with the record id only |
| `agent_profiles` | A company's own name and face for an AI employee (0043): one row per `org_id` and `agent_key`, `name` (2–30 characters) and `face`, both empty for the default, `updated_by`. Default names and the list of faces are in `modules/team/names.py`, not in the database | Seen with `tasks.read`; added and changed with `settings.manage` (owners and admins), in the current company only. No DELETE. Changes are audited as `ai_employee.update` with the old and new value |
| `knowledge_documents`, `knowledge_document_parts` | Company files and the text read from them, with where each part was found (0030); `version` (0038); `kind` also `png` and `jpg` (0040) | The file itself is in private storage under `<org>/<id>` or `<org>/<id>/v<n>`, reached only through the API. A `restricted` file is for people with `knowledge.manage` only |
| `knowledge_document_versions` | Who added each version of a file, when, its size and fingerprint (0038) | Only the newest version's content is kept. Insert-only |
| `knowledge_chunks` | Each file's text in pieces of about 1,500 characters for search, with an English word index (`words`) and its meaning as 1,024 numbers (size and the search's 0.55 closeness cut-off checked with the real Cloudflare model on 2026-12-26, small sample: see E7-3 in the backlog) (`embedding`, pgvector `halfvec(1024)`: half precision, 2 KB a piece instead of 4 KB; schema `extensions`) and the model that made them (0038) | Numbers are compared only with numbers from the same model. They are filled in later when the free AI allowance is used up. No similarity index: search narrows to what the person may see, then ranks exactly |

## Row Level Security summary
| Table | SELECT | INSERT | UPDATE | DELETE |
|---|---|---|---|---|
| users | self, or shares current org | self | self | — |
| organizations | member, or creator before the first member exists | creator, id = current org | `org.update`/`org.delete` holders in the current org; trigger splits the two | — (soft delete only) |
| organization_members | own rows; members of the current org | `members.invite` in the current org, or the creator's first owner row | `members.manage_roles` | `members.remove`, or self (leave) |
| platform_role_assignments | own row | — | — | — |
| invitations | `members.invite` in the current org | same | same | — |
| mfa_recovery_codes | own rows | own rows | own rows | own rows |
| audit_logs | `audit.read` in the current org | actor = current user; org is null or the current org | — | — |
| website_enquiries | — (staff list through `platform_website_enquiries()`) | — (through `submit_website_enquiry()`) | — | — |
| clients, projects, service_requests, deliverables | `business.read` in the current org; or staff with `platform.support_access` while the org has an open support grant | `business.write` in the current org, as yourself | `business.write` | `business.delete` |
| sales_leads, sales_activities | `platform.sales.read` | `platform.sales.write` | `platform.sales.write` (leads only) | `platform.sales.delete` |
| support_grants | `support.manage` in the current org | `support.manage`, as yourself | ending it only, as yourself (trigger guards the other columns) | — |
| notifications | own rows, while still a member of the org (or still staff) | — (through `notify_org()` / `notify_staff()`) | `read_at` of own rows only | — |
| notification_preferences | own rows | own rows | own rows | own rows |
| business_reports | `business.read` in the current org | `business.write`, as yourself | — | `business.delete` |
| tasks | Creator only: own task in the current org, with `tasks.read` | `tasks.create`, as yourself, status `queued` | Creator, with `tasks.create` (the runner acts as the creator) | — |
| task_steps, task_events | Follow their task (visible only where the task is) | Only for a visible task of the same org | Steps: as their task; events: never | — |
| knowledge_documents | `knowledge.read` in the current org; restricted ones only with `knowledge.manage` | `knowledge.manage`, as yourself | `knowledge.manage` (folder, access, a new version) | `knowledge.manage` |
| knowledge_document_parts, knowledge_document_versions, knowledge_chunks | Follow their file (visible only where the file is) | `knowledge.manage`, for a visible file | Chunks only: filling in empty numbers, by anyone who sees the piece; filled numbers never change | Parts and chunks: `knowledge.manage`; all go with their file |

## SECURITY DEFINER functions
These run with owner rights so policies don't recurse. Each checks the caller's context itself.
- `is_org_member(org)`, `has_org_permission(org, perm)`: membership and permission checks. Ignore deleted orgs.
- `org_has_members`, `is_new_org_of_current_user`, `shares_org_with(user)`: policy helpers.
- `accept_invitation(token_hash)`: validates and consumes an invitation atomically.
- `has_platform_permission(perm)`: staff permission check.
- `current_user_has_mfa()` (migration 0003): whether the *signed-in* person has a verified two-factor factor in Supabase's `auth.mfa_factors`. Takes no user id, so it cannot be used to probe other accounts; returns false where Supabase's auth schema is absent.
- `team_activity()` (migration 0043): for My team, per AI employee of the current company: how many requests it finished in 7 days, and whether it is working on, about to work on or has finished a colleague's request, and when that was asked. Never a title, text, id or person. For members with `tasks.read`.
- `notification_agents(ids)` (migration 0043): which AI employee an approval notification is about, with its name and face, for the signed-in person's own notifications.
- `platform_audit_log(limit)` (migration 0004): platform-level audit events only (`org_id IS NULL`, action `platform.*`) with actor and target emails, for staff holding `platform.audit.read`. No customer activity, IPs or user agents.
- `platform_org_directory()`: organisation **metadata** only (id, name, slug, dates, member count), for staff holding `platform.orgs.read`. Customer content is never returned.
- `platform_ai_summary(days)`, `platform_approval_summary()` (migration 0036): exact counts for the founder overview, for staff holding `platform.audit.read`: AI requests by status and the credits they used for the last and the previous window, and approval requests still pending (how many, how many over 2 days, in how many companies, the oldest). Numbers and times only, never a request's text or an approval's wording.

## Metric definitions
Every number the dashboards and reports show has a definition: what it means, how it is counted, which tables it comes from, its time rule and the page it appears on. The definitions are kept in code next to the counting queries, in `apps/api/src/c2c_api/modules/metrics/catalogue.py`, so they cannot drift from what is actually counted. They are served by `GET /v1/metrics` and shown in the app on the page "How numbers are calculated" (`/app/metrics`); staff and admin definitions only to C2C staff. A unit test fails if any number in a dashboard or report response has no definition, or a definition names a field that does not exist. Main sources: `clients`, `projects`, `service_requests`, `deliverables` (company dashboard and reports); `organizations`, `website_enquiries`, `sales_leads`, `support_grants` (staff overview and sales); `users`, `audit_logs` and live checks of the database and Redis (admin).

## Migration rules
- Never edit a migration once it has been applied to a shared or production database. Add a new one.
- Downgrades of `0001` drop the schema: **destructive; needs a backup and approval** (spec Part 1).
