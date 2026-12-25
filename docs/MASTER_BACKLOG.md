# Connect2Consult (C2C) — Master Backlog

| | |
|---|---|
| **Document** | MASTER_BACKLOG.md |
| **Date** | 2026-12-12 |
| **Status** | Approved 2026-12-12. Phase 1 in progress — see E0/E1 statuses (updated 2026-12-12) |

**Priority:** **P0** = MVP-blocking (Part 23) · **P1** = MVP-complete quality · **P2** = post-MVP.
**Milestones** refer to `EXECUTION_PLAN.md`. **Ext** = needs external credentials or input (it can't be marked complete until those exist and an end-to-end test passes).

---

## E0 — Environment and repository (M0)

| ID | Item | Pri | Ext | Status |
|---|---|---|---|---|
| E0-1 | Decide repo location/name (D-03); move docs if relocated | P0 | Founder | Done — moved to `D:\AI-Lab\c2c` (2026-12-12) |
| E0-2 | Install WSL2, reboot, run Docker Desktop on WSL2 backend; disk image on `D:` (D-15) | P0 | Founder (admin) | Done — WSL2 + Docker Desktop running after a full Windows restart (2026-12-12) |
| E0-3 | Configure git identity; `git init`; `.gitignore` incl. data-file guards (D-17) | P0 | Founder | Done — `git init`, `.gitignore`, git identity set (2026-12-12) |
| E0-4 | Create private GitHub repo; branch protection on `main` (D-04) | P0 | Founder | Repo done: private `Connecct2consult/C2C`, pushed. Branch protection needs a paid GitHub plan for private repos (Pro/Team); deferred until a second developer joins or launch (Phase 11) |
| E0-5 | Enable corepack/pnpm; install uv (D-14) | P0 | — | Done — pnpm 12.29, uv 0.13.15 (2026-12-12) |
| E0-6 | Install Ollama with `OLLAMA_MODELS` on `D:`; pull small instruct + `nomic-embed-text` | P1 | — | Pending |
| E0-7 | Request brand assets (D-12), Stripe test account, AI dev budget (D-09) | P0 | Founder | Pending |
| E0-8 | Apply for QuickBooks (Intuit) developer and Airwallex sandbox access | P1 | Founder | Pending |

## E1 — Foundation (M1, Phase 1)

| ID | Item | Pri | Ext | Status |
|---|---|---|---|---|
| E1-1 | Monorepo skeleton (`apps/web`, `apps/api`, `packages/*`, `agents/`, `infrastructure/`) | P0 | — | Done — apps/api, apps/web, infrastructure, scripts (packages/ and agents/ come when first used) |
| E1-2 | `docker-compose.yml`: Supabase local (Postgres+pgvector, Auth, Storage), Redis | P0 | — | Done — local Supabase (PG17, Auth, Studio, Mailpit) + Redis running |
| E1-3 | FastAPI core: settings, async DB session, structured logging, request IDs, error model, `/health` | P0 | — | Done + tested |
| E1-4 | Supabase JWT verification (JWKS) + membership resolution + org context (path param, D-23) | P0 | — | Done + tested (path org id, D-23); verified with real local Supabase ES256 tokens |
| E1-5 | Alembic baseline; identity/tenancy/RBAC/audit tables; RLS policies; non-bypass DB role | P0 | — | Done + tested on PostgreSQL 16 (embedded) and 17 (Supabase local) |
| E1-6 | Permission model + seed of 9 roles (Part 9) + policy hook (no self-approval) | P0 | — | Done + tested |
| E1-7 | Org create, invite, accept, member role change, remove | P0 | — | Done + tested (create, rename, soft delete, invite, accept, revoke, role change, remove, leave) |
| E1-8 | Audit log writer (append-only) + privileged-access grants | P0 | — | Done + tested: audit writer, platform roles via operator CLI, metadata-only staff directory. Time-limited support access to client content moved to E9-9 (Phase 3), where there is client content to support |
| E1-9 | Next.js shell: route groups, auth pages, protected layouts, navigation, breadcrumbs | P0 | — | Done; verified by hand in the browser against local Supabase |
| E1-10 | Design tokens (light default, dark toggle), shadcn/ui setup, placeholder wordmark | P0 | Brand | Done (draft tokens, light default + dark toggle, placeholder wordmark); brand pending |
| E1-11 | `next-intl` + RTL-ready layout + locale formatting utilities (D-18) | P1 | — | Done for one locale (next-intl, all strings in messages/en.json, lang/dir, RTL helper, money/number/date formatting); URL locale prefixes deferred to Phase 2 (D-25, needs founder OK) |
| E1-12 | OpenAPI → generated TS types (`apps/web/openapi.json` → `src/lib/api-types.ts`, `pnpm api:types`) | P1 | — | Done; CI fails if either file is stale |
| E1-13 | Rate limiting middleware (Redis) | P1 | — | Done + tested (per-user Redis limits, 429 + Retry-After, fail-open, readiness check) |
| E1-14 | Test harness: pytest + DB fixtures; **cross-tenant test suite**; Vitest; Playwright smoke | P0 | — | Done — pytest (incl. cross-tenant RLS), Vitest, Playwright; all green in CI (2026-12-15) |
| E1-15 | CI: lint, types, tests, gitleaks; pre-commit hooks; dependency alerts | P0 | — | Done — CI green on GitHub (run #17, 2026-12-15); pre-commit hook; Dependabot (skips Node-types and TypeScript majors) |
| E1-16 | Synthetic seed-data generator | P1 | — | Done — `pnpm seed:local` (real sign-up + API paths, local-only guard) |
| E1-17 | Docs: README, ENVIRONMENT_SETUP, ARCHITECTURE, DATABASE_SCHEMA, SECURITY, TESTING, CHANGELOG | P0 | — | Done (architecture lives in MASTER_ARCHITECTURE.md) |
| E1-18 | Two-factor sign-in (MFA): set up / code at login / turn off; API enforcement (D-27) | P0 | — | Done + tested (authenticator app only); recovery codes + operator `reset-mfa` done + tested (2026-12-14); D-27 accepted (owners reminded, not forced) |
| E1-19 | C2C staff screens: staff home, client organisation list, staff activity log (metadata only, two-factor required) | P0 | — | Done + tested; founder executive dashboards wait for real data sources (E9-2) |
| E1-20 | In-app "page not found" screen (keeps the sidebar; same message for no-access pages) | P2 | — | Done + tested (staff browser test) |
| E1-21 | Strict CSP: nonce-based policy conflicts with Cache Components (D-30); other directives tightened | P1 | — | Done: D-30 accepted (keep fast pages); revisit at Phase 11 security review |

## E2 — AI walking skeleton (M2)

| ID | Item | Pri | Ext | Status |
|---|---|---|---|---|
| E2-1 | `LLMProvider` interface + Fake + Ollama adapters (D-10) | P0 | — | Done 2026-12-18: `apps/api/src/c2c_api/ai/` with one gateway (provider and models from settings, daily usage cap, refuses client data to providers not cleared for it, logs model/tokens/timing but never prompt text) and the simulated Fake provider; 14 tests. Ollama not added (not needed while Cloudflare's free plan works; the same OpenAI-style adapter covers it) |
| E2-2 | Real provider adapter (as chosen in D-09) | P0 | API key | Done 2026-12-18: Cloudflare Workers AI (free plan) through the OpenAI-style adapter; tested live from the laptop with gpt-oss-20b and gpt-oss-120b, including structured JSON answers. Not yet on the test link (Render needs the two keys) |
| E2-3 | Agent registry tables (`agents`, `agent_versions`, `agent_tools`, `model_configurations`) + YAML seeder | P0 | — | Partly done 2026-12-18: one `agents` table (role, prompt and `prompt_version`, model size, allowed tools, limits) seeded by migration 0012 with the five first employees. Prompt history (`agent_versions`) and an admin screen come with E4-4 |
| E2-4 | Task tables (`tasks`, `task_steps`, `task_events`, `task_outputs`, `task_executions`) | P0 | — | Done 2026-12-18 as `tasks`, `task_steps`, `task_events` (outputs and per-call usage live on the step; migration 0012). Visible only to the task's creator |
| E2-5 | Arq worker + enqueue interface (D-08) | P0 | — | Pending |
| E2-6 | Single-hop orchestration Executive → specialist with tool allow-list enforcement | P0 | — | Done 2026-12-18: `ai/orchestrator.py` (plan → one specialist → summary; retries; resume from first unfinished step), tools `calc.evaluate` and `business.summary` checked against the agent's list and the asker's permissions, refusals recorded; API `/v1/orgs/{org}/tasks` and `/agents`. Runs inside the API process until the worker (E2-5). 6 database tests; one real task run on Cloudflare (163 units) |
| E2-7 | Credit wallet + append-only ledger with reserve/commit/release + idempotency | P0 | — | Done 2026-12-19: migration 0013 (`credit_wallets`, `credit_transactions` that no role can change or delete, every change keyed so it is posted once); 5 introductory credits per organisation; a request sets up to 3 credits aside when it starts (refused with 402 below 0.5 available) and is charged only for its finished steps (provider units / 100 + 0.1 per tool, placeholder rates in settings) so retries never charge twice; `GET /v1/orgs/{org}/credits` (history only with billing.read); staff add or remove credits with a reason (`platform.config.manage`, two-factor, Idempotency-Key, audited). Balance shown in the Command Center and on the staff company list with an add/remove form. 3 database tests; one real Cloudflare request charged 1.098 credits. Pending: credit expiry, prices set by the founder, plans (Phase 8) |
| E2-8 | SSE progress stream + minimal Command Center page | P0 | — | Done 2026-12-18: API `GET /v1/orgs/{org}/tasks/{id}/stream` (Server-Sent Events, resumes with Last-Event-ID), passed through the web server so the token never reaches the browser; Command Center at `/app/orgs/{org}/command` (ask, your requests, the AI team) and a task page (live progress, answer shown as safe Markdown without HTML or images, who worked on it, usage, try again). Browser test with a real Cloudflare answer; phone width checked. Shared formatting rule for all AI employees (no LaTeX, no invented currency) |

## E3 — Public website (M3, Phase 2)

| ID | Item | Pri | Ext | Status |
|---|---|---|---|---|
| E3-1 | Page set: Home, About, Advisory, C2C AI, Business Solutions, Industries, Pricing, Insights, Contact, Book Consultation, Login, Register | P0 | Content | Done 2026-12-13 (draft wording; founder approval pending) |
| E3-2 | Pricing page driven by `subscription_plans` config | P0 | — | Done 2026-12-13 from `lib/site/config.ts`; moves to `subscription_plans` with billing (E8) |
| E3-3 | Contact and booking forms → `service_requests` + staff notification | P0 | — | Partly done 2026-12-13: forms save to `c2c.website_enquiries` (D-29) and staff see them at `/app/platform/enquiries`; email notification waits for an email provider |
| E3-4 | Privacy Policy, Terms (legal review required) | P0 | Legal | Drafts done 2026-12-13, marked for legal review |
| E3-5 | SEO metadata, sitemap, robots, OG images | P1 | — | Done 2026-12-13 (search engines blocked until `NEXT_PUBLIC_SITE_INDEXABLE=true` at launch) |
| E3-6 | Responsive + accessibility pass (Lighthouse ≥ 90) | P1 | — | Done 2026-12-15: every page checked at phone (375 px), tablet (768 px) and desktop, light and dark, with breadcrumbs on every inner page, keyboard and labels; Lighthouse (mobile) Accessibility 100, Best Practices 100, SEO 66 only because indexing is blocked until launch; LCP 1.1 s, CLS 0 on throttled 4G |
| E3-7 | Calendar booking integration (e.g. calendar provider link) | P2 | Calendar | Pending |

## E4 — Orchestration engine (M4, Phase 4)

| ID | Item | Pri | Ext | Status |
|---|---|---|---|---|
| E4-1 | Plan DAG: `task_dependencies`, parallel ready-step execution | P0 | — | Done 2026-12-19: the Executive may give a request to up to 3 specialists (usually 1), each at most once; a specialist can wait for earlier ones and gets their work (`task_dependencies`, migration 0018; only earlier steps, so no cycles); ready steps run at the same time; the summary brings the work together and names everyone; a bad plan is sent back; on failure finished branches are kept. Plans saved before still read. Not yet tried on the real AI: the evaluation will show whether it shares work only when it should |
| E4-2 | Limits: depth = 1, max steps, max tool calls, timeouts, credit cap per task | P0 | — | Done 2026-12-19: one hop and 3 steps by design; tool limit per AI employee; 60 s per AI call; per request 5 minutes, 20 AI calls and 10 credits (settings `AI_TASK_MAX_*`), checked before every AI call; a stop is saved as a `task.limit` event |
| E4-3 | Retry with backoff; resume from last good step; failure states | P0 | — | Done 2026-12-19: pauses between attempts vary by up to 25% and are 5x longer at a rate limit; finished steps are kept and never rerun; a request interrupted by a server stop is picked up from its unfinished step when its creator opens it (up to 2 times, then failed with credits freed); `tasks.failure_kind` (migration 0016) and `can_retry`, so "Try again" is not offered or accepted when it cannot help (credit cap, setup). Picking up without anyone opening the request comes with the background worker (E2-5) |
| E4-4 | Prompt version management (`agent_versions`), admin activation | P0 | — | Done 2026-12-19 (data API): `agent_versions` (migration 0019) keeps every version of each AI employee's prompt, model size, tools and limits, never changed or deleted; staff with `platform.agents.manage` and two-factor list, add (`POST /v1/platform/agents/{key}/versions`, checked, not used until activated) and activate or go back (`.../versions/{n}/activate`), audited; running requests keep the version they started with; each step records its `prompt_version`. Future prompt changes are added as versions, not overwritten. Staff page AI employees (2026-12-24) shows every version, read only; adding and activating stay API calls, because a new version must pass the evaluation first |
| E4-5 | Context/memory policy (`agent_memories`, task context assembly) | P1 | — | Done 2026-12-19: `agent_memories` (migration 0020, RLS) holds notes people ask the AI team to keep in mind, never taken from requests. Company notes (owners/admins, `settings.manage`) apply to everyone's requests; personal notes only to their author and are visible only to them; optionally for one AI employee. Memory policy: when a request starts, as its creator, newest first, at most 20 notes / 3,000 characters, given as context and never as instructions (`context.notes` event). Page: Command Center → Notes for the AI team. Company note changes audited without their text. Not yet: notes drawn automatically from past requests (deliberately left out for privacy) |
| E4-6 | Usage metering per call: model, tokens, latency, cost → `usage_records` | P0 | — | Done 2026-12-19: migration 0015 `usage_records`, one append-only row per AI call (also failed calls and rejected answers): AI employee, purpose, provider, model, outcome, tokens, units, credit value, time taken; no prompt or answer text. `GET /v1/orgs/{org}/usage` (billing.read): totals, per day, per employee, per model, latest 50 calls. Staff client list shows each company's AI calls and units for 30 days. Records start with 0015 (older calls only as step totals). Customer screen for it comes with E8-5 |
| E4-7 | Structured output validation against agent output schemas | P0 | — | Partly done 2026-12-19: Executive plan and specialist steps are JSON-schema checked (E2-6); a specialist's finished work without its Summary layout is sent back once |
| E4-8 | Execution log viewer data API | P1 | — | Done 2026-12-19 (data API): `GET /v1/platform/ai/runs` (filters: days, status, failure kind, company) and `GET /v1/platform/ai/runs/{id}` (steps, timeline, every AI call) for staff with `platform.audit.read` and two-factor sign-in, audited; database functions in migration 0017. No client text (request, answers, work, instructions, timeline wording, made-up tool names). Staff pages AI work and AI request built 2026-12-24 (filters by period, status, reason and company; steps, AI calls, timeline), browser tested |

## E5 — AI employees (M5, Phase 5)

| ID | Item | Pri | Ext | Status |
|---|---|---|---|---|
| E5-1 | Executive AI: classify, decompose, assign, consolidate, request missing info | P0 | API key | In progress 2026-12-19: instructions v2 (migration 0014) with who gets which work, assigns drafts, advice and action requests instead of asking questions, asks only when there is no subject or no figures; the final answer starts with the direct answer, keeps figures, says plainly what it cannot do and ends "Prepared by ...". 10 eval cases pass on the real AI. Splitting one request across several specialists: E4-1 done 2026-12-19 |
| E5-2 | Finance AI: analysis, classification assist, reconciliation assist, statements | P0 | API key | Done 2026-12-19: responsibilities and answer layout (Summary, Calculations, Findings, Missing information) in instructions v2; 10 eval cases pass on the real AI (growth, expenses, margin, receivables, runway, income statement, classification, reconciliation, a payment request it refuses, an injection) |
| E5-3 | FP&A AI: budgets, forecasts, variance, scenarios, KPIs | P0 | API key | In progress 2026-12-19: responsibilities and answer layout (Summary, Assumptions, Figures, What to watch) in instructions v2; 10 eval cases written, 1 run so far (passes); the rest wait for the next free daily AI allowance |
| E5-4 | Business Analyst AI: research, analysis, recommendations, reports | P0 | API key | In progress 2026-12-19: responsibilities and answer layout (Summary, Analysis, Recommendations) in instructions v2; 10 eval cases written, 1 run so far (passes) |
| E5-5 | Marketing AI: content, campaigns, SEO support, planning | P0 | API key | In progress 2026-12-19: responsibilities, no invented statistics (placeholders instead) and answer layout (Summary, Draft, Next steps) in instructions v2; 10 eval cases written, 2 run so far (pass) |
| E5-6 | Tool library v1: `knowledge.search`, `finance.read_records`, `calc.evaluate`, `report.render` | P0 | — | Partly done 2026-12-19: read-only tools on data that exists: `calc.evaluate`, `business.summary`, `business.records` (names/titles, statuses, due dates; open or overdue; never contact details or descriptions) and `reports.latest` (numbers of the newest saved report); given to Finance, FP&A and Business Analyst AI as a new active version (migration 0021). Waiting for their data: `knowledge.search` (knowledge hub, E7) and `finance.read_records` (financial records); `report.render` comes with deliverable export (E6-6). Re-checked with the real AI 2026-12-24 (`tests/evals/test_tools_eval.py`), which had never been done: the Executive AI asked the person for records its team can look up, and the calculator cut results to four decimals. Fixed: the Executive AI is told what each specialist can look up; the calculator keeps eight decimals, takes up to 12 calculations in one call and lets steps be named. Still open: `knowledge.search` (E7) and `finance.read_records` (C2C stores no financial records yet) |
| E5-7 | Eval harness + ≥10 cases per agent incl. injection and tool-misuse cases | P0 | API key | Done 2026-12-19 (harness and cases): `apps/api/tests/evals`, 50 cases (10 per employee) incl. injection, misuse and missing-information cases; checks figures, who got the work, layout, no LaTeX or added currency, no claimed actions, sign-off. Off unless `C2C_EVAL=1` (real AI, about 150 units a case). Results 2026-12-19: 24 of 24 run cases pass after tuning; 26 still to run. 2026-12-22 on NVIDIA (routine runs): 45 of 50 at first, 50 of 50 after migration 0028 (reconciliation, totals, growth months, weekly plans), the Executive AI assigning requests no one can look up, and a fairer claimed-action check; migration 0028 is live on the test link since 2026-12-23. Final check on Cloudflare (what clients get), started again 2026-12-24 because the E5-6 fixes changed the AI code: 23 of 50 cases run, 19 pass, every checked figure right (6,043 units, about 263 a case). Two failures were faults of the test (fin-pay, ba-branches; fixed, to run again); fin-expenses and fpa-payback give the right answer without the Calculations or Figures heading. 27 cases still to run. 2026-12-25: 31 of 50 had passed on Cloudflare when its free limit stopped the run; mkt-campaign gave no usable answer, fin-pay was a fault of the test. Then the AI code changed (D-09: NVIDIA finishes what Cloudflare cannot; cut-off answers asked again shorter; answers without their headings sent back; Marketing AI groups long plans by month, migration 0033), so all 50 must pass again. **NVIDIA: 49 of 50; the failed one (mkt-campaign) fixed and passing. Cloudflare final check: to run once, after the AI can search files (E7-4, E7-6), about 13,000 units** |
| E5-8 | Sales, Operations, Communication AI | P2 | API key | Pending |

## E6 — Command Center and approvals (M6, Phase 6)

| ID | Item | Pri | Ext | Status |
|---|---|---|---|---|
| E6-1 | Three-panel Command Center (sidebar / conversation+progress / details+credits+approvals) | P0 | — | Done 2026-12-19: a request's page has three panels on wide screens: the company's recent requests with New request (left), the request, answer, each specialist's work and live progress (middle), and the actions needing approval from that request, credits used and available, and who worked on it (right); one column with an All requests link on phones. The Command Center shows how many approvals wait (for your decision, or from your own requests). API: approvals list filters by `task_id` |
| E6-2 | Conversation history, contextual follow-up, attachments | P0 | — | Partly done 2026-12-19: follow-ups and conversation history. Under a finished answer, Ask a follow-up starts a new request in the same conversation; the AI team is given up to 5 earlier questions and answers (shortened when long); the page lists earlier requests and follow-ups. Only your own finished request can be followed (API and a database trigger, migration 0024). **Attachments pending**: need file storage and scanning (with E7 documents) |
| E6-3 | Approval policies, requests, decisions (L1/L2/L3), no self-approval | P0 | — | Done 2026-12-19 (API): `approval_requests`, `approval_decisions` (never changed), `approval_policies` (migration 0022, RLS). AI tool `actions.propose`: level 2 = record status changes (projects, deliverables, service requests) wait as pending and are carried out only when a member with `approvals.decide` and `business.write` approves, in that person's session; level 3 (payments, transfers, tax, legal, payroll) recorded as restricted, never decided or carried out. No self-approval unless the company's policy allows it per action (owners/admins). A record changed meanwhile is not overwritten. Decisions and policy changes audited. `/v1/orgs/{org}/approvals`. Not yet: the AI employees are not given `actions.propose` until tonight's eval run is reviewed; the inbox screen is E6-4; approval notifications are E6-5 |
| E6-4 | Approval inbox UI: approve / reject / request changes / history | P0 | — | Done 2026-12-19: menu Approvals (people who send requests); list filtered by status (waiting, done, not carried out, rejected, changes asked, restricted) with the three levels explained; detail page with what would change, why, the result, and the decision history; decide form (approve / reject / ask for changes, comment required when asking for changes) shown only when the API says this person may decide; restricted actions show a warning and no form; owners and admins switch self-approval per action. Checked in a local browser with synthetic data |
| E6-5 | In-app notifications + preferences | P1 | — | Done 2026-12-19 (in app): people with approval rights get a bell notification when an AI action waits for them (never the person who asked); the person who asked hears the outcome (done, not carried out, rejected, changes asked). Both can be switched off in notification settings; Open leads to the approval. Email waits for an email service |
| E6-6 | Deliverable export (PDF/DOCX/XLSX) | P1 | — | Done 2026-12-19: a finished AI answer downloads as PDF, Word or Excel (buttons under the answer; only the person who asked can download; each download audited). Headings, lists, bold and tables kept; Excel puts each table on its own sheet with figures as numbers (60,000, (2,000), 41.7%) and never turns text into formulas; the AI notice is in every file. Free open-source libraries (fpdf2, python-docx, openpyxl, markdown-it-py); PDF font DejaVu in the server image. Limit: right-to-left scripts (Urdu, Arabic) are not joined correctly in PDF yet |

## E7 — Knowledge and documents (M7, Phase 7)

| ID | Item | Pri | Ext | Status |
|---|---|---|---|---|
| E7-1 | Secure upload: size/MIME validation, storage, ClamAV scan | P0 | Scanner server (Oracle) | Built + tested 2026-12-24: page Files (add, folders, search, download, restrict to managers, delete), type checked by contents, macros and oversized archives refused, 8 MB a file, 100 MB a company, private storage reached only through the API, every download recorded. Live on the test link: add, open, download and delete checked there 2026-12-24. ClamAV checked with the real scanner on the laptop (EICAR found, also inside a zip). **Left:** a server for the scanner (needs about 1.3 GB of memory, more than Render free). Until then only companies in `c2c.ai_test_organizations` (made-up data) may add files, marked "not scanned" (D-34). Stored files are in the nightly backup (first real run with a file 2026-12-24) |
| E7-2 | Extraction: PDF, DOCX, XLSX, CSV, TXT | P0 | — | Built + tested 2026-12-24: read when the file is added, in a separate process without the server's keys and with a time and memory limit; kept with its page or sheet for later citations. Scans and pictures give "no text found" (OCR is E7-7) |
| E7-3 | Chunking + embeddings + pgvector HNSW index | P0 | — | Pending |
| E7-4 | Permission-aware retrieval (org + document ACL filtered before ranking) | P0 | — | Pending |
| E7-5 | Folders, versions, delete → chunk/embedding purge, re-index | P0 | — | Pending |
| E7-6 | Source citations in agent outputs | P0 | — | Pending |
| E7-7 | Image OCR | P2 | — | Pending |

## E8 — Billing and credits (M8, Phase 8)

| ID | Item | Pri | Ext | Status |
|---|---|---|---|---|
| E8-1 | Plans, pricing rules, entitlements as configuration + admin UI | P0 | Founder: AI credits a month for each plan | Built + tested 2026-12-24 (migration 0031): staff page Plans (price, setup, monthly credits, whether unused credits stay, what is included, on offer), starting with the five published plans and prices; monthly credits are empty until the founder decides them. A company keeps the terms it agreed when a plan changes later. The API refuses new AI requests, files or reports that the plan does not include; what exists stays readable; a company without a plan may use everything (D-35). **Left:** the published limits on AI employees (3 / 7 / 15) are not enforced yet, because that changes the AI code, which is frozen until the Cloudflare check ends; the public pricing page is still changed separately |
| E8-2 | Stripe Checkout + Billing Portal (test mode) | P0 | Stripe test keys | Pending |
| E8-3 | Stripe webhooks: signature check, replay-safe `webhook_events` | P0 | Stripe test keys | Pending |
| E8-4 | Credit allocation on plan start; free 3–5 introductory credits; expiry jobs | P0 | — | Built + tested 2026-12-24: 5 introductory credits (since E2-7); a plan's credits are given when it starts and then once a month, when the company next uses or looks at its credits (no clock job needed); unused plan credits stay or end, as the plan says; introductory and staff-given credits never end |
| E8-5 | Admin credit adjustments (audited); usage visibility for customers | P0 | — | Done 2026-12-22: staff add or remove credits with a reason (audited, since E2-7); menu Credits & usage (owners, admins, finance managers: the roles with `billing.read`) shows available, balance and set aside, AI work and credits charged in the last 30 days per AI employee and per day, and every balance change (credits given, corrections, charges with a link to the request), newest first, never edited. Definitions in the metric catalogue (area credits). API: `/credits?changes_only=true` |
| E8-6 | Enterprise custom agreements | P1 | — | Partly built + tested 2026-12-24: staff can start any plan with a price and monthly credits agreed with that one company, and a note only staff see. Own feature lists or contract documents per company: pending |
| E8-7 | Nightly ledger ↔ wallet reconciliation | P1 | — | Done + tested 2026-12-24: migration 0029 compares every wallet (balance and set aside) with its ledger. The nightly backup job runs it on the restored copy and fails, so GitHub emails the owner, if any differ (totals only in the public log). The Administration page checks live and names the company with both figures. It only reports; a person corrects |

## E9 — Dashboards (M9, Phase 3)

| ID | Item | Pri | Ext | Status |
|---|---|---|---|---|
| E9-1 | Client: overview, AI workforce, tasks, approvals, knowledge, finance & analytics framework, billing, settings, support | P0 | — | Partly done 2026-12-16: company overview (welcome, role, team size, live counts of active clients / open projects / open requests / deliverables in progress, work overdue or due in 14 days, latest open requests, getting-started prompt; later-phase areas labelled with their phase, including finance from connected accounts (Phase 9), no sample numbers). Phase 3 final check passed 2026-12-17 (PROJECT_STATUS section 3). AI workforce, tasks, approvals, knowledge, finance, billing, support pending (Phases 5-8) |
| E9-2 | Founder: executive overview, financials, customers, sales pipeline, AI workforce monitoring, operations | P0 | — | Partly done + tested (Phase 3 step 4): overview of customers, website requests and the sales pipeline (leads, stages, activity, request → lead, conversion, follow-ups; D-31). Financials wait for billing (Phase 8), AI workforce for Phases 4–5 |
| E9-3 | Admin: users, orgs, roles, agents, models, prompts, credits, plans, integrations, feature flags, logs, audit, health, jobs | P0 | — | Partly done + tested (Phase 3 step 5): user accounts (search, staff-only filter, pages; listing is audited) and live system health (database, Redis, schema version, totals). Organisations and the audit log were already there (E1-8). AI employees, their versions and the AI work log: done 2026-12-24 (E4-4, E4-8). Credits, plans, feature switches (Phase 8), integrations (Phase 9), jobs and error monitoring (Phases 4, 11) come with their phases |
| E9-4 | Metric definitions catalogue (formula + source) for every displayed metric | P0 | — | Done + tested 2026-12-17 (Phase 3 step 7): 30 definitions (meaning, how it is counted, source tables, time rule, page) kept in the API next to the code that counts (`GET /v1/metrics`, page "How numbers are calculated" linked from every dashboard and report). Staff and admin definitions are shown only to C2C staff. A test fails if any number in a dashboard or report response has no definition, or a definition points at a field that does not exist |
| E9-5 | Global search, breadcrumbs, notifications centre | P1 | — | Done + tested 2026-12-16 (Phase 3 step 6, D-33): shared app frame with breadcrumbs; search box in the top bar that searches only what you may open (your organisations’ clients, projects, requests and deliverables; for C2C staff with two-factor also organisations, sales leads and website enquiries); bell with unread count and a notifications page (open, mark all read, per-type on/off). Email notifications wait for an email service |
| E9-6 | Business ops entities: clients, projects, service requests, deliverables, reports | P0 | — | Partly done 2026-12-16: clients, projects, service requests and deliverables (add, edit, delete, search, filter, links between them; each company sees only its own, enforced in the database; roles decide who can add, change or delete; tested by API, database and browser tests). Reports done + tested 2026-12-17 (Phase 3 step 7): a saved report counts the organisation's own records for chosen dates (added, requests by category and priority, work due and how much is finished now, overdue, status) and keeps the records behind every number with links; never edited after it is made; read / make / delete by role; each company sees only its own, enforced in the database (migration 0011); API, database and browser tests. Records have no completion date yet, so reports cannot say whether work finished on time |
| E9-9 | Time-limited support access: a client owner grants C2C support staff read access to their organisation for a set time, with a reason; every use audited (moved from E1-8) | P1 | — | Done + tested (Phase 3 step 5, D-32): owners and admins give read-only access for 1 hour to 7 days with a reason and can end it at once; staff with two-factor read clients, projects, requests and deliverables only while it is open (enforced in the database); the client sees every look |

## E10 — MVP release gate (M10)

| ID | Item | Pri | Ext | Status |
|---|---|---|---|---|
| E10-1 | Part 18 critical security tests (8 scenarios) automated and passing | P0 | — | In progress: 5 of 8 pass and 1 partly on 2026-12-24; 2 wait for their feature (SOFT_LAUNCH A4, TESTING.md "Part 18 critical tests") |
| E10-2 | Part 23 checklist evidence recorded in PROJECT_STATUS | P0 | — | Done 2026-12-24: PROJECT_STATUS section 4 lists all 20 items with their evidence, kept current as phases finish |
| E10-3 | Remaining Part 24 docs: API_DOCUMENTATION, AI_AGENT_SPECIFICATIONS, INTEGRATIONS, DEPLOYMENT | P0 | — | Done 2026-12-24: all four written and checked against the code. AI_AGENT_SPECIFICATIONS section 11 gets the final Cloudflare result when that check finishes (E5-7) |

## E11+ — Post-MVP (P2)

| ID | Item | Ext |
|---|---|---|
| E11-1 | Integrations framework UI (connect/disconnect, scopes, sync status, retries) | — |
| E11-2 | Discord notifications | Discord bot token |
| E11-3 | Email drafting + send-with-approval + logging | Email provider |
| E11-4 | Calendar scheduling + meeting summaries | Calendar OAuth |
| E11-5 | QuickBooks data retrieval + reconciliation support | Intuit app approval |
| E11-6 | Airwallex account data + transaction sync | Airwallex access |
| E12-1 | Hindi, Spanish, French, Arabic translations + RTL QA | Translators |
| E12-2 | Voice interface, meeting intelligence | — |
| E12-3 | n8n customer automations (licence check, D-11) | — |
| E13-1 | Load/performance tests, backup + restore drills, runbooks, hosting (D-13), production deploy (**approval required**) | Hosting accounts |
