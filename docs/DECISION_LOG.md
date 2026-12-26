# Connect2Consult (C2C) — Decision Log

Format: lightweight ADRs. **Status** is one of:
- **Accepted** — fixed by the master spec or by facts.
- **Proposed** — the engineering lead's recommendation, awaiting founder approval.
- **Needs input** — the founder must supply something.
- **Deferred**.

Decisions are never edited silently. To change one, add a new entry that supersedes it.

| ID | Decision | Status | Owner |
|---|---|---|---|
| D-01 | Treat C2C as greenfield; Phase 0 docs live in `docs/` | Accepted | — |
| D-02 | Modular monolith: one FastAPI app (+ worker) and one Next.js app with route groups | Accepted (2026-12-12) | Founder |
| D-03 | Repository location and name; Docker/model data on `D:` | Accepted (2026-12-12) | Founder |
| D-04 | Git + private GitHub repository, branch-and-PR workflow | Accepted (2026-12-12) | Founder |
| D-05 | Supabase for Auth and Storage (local stack in dev) | Accepted (2026-12-12) | Founder |
| D-06 | Browser never accesses data directly; FastAPI is the only data gateway; RLS as second layer | Accepted (2026-12-12) | Founder |
| D-07 | Alembic is the sole migration owner | Accepted (2026-12-12) | Engineering |
| D-08 | Arq (Redis) for background jobs instead of Celery | Accepted (2026-12-12) | Founder |
| D-09 | AI providers for Phase 4a: free open models behind one switchable gateway (NVIDIA trial for development, Cloudflare Workers AI for client data) | Approved by founder 2026-12-18, changed the same day to **Cloudflare Workers AI first** (free plan only; NVIDIA optional backup for testing) | Founder |
| D-10 | Thin in-house LLM provider layer; no agent framework in MVP | Accepted (2026-12-12) | Engineering |
| D-11 | Defer n8n until Phase 9+ | Accepted (2026-12-12) | Founder |
| D-12 | Brand assets: logo and colours taken from the founder's 2026 brochure | Accepted (2026-12-15) | Founder |
| D-13 | Production hosting chosen in Phase 11 | Deferred | Founder |
| D-14 | pnpm workspaces + uv as package managers | Accepted (2026-12-12) | Engineering |
| D-15 | Install WSL2 and run Docker Desktop on the WSL2 backend | Needs input (founder action) | Founder |
| D-16 | Re-sequence: AI engine "walking skeleton" before the full dashboards | Accepted (2026-12-12) | Founder |
| D-17 | Synthetic data only; real client files are never used in development | Accepted | — |
| D-18 | i18n framework from Phase 1; English content first; other languages in Phase 10 | Accepted (2026-12-12) | Founder |
| D-19 | MVP ships the first five AI employees named in Part 6.1 | Accepted | — |
| D-20 | Stripe in test mode only until explicit approval for live keys | Accepted | — |
| D-21 | Embedded PostgreSQL (`pgserver`) for API tests when no database is available | Accepted (engineering, 2026-12-12) | Engineering |
| D-22 | Work within Smart App Control: `python -m` launchers, pure-Python SQLAlchemy | Accepted (engineering, 2026-12-12) | Engineering |
| D-23 | App tables in schema `c2c`; org id taken from the URL path | Accepted (engineering, 2026-12-12) | Engineering |
| D-24 | No `user_sessions` table: Supabase Auth owns sessions | Accepted (engineering, 2026-12-12) | Engineering |
| D-25 | i18n: single English locale now; URL locale prefixes arrive with the Phase 2 website | Proposed (refines D-18) | Founder |
| D-26 | Platform roles granted only by an operator CLI; staff see org metadata, never tenant content | Accepted (engineering, 2026-12-12) | Engineering |
| D-27 | Two-factor sign-in: authenticator app; enforced once on; owners reminded; recovery codes | Accepted (2026-12-13) | Founder |
| D-28 | Cloud-first, free-tier platform plan (GitHub, Supabase, Cloudflare, Render, Upstash, Resend, Sentry); see CLOUD_PLATFORM_PLAN.md | Proposed (refines D-13) | Founder |
| D-29 | Website requests go to their own `website_enquiries` table, not `service_requests` | Accepted (engineering, 2026-12-13) | Engineering |
| D-30 | Keep fast pre-built pages; scripts keep `'unsafe-inline'` CSP until launch review | Accepted (2026-12-14) | Founder |
| D-31 | Sales pipeline is staff-only: employees read and edit every lead, only owners and admins delete | Accepted (2026-12-16) | Founder |
| D-32 | Time-limited, read-only support access: client owners/admins give it (1 hour to 7 days), staff need two-factor, every look logged | Accepted (2026-12-17) | Founder |
| D-33 | In-app notifications: who is told what; email copies once an email service is chosen | Accepted (2026-12-17) | Founder |

---

## D-01 — Greenfield project; Phase 0 documentation in `docs/`
- **Date:** 2026-12-12 · **Status:** Accepted
- **Context:** A full search of `C:`, `D:`, the user profile and OneDrive found no C2C repository, code or assets. `E:\AI-Lab` doesn't exist (no `E:` drive) and WSL isn't installed. The founder selected the empty folder `C:\Users\DELL\C2C AI`.
- **Decision:** Plan a new build. There is nothing to migrate or preserve apart from the master plan.
- **Consequence:** The spec's "reuse existing work" guidance applies to open-source components, not to existing C2C code.

## D-02 — Modular monolith; one web app with route groups
- **Status:** Accepted — approved by founder 2026-12-12
- **Context:** Part 5.8 calls for a modular monolith and no unnecessary microservices. Part 20 suggests four web apps and five services.
- **Decision:**
  - `apps/api` is a single FastAPI codebase with strict internal modules. It runs as two processes: `api` and `worker`.
  - `apps/web` is a single Next.js app with `(public)`, `(app)`, `(founder)` and `(admin)` route groups, each guarded by middleware and server-side permission checks.
- **Why:**
  - One deployment, one auth integration and one design system.
  - Shared components without cross-app packaging.
  - Much lower ops cost for a founder-led team.
  - Module boundaries keep a later split possible.
- **Trade-off:** The public website shares a deploy with the app. That's acceptable for the MVP; it can be split out later if marketing needs its own release cadence.

## D-03 — Repository location, name and heavy-data placement
- **Status:** Accepted — approved by founder 2026-12-12
- **Context:**
  - The spec says to keep development files on project storage and Docker/model data off the internal SSD.
  - This machine has one 512 GB SSD: `C:` has 86 GB free and `D:` has 264 GB free. There's no external drive.
  - The chosen folder path contains a space (`C2C AI`). Spaces in paths regularly break Docker bind mounts, Python venv shims, some npm scripts and shell tooling on Windows.
- **Recommendation:**
  - Create the repo as `D:\AI-Lab\c2c` (no space, more headroom, matches the spec's `AI-Lab` convention). Move these six docs there.
  - Move the Docker Desktop disk image to `D:\Docker` and set `OLLAMA_MODELS=D:\AI-Lab\ollama-models`.
- **Alternative:** Keep `C:\Users\DELL\C2C AI` and accept the risks above (R-07).
- **Founder to decide:** location and folder name.

## D-04 — Version control and workflow
- **Status:** Accepted — approved by founder 2026-12-12
- **Decision:**
  - `git init` with `main` as the default branch, and a **private** GitHub repository.
  - Work happens on short-lived feature branches merged by PR, with CI required.
  - Conventional commits.
  - Nothing is pushed or published without the founder's go-ahead.
- **Prerequisites:** The founder sets `git config --global user.name/user.email` and creates or authorises the GitHub repo. `gh` CLI is optional.

## D-05 — Supabase Auth and Storage
- **Status:** Accepted — approved by founder 2026-12-12
- **Context:** The spec names "Supabase Auth or equivalent" and S3-compatible storage.
- **Decision:**
  - Use Supabase Auth for sign-up, login, MFA, magic links and OAuth, and Supabase Storage for files.
  - In development, run the Supabase CLI local stack in Docker. It includes Postgres with pgvector, so it also serves as the dev database.
- **Why:**
  - Free or low cost at MVP scale.
  - MFA and JWTs out of the box.
  - Postgres-native, so RLS works the same in dev and prod.
  - One vendor for DB, Auth and Storage reduces ops work.
- **Alternatives considered:**
  - Self-built auth in FastAPI: more security surface area to own.
  - Clerk or Auth0: per-MAU cost and a second identity store.
- **Risk:** Some vendor coupling. It's mitigated because the backend only depends on standard JWT/JWKS verification and the S3 API.

## D-06 — Single data gateway; RLS as defence in depth
- **Status:** Accepted — approved by founder 2026-12-12
- **Decision:**
  - The Next.js app uses Supabase **only** for authentication. All reads and writes go through FastAPI.
  - FastAPI connects with a role that has no `BYPASSRLS` and runs `SET LOCAL app.current_org_id` per transaction.
  - Every org-scoped table has an RLS policy.
- **Why:** Part 8 asks for tenant isolation at both the app and DB levels and says never to trust client-supplied org IDs. One gateway means one place to enforce permissions, audit, credits and approvals.

## D-07 — Alembic owns all migrations
- **Status:** Accepted — approved by founder 2026-12-12
- **Decision:** All schema changes, including RLS policies and pgvector indexes, are Alembic migrations in `apps/api/migrations`. Supabase's own migration system is not used for app tables.
- **Rule:** A destructive migration needs a backup plus explicit approval (Part 1).

## D-08 — Background jobs: Arq instead of Celery
- **Status:** Accepted — approved by founder 2026-12-12
- **Context:** The spec says "Celery or equivalent". The backend is async (FastAPI/SQLAlchemy async). Celery's async support is limited, and Celery workers aren't supported natively on Windows.
- **Decision:**
  - Use Arq (asyncio, Redis-backed) for dispatch.
  - Task and step state lives in Postgres, which makes retries and resumption independent of the queue.
  - Scheduled jobs (credit expiry, wallet reconciliation, integration sync) use Arq cron.
- **Fallback:** If a needed feature is missing (e.g. complex routing or canvas workflows), swap the dispatch layer for Celery behind the same `enqueue()` interface.

## D-09 — AI providers, budget and offline-first development
- **NVIDIA for every company while there are no real clients (founder, 2026-12-25): "let real client use nvidia we will shift later on when real clients comes in for now use it for real clients and complete the tests".** Setting `AI_BACKUPS_FOR_ALL=true` on the test link lets every company use the backups, not only listed ones. It is off by default and refused when `ENVIRONMENT=production`. **Set it to false before the first real client's data goes in:** NVIDIA's trial terms allow testing only and let it keep prompts. This replaces "only listed companies" below for as long as it is on.
- **NVIDIA finishes what Cloudflare cannot (founder, 2026-12-25, relayed by the C2C AI session): "well even cloud fare can not complete a task then let nvidia do the job".** Besides a used-up allowance, a Cloudflare error or an answer that cannot be used now also moves the request to NVIDIA. Only for companies listed in `c2c.ai_test_organizations`; real clients' data still never goes to NVIDIA. Unusable answers no longer count towards what the company can afford for the request (migration 0032), but they do count towards the fixed limit of 10 credits, 20 calls and 5 minutes. A company without credits is still stopped. An answer cut off at the length limit is recorded as `cut_off` and asked for once more in a shorter form; that is also what real clients get. Not decided: raising the length limit from 2,000 to 3,000 tokens. Final checks still use Cloudflare only.
- **Cloudflare's allowance does not fully come back at 00:00 UTC (measured 2026-12-25).** At 05:40 UTC Cloudflare refused calls with error 4006 ("daily free allocation used up") while its own dashboard showed 4,000 of 10,000 used that day and 12,890 in the last 24 hours. Its documentation says the limit resets at 00:00 UTC. Plan with less than 10,000 units on the day after a busy day.
- **Free plan only (founder, 2026-12-22, relayed by the C2C AI session): "no not using cloud fare paid plan".** Cloudflare Workers AI stays on its free plan; there is no AI budget cap work and no $5 Workers plan. When the free allowance runs out, a real client's request ends with "Today's free AI allowance is used up. Please try again tomorrow."
- **Cloudflare first, then NVIDIA (founder, 2026-12-22: "now what i want is two use both and when cloud ai workspace credit finish swtich to nvidia").** Only companies listed in `c2c.ai_test_organizations` may fall back to NVIDIA. On the c2c-test project all 4 companies are listed, Connect2Consult included (founder, in the session: keep it on while there are no real clients; the founder says when real clients start, and then it is removed). NVIDIA retired `openai/gpt-oss-120b`/`20b` (HTTP 410); the backup now uses `nvidia/nemotron-3.5-super-vl-120b-a12b` for both sizes, tested live 2026-12-22 with made-up data. Render's key is `NVIDIA_API_KEY`.
- **Cheaper AI test runs (founder, 2026-12-22: "yes").** Eval runs re-run only cases that failed or changed (`C2C_EVAL_FINAL=1` runs every case); all runs on a computer share one daily counter of 3,000 units; a run stops at the first "allowance used up" (tests/evals/test_agents_eval.py).
- **Cloudflare's full free allowance first (user, 2026-12-24: "10,000 neaurons should be used first").** The app's own stop moves from 9,000 to 10,000 units a day; NVIDIA answers only after that, and only for made-up test companies. Free plan only: past its allowance Cloudflare refuses calls and never charges. Measured on 12 requests: about 254 units each (136 to 431), so roughly 35 to 40 AI requests a day.
- **Routine AI tests on NVIDIA (user, 2026-12-22: "can we like shift from cloud fare to nvidia to test AI emolyees").** Routine eval runs use NVIDIA's free trial (eval companies hold made-up data only), so Cloudflare's daily allowance stays for the test link. NVIDIA's model is not the one real clients get, so a change to the AI employees counts as finished only after a final check on Cloudflare (`C2C_EVAL_FINAL=1`, within the daily counter: 3,000 units, or a higher `C2C_EVAL_UNIT_LIMIT`; 8,500 from 2026-12-24 so that all 50 cases finish in two days). Since 2026-12-23 a final check never falls back to another provider, and it continues the next day with the cases not yet passed.
- **Tests on the real model sizes (user, 2026-12-22: "Yes, real sizes").** The first plan ran routine evals on the small model. On Cloudflare's small model only 11 of 23 cases passed, while 4 of the 5 AI employees use the large model in real use (Finance passed 20 of 20 on it earlier). So every eval step now runs on the size its AI employee really uses.
- **Free backups for testing (founder, 2026-12-20, relayed by the C2C AI session): "yes if getting the free plan can help with the testing".** When Cloudflare's free allowance is used up (our daily stop or its HTTP 429), the gateway tries free backups in this order: **NVIDIA** (build.nvidia.com, `openai/gpt-oss-120b` / `openai/gpt-oss-20b`), **Cerebras** (`gpt-oss-120b`), **Groq** (`openai/gpt-oss-120b` / `openai/gpt-oss-20b`): the same gpt-oss models as Cloudflare, so answers match. Each is used only when its key is set (`NVIDIA_API_KEY`, `CEREBRAS_API_KEY`, `GROQ_API_KEY`).
  - **Never for client data.** None of the three is "allowed for client data". The gateway sends them a request only for a company listed in `c2c.ai_test_organizations` (migration 0026: made-up data, such as eval companies and the founder's test companies). Every company is treated as a real client unless listed. The app can only read that list; an operator adds a company as the database owner: `INSERT INTO c2c.ai_test_organizations (org_id, note) VALUES ('<org id>', 'test');`.
  - Usage records name the provider that answered each call. When every provider a company may use is out of allowance, the request ends with "Today's free AI allowance is used up. Please try again tomorrow."
  - **Cerebras, checked 2026-12-20 on Cerebras's own pages** (inference-docs.cerebras.ai/support/rate-limits, cerebras.ai/pricing, terms of use and privacy policy dated 27 Aug 2024): no permanent free tier. New accounts get a one-time US$5 credit **only after adding a payment method**; it expires 30 days after activation, then API access stops until credits are bought. Trial limits for gpt-oss-120b: 5 requests a minute, 30K uncached / 90K total tokens a minute, 1M tokens an hour and a day. The pricing page marks it "not intended for production use". The terms deny Cerebras the right to train or fine-tune on prompts and outputs, and the privacy policy says inference inputs and outputs are not retained (a separate data processing agreement was not found). **Because it needs a payment card, which the founder's free-only rule excludes, Cerebras stays off (no key) unless the founder decides otherwise.** The code supports it.
  - Groq (rechecked 2026-12-20, console.groq.com/docs/rate-limits): free plan, gpt-oss-120b about 30 requests a minute, 1,000 a day, 8K tokens a minute, 200K tokens a day; no card needed. NVIDIA: trial terms as in the table below (testing only; may use inputs to improve its models).
- **Final decision (founder, 2026-12-18): "yes go with cloudflare".** Cloudflare Workers AI is the only provider for now, for testing and later for clients: on the free plan, requests simply stop at the daily allowance (10,000 neurons, reset 00:00 UTC) and nothing is charged unless the paid plan is chosen. Models: `@cf/openai/gpt-oss-120b` for harder steps, `@cf/openai/gpt-oss-20b` for simple ones (neither is on Cloudflare's paid-only list, checked 2026-12-18). NVIDIA's trial stays an optional free backup for testing with made-up data. No payment card on either account.
- **Earlier status:** Approved by the founder 2026-12-18: "can we start from open sourced models for now for free? Nvidia offers free GPUs and Models to use we can use them for now". Free models only for now: NVIDIA's free trial for development with made-up data; Cloudflare Workers AI for real client data when pilots start. No paid budget approved: the gateway stops at the free limits. The founder creates the NVIDIA (and later Cloudflare) accounts and keys. While there are no clients and only made-up data, NVIDIA may also serve the cloud test link (founder, 2026-12-18: "for now i dont have clients we are just checking"); the switch to Cloudflare happens before the first real client. Proposed 2026-12-17.
- **Context:**
  - Rule 9 says local development must not require paid APIs; the spec forbids paid API costs without authorisation.
  - The founder asked (2026-12-17) to start with free open-source models, for example NVIDIA's free models and GPUs.
  - This laptop: Intel Core i7-1185G7 (4 cores), 31.7 GB RAM, Intel Iris Xe graphics, no NVIDIA GPU. Local models run on the CPU only (Ollama's Intel GPU support is experimental).
- **What the free options really allow** (checked 2026-12-17 on each provider's own pages):

| Option | Free allowance | May we use it for real clients? | What happens to prompts | OpenAI-style API |
|---|---|---|---|---|
| NVIDIA API Catalog (build.nvidia.com) | Free trial; NVIDIA publishes no fixed limit (about 40 requests a minute is widely reported). Many large open models: Llama 3.3 70B, DeepSeek V4, Qwen3, Kimi K2, GLM 5, gpt-oss 120B, Nemotron 3, plus Nemotron embedding models | **No.** Trial terms (v. 19 Sep 2025, s. 1.2, 1.4): internal testing and evaluation only, not production, unless a paid subscription is bought | Terms s. 3.3: NVIDIA may use inputs and outputs "to improve NVIDIA products and services, including AI models". s. 2.6: no confidential or personal data | Yes (`integrate.api.nvidia.com/v1`) |
| Cloudflare Workers AI | 10,000 "neurons" a day free (roughly 200 short replies a day from a 70B model), then US$0.011 per 1,000 neurons on the $5/month Workers plan. Llama 3.3 70B, gpt-oss 120B/20B, Qwen3, bge embeddings | Yes, it is a normal commercial service (we already plan Cloudflare, D-28) | "Cloudflare does not use Customer Content … to train AI models"; zero data retention | Yes |
| Groq | Free plan, small limits (about 10 requests a minute, 100 a day per model at the time of checking); gpt-oss 120B/20B, Qwen3 | Allowed by its Services Agreement, but limits are too small for clients | Not used for training (agreement s. 4.2); may be logged up to 30 days unless "zero data retention" is switched on; stored in the US | Yes |
| OpenRouter free models (`:free`) | 20 requests a minute, 50 a day (1,000 a day after a one-off $10 credit purchase) | Not suitable: tiny limits, models change often | Depends on the model's host; some free hosts **may train on prompts** | Yes |
| Ollama on this laptop | Free, offline, unlimited | Not for clients (one slow laptop) | Never leaves the laptop | Yes (`localhost:11434/v1`) |

- **Proposal:**
  1. **One gateway in our API.** Every AI call goes through one provider interface. One "OpenAI-style" adapter covers NVIDIA, Cloudflare, Groq, OpenRouter, Ollama and OpenAI; Anthropic gets its own adapter later. Which provider and model to use is set per environment in configuration, not in code, so moving to paid models later is a settings change. Each call logs provider, model, tokens and cost (zero for free tiers), never the prompt text.
  2. **Automated tests and CI** use a built-in fake provider with fixed answers, clearly labelled *simulated*. No network, no cost.
  3. **Development and agent-quality testing** use the **NVIDIA free trial** with large open models (for example Llama 3.3 70B or gpt-oss 120B), with **synthetic data only** (as D-17 already requires). Groq free is the backup when NVIDIA is busy.
  4. **Offline work** uses Ollama on this laptop with a small model (3–8B) and a small embedding model, stored on `D:`. Good for checking the plumbing, not for judging quality.
  5. **Anything with real client data** (a pilot or launch) uses **Cloudflare Workers AI**, which is free up to the daily allowance and does not train on or keep prompts. NVIDIA's trial must never see client data. If quality is not good enough, a paid frontier model (OpenAI or Anthropic) can be switched on later through the same gateway, under a monthly cap the founder sets.
  6. A provider is only "allowed for client data" if it is marked so in configuration; the gateway refuses to send client organisations' data to a provider that is not.
- **What this can't do:**
  - The NVIDIA trial cannot serve real clients, and NVIDIA may change or end it at any time.
  - Free limits make long agent tests slow; they will be throttled and retried.
  - Open models are good but below the best paid models at complex reasoning and long documents; results must be checked before clients rely on them.
  - No uptime guarantee on any free tier.
- **Privacy policy ("AI processing" section):** today it says providers "will be listed here before launch". Nothing changes while only synthetic data is used. Before any real client data goes to AI, the section must name the provider (for example Cloudflare, Inc.), say that prompts are not used to train models and are not kept after processing, and list it as a sub-processor. NVIDIA is not listed because it never receives client data. The legal review (E3-4) should cover this text.
- **Founder to approve:**
  - the plan above (NVIDIA free for development with synthetic data, Cloudflare Workers AI for client data, one switchable gateway);
  - whether a small paid budget may be used later (for example the $5/month Cloudflare plan when the free daily allowance is not enough); until approved, the gateway stops at the free limits;
  - who creates the NVIDIA, Cloudflare (and optionally Groq) accounts. The founder does this; the engineer never creates accounts or keys.

## D-10 — In-house provider layer; no agent framework
- **Status:** Accepted — approved by founder 2026-12-12
- **Decision:**
  - A small `LLMProvider` interface (`generate`, `stream`, `embed`, `count_tokens`) with adapters for OpenAI, Anthropic, Gemini, Ollama and Fake, built on the official SDKs.
  - Orchestration (planning, DAG execution, tool gating, approvals, credits) is our own code.
- **Why:** Part 6 needs exact control over permissions, approvals, credit metering and audit around each model call. General agent frameworks hide that control flow and add dependency churn. Four or five adapters are a modest amount of code.
- **Revisit if:** provider count or feature parity becomes a maintenance burden.

## D-11 — Defer n8n
- **Status:** Accepted — approved by founder 2026-12-12
- **Decision:** Don't include n8n in the MVP stack. Internal automation runs on the worker. Reconsider in Phase 9+ for customer-configurable automations, and check n8n's licence terms (Sustainable Use License) against C2C's commercial embedding plans at that point.

## D-12 — Brand assets
- **Status:** Accepted, 2026-12-15. The founder supplied the *2026 Global Services & Pricing* brochure with the logo and asked for it to be used everywhere, with a fluid style and less vibrant colours.
- **Outcome:** logo traced from the brochure's vector artwork (`apps/web/src/components/logo-paths.ts`) and used in the header, footer, sign-in panel, site icon and social-sharing image. Brand navy `#142B50` and coral `#D26061`, softened (see `docs/DESIGN_SYSTEM.md`). Headings now use a bold sans instead of a serif, matching the brochure. Still welcome: the designer's original logo SVG files.
- **Original note (2026-12-12):**
- **Context:** No C2C logo or brand guide exists on this machine (PROJECT_AUDIT §3.1). The spec forbids inventing a conflicting logo.
- **Proposal:**
  - Until assets arrive, the UI uses a **text wordmark** ("Connect2Consult") set in the chosen typeface, with design tokens drafted from Part 4.1 (navy/charcoal/silver/blue).
  - These are clearly placeholders and are replaced as soon as approved assets are provided.
- **Founder to supply:** primary logo (SVG), white dark-mode logo (SVG), icon/favicon, brand hex colours, typeface.

## D-13 — Hosting
- **Status:** Deferred to Phase 11. No deployment happens without explicit approval.

## D-14 — Package managers
- **Status:** Accepted — approved by founder 2026-12-12
- **Decision:** pnpm workspaces (enabled through `corepack enable`, which ships with Node 24) for JS, and `uv` for Python dependency locking and virtual environments. Both are free, fast and produce reproducible lockfiles.

## D-15 — Local container runtime
- **Status:** Needs input (founder action, admin rights + reboot)
- **Context:** Docker Desktop 29.10 is installed but its engine is stopped, and WSL isn't installed.
- **Recommendation:**
  1. In an elevated PowerShell, run `wsl --install --no-distribution`, then reboot.
  2. Start Docker Desktop and choose the WSL2 backend.
  3. In Docker Desktop, go to Settings → Resources → Advanced → Disk image location and set it to `D:\Docker`.
  4. Limit WSL memory to about 12 GB through `%UserProfile%\.wslconfig`.
- **Alternative:** Hyper-V backend (Windows 11 Pro supports it).

## D-16 — Re-sequencing: AI engine skeleton before the full dashboards
- **Status:** Accepted — approved by founder 2026-12-12
- **Context:** In the spec's order (Foundation → Website → Dashboards → AI engine), the riskiest and most differentiating component comes fourth. The founder and admin dashboards also need real data (tasks, credits, subscriptions) that doesn't exist until the later phases.
- **Proposal:**
  1. Keep Phase 1 as specified.
  2. Then build a **thin vertical slice** of Phases 4 and 6: one task flowing through Executive AI → one specialist → output, with persistence, credits and audit.
  3. Build the website (Phase 2) in parallel, since it's independent.
  4. Build the dashboards progressively, once their data sources exist.
- **Why:** This retires the main technical risk early and stops dashboards being built against fabricated data (Part 4.3).

## D-17 — Synthetic data only
- **Status:** Accepted (engineering rule derived from Parts 1 and 17)
- **Decision:**
  - The client financial files present on this machine are never opened, copied into the repo, used as fixtures or sent to AI providers.
  - All seed and test data is generated synthetically.
  - `.gitignore` blocks spreadsheets and CSVs outside `tests/fixtures/`.

## D-18 — Internationalisation sequencing
- **Status:** Accepted — approved by founder 2026-12-12
- **Decision:**
  - `next-intl`, locale routing, `dir="rtl"` support, Tailwind logical properties, and locale-aware number, currency and date formatting are set up in Phase 1.
  - English content ships first. Hindi, Spanish, French and Arabic translations and RTL QA come in Phase 10, as the spec's phase list says.

## D-19 — First five AI employees
- **Status:** Accepted (Part 6.1, Phase 5)
- **Decision:** The MVP ships Executive, Finance, FP&A, Business Analyst and Marketing AI. Sales, Operations and Communication follow. Communication AI's report-writing role in the Part 6.3 example is covered by Executive AI until then.

## D-20 — Stripe test mode
- **Status:** Accepted (Part 13)
- **Decision:** Only Stripe test keys and the Stripe CLI are used for local webhook forwarding. Live keys need explicit written approval.

## D-21 — Embedded PostgreSQL for API tests
- **Date:** 2026-12-12 · **Status:** Accepted (engineering decision within approved D-05/D-06)
- **Context:** Docker can't start on this machine (virtualization unavailable), but RLS and tenant isolation must be
  tested against real PostgreSQL, not mocks or SQLite.
- **Decision:**
  - Tests use `TEST_DATABASE_URL` when set (CI uses a `pgvector/pgvector:pg16` service container).
  - Otherwise they use the `pgserver` dev dependency, which bundles PostgreSQL 16 + pgvector binaries.
  - Test-only: never used at runtime.
- **Trade-off:** It's PostgreSQL 16, while Supabase local is 17. CI and Supabase runs will cover 17 once available.

## D-22 — Working within Windows Smart App Control
- **Status:** Accepted (engineering)
- **Context:** Smart App Control is in enforce mode. It blocks unsigned `.exe` launchers in virtualenvs and
  SQLAlchemy's compiled Cython modules.
- **Decision:**
  - Invoke tools as `python -m <tool>`.
  - Build SQLAlchemy without C extensions in every environment (`[tool.uv] no-binary-package`), so behaviour is
    identical everywhere.
  - mypy runs in CI only, because its compiled dependency `librt` can't be avoided.
- **Not done:** turning Smart App Control off. That's the founder's security decision.

## D-23 — Schema `c2c`; organisation id from the URL path
- **Status:** Accepted (engineering); refines MASTER_ARCHITECTURE §6.2
- **Decision:**
  - All app tables live in schema `c2c`, which Supabase's auto REST API doesn't expose, and Supabase API roles are
    revoked.
  - Org-scoped routes take the org id from the path (`/v1/orgs/{org_id}/...`) instead of an `X-Org-Id` header.
  - The id is still verified against membership on every request.
- **Why:** The path form is explicit, cacheable and visible in logs. The schema split removes a whole class of
  accidental-exposure risk on Supabase.

## D-24 — Sessions owned by Supabase Auth
- **Status:** Accepted (engineering)
- **Decision:** Part 8 lists `user_sessions`, but Supabase Auth already stores and rotates sessions and refresh tokens.
  Duplicating them would create a second, weaker session store. Session events will be recorded in `audit_logs`
  instead.

## D-25 — i18n sequencing detail (refines D-18)
- **Status:** Proposed. D-18 was approved with "locale routing" in Phase 1; this narrows it, so it needs the founder's OK.
- **Done in Phase 1:**
  - `next-intl` installed; every interface string comes from `messages/en.json`.
  - `<html lang dir>` come from the locale, and an RTL helper is ready for Arabic.
  - Formatting helpers (money as exact decimal strings, numbers, dates).
- **Deferred:** URL locale prefixes (`/en/...`, `/ar/...`) and locale detection.
- **Why:**
  - With only English until Phase 10, prefixes would restructure every route and the auth proxy for no user benefit now.
  - A per-request locale would also stop pages from prerendering.
  - Prefixes matter for search engines, so they belong with the public website (Phase 2), before any second language ships.

## D-26 — Platform (staff) access
- **Status:** Accepted (engineering, within the Part 9 role model)
- **Decision:**
  - Platform roles can't be granted through the API. Only `python -m c2c_api.cli grant-platform-role`, run with the schema-owner connection, can grant them.
  - Staff get no tenant rows through RLS. `GET /v1/platform/orgs` returns organisation metadata only.
  - Every staff listing and every grant or revoke is audited.
  - Time-limited support access to customer content (`platform.support_access`) is a later, separately audited feature.

## D-27 — Two-factor sign-in (MFA) policy
- **Status:** Accepted by the founder on 2026-12-13 ("Keep the reminder"). This softens MASTER_ARCHITECTURE's
  "MFA required for platform roles and org owners" for owners: reminded, and required to delete an organisation.
- **Decision:**
  - Only authenticator-app codes (TOTP). No SMS: it costs money per message and is the weakest factor.
  - Once a person switches it on, every session must pass the code step. The API enforces this itself
    (`403 mfa_required`), so a stolen password alone opens nothing, even when calling the API directly.
  - C2C staff tools (`/v1/platform/*`) always need a two-factor session.
  - Organisation owners are **reminded** on their overview page, and **deleting an organisation needs a
    two-factor session**. They are not forced at sign-up, so creating a first organisation stays simple.
  - Turning it off needs a current code.
- **Alternative:** force owners to set it up before they can use their organisation at all. One line in
  the API if the founder prefers it.
- **Before production:** both done on 2026-12-14.
  - App-code MFA is included free on every Supabase plan.
  - Recovery codes and the operator `reset-mfa` procedure are in place (SECURITY.md).

## D-28 — Cloud-first platform on free tiers
- **Date:** 2026-12-13 · **Status:** Proposed (refines D-13)
- **Context:** The founder asked that nothing (code, files, database, backend, CRM, AI agents, website) depend on the laptop, using free plans and open-source tools until the project earns income.
- **Proposal:** The staged plan in [CLOUD_PLATFORM_PLAN.md](CLOUD_PLATFORM_PLAN.md). In short:
  - **Code:** a private GitHub repository.
  - **Database, auth and storage:** a Supabase cloud project for development.
  - **Web:** Cloudflare, with Vercel Pro as the fallback, because Vercel Hobby is non-commercial only.
  - **API:** Render's free plan; the worker runs in-process until launch.
  - **Queue and rate limits:** Upstash Redis.
  - **Email, errors and uptime:** Resend, Sentry and UptimeRobot.
  - **AI:** the Gemini free tier with synthetic data only, plus one capped paid provider.
  - **Payments:** Stripe in test mode.
  - **Founder's own CRM:** HubSpot free.
  - **Paid upgrades:** only at launch, with each one approved.
- **Open points:**
  - Next.js 16 on Cloudflare (OpenNext adapter) needs a compatibility test.
  - Running the worker in-process needs a small code change.
  - The Supabase free plan has no backups, so a nightly backup job via GitHub Actions is proposed.

## D-29 — Website requests in their own table
- **Date:** 2026-12-13 · **Status:** Accepted (engineering)
- **Context:** The contact and consultation forms are sent by visitors who have no account and no organisation. `service_requests` (planned) belongs to a client organisation and is protected per organisation.
- **Decision:** A separate table, `c2c.website_enquiries`, with no organisation link.
  - Visitors can only add a request, through one locked-down database function. That function caps each email at 5 requests an hour, and the API adds a per-address limit too.
  - The app's database role cannot read the table directly. Staff read it through a second function that checks the new permission `platform.enquiries.read` (C2C owners, admins and internal employees) and a two-factor session. Each read is recorded in the audit log.
  - Forms are plain HTML: they work without JavaScript, and a hidden "honeypot" field turns away simple spam bots.
- **Later:** when a request becomes a client, staff create the organisation and its `service_requests` from it. An email alert to staff waits for an email provider (D-28).

## D-30 — Content Security Policy: strict nonces vs fast pre-built pages
- **Date:** 2026-12-14 · **Status:** Accepted 2026-12-14: option 1, keep fast pre-built pages
- **Context:**
  - The plan asked for a strict, nonce-based CSP: only scripts carrying a per-request secret may run.
  - Next.js's own guide says nonces need every page rendered on each request, and that Partial Prerendering
    / Cache Components (which this app uses: `cacheComponents: true`) is incompatible with nonces.
  - Hash-based CSP cannot cover the per-request inline scripts Next.js streams either.
- **Options:**
  1. **Keep fast pre-built pages (recommended for now):**
     - Scripts keep `'unsafe-inline'`.
     - Every other directive stays strict (`default-src 'self'`, no plugins, no frames, no off-site forms,
       `upgrade-insecure-requests` on https).
     - React escapes all output, and raw HTML is used only for the fixed theme script and escaped JSON-LD.
  2. **Strict nonces:** turn Cache Components off and render every page per request.
     - Slower pages and no CDN caching for the website.
     - Higher hosting cost.
     - A sizeable rework of the public website's static pages.
- **Revisit:** at the Phase 11 security review, or if Next.js adds nonce support for pre-built pages.

## D-31 — Who can use the sales pipeline
- **Date:** 2026-12-16 · **Status:** Accepted 2026-12-16 by the founder: employees edit every lead
- **Context:** Phase 3 adds C2C's own sales pipeline (leads, their stage, estimated value, follow-ups and a log of calls, meetings and notes). It holds prospects' contact details, so it needs clear access rules.
- **Decision:**
  - Three new staff permissions: `platform.sales.read`, `platform.sales.write`, `platform.sales.delete`.
  - C2C owners, platform admins and internal employees can see and edit leads and log activity. Only owners and admins can delete a lead or a logged activity.
  - Like other staff tools: two-factor sign-in is required, the database itself enforces the rules, and every change is recorded in the staff activity log (ids only, no names).
  - A website request can become a lead once; the lead keeps a link to the request, and the request is marked "in progress".
  - Values are the staff member's own estimates, stored per currency and never added across currencies. Conversion = won ÷ (won + lost).
- **Founder's answer:** internal employees can edit every lead, not only the ones they own.


## D-32 — How C2C support may look at a client's records
- **Date:** 2026-12-16 · **Status:** Accepted 2026-12-17 by the founder ("D-32 is fine"): kept as proposed
- **Context:** Phase 3 adds time-limited support access (E9-9): a client lets C2C support read their records to help with a problem. Client data must never be visible to C2C staff without the client's say-so.
- **Decision:**
  - Only the client's owners and admins can give access (new permission `support.manage`). They give a reason and a length: 1 hour, 8 hours, 1 day, 3 days or at most 7 days. They can end it at any time; it ends on its own when the time runs out.
  - Staff need the `platform.support_access` permission (owners, admins and internal employees) and a two-factor sign-in.
  - Access is read-only and covers clients, projects, service requests and deliverables. Members, settings and anything added later are not included.
  - The database enforces all of it: staff can read a client's rows only while an open grant exists, grants can only be ended (never extended or deleted), and the 7-day limit is a database rule.
  - Every page a staff member opens is logged, and the client's owners and admins see that log ("Viewed your projects", who, when).
  - Giving access does not need a two-factor sign-in from the client, to keep it easy; ending it never needs anything.
- **Founder answer (2026-12-17):** accepted as built. Staff need a two-factor sign-in to use access; 7 days stays the maximum; the client giving access does not need two-factor.

## D-33 — Who is told what (in-app notifications)
- **Date:** 2026-12-16 · **Status:** Accepted 2026-12-17 by the founder ("D-33 yes")
- **Context:** Phase 3 adds a notifications centre (E9-5). Notifications must never leak one organisation's data to another.
- **Decision:**
  - In-app only for now. Email notifications come once an email service is chosen.
  - Members are told about: new service requests, status changes to requests they submitted, deliverables marked delivered, and changes to their own role. Owners and admins are also told when C2C support access is given or ended, and the first time support looks at each kind of record.
  - C2C staff are told about new website enquiries or bookings and sales leads given to them. Staff notifications carry no client names or details, only a link to the record (which needs two-factor to open).
  - Nobody is told about their own action. Each person can switch any type off.
  - The database decides who receives a notification, and only for members who may see that kind of record. A notification from one organisation can never reach another. If someone leaves an organisation, its notifications disappear from their list.
  - If saving a notification fails, the action itself still succeeds and the failure is logged.
- **Founder answer (2026-12-17):** yes. Once an email service is chosen (D-28), notifications such as new service requests to company owners also go out by email, with the same per-type on/off switches. Pending until then (E9-5, E3-3).

## D-34 — File upload before a virus scanner is available
- **Date:** 2026-12-24 · **Status:** Accepted by the founder ("Yes, start it")
- **Context:** The ClamAV scanner needs about 1.3 GB of memory, more than the free server has. The Oracle account that would host it is not ready.
- **Decision:**
  - Build file upload now. Without a scanner (`CLAMAV_HOST` unset) only companies listed in `c2c.ai_test_organizations` may add files, with made-up data only, and each file is marked "not scanned".
  - Real clients cannot add files until a scanner runs. With one, every company may, and every file is checked before it is saved; if the scanner does not answer, the upload is refused.
  - Files are kept in Supabase Storage (free plan, about 1 GB for everyone), so a company gets 100 MB and a file 8 MB.

## D-35 — How plans work until online payment exists
- **Date:** 2026-12-24 · **Status:** Built with these defaults; the founder can change each one
- **Context:** The five plans and prices are published on the pricing page, but no monthly credit amounts are. Stripe waits for a test account.
- **Decision:**
  - The app starts with the published plans and prices. Monthly credits stay empty, and a plan cannot start without them, so no number is made up.
  - C2C staff start, change and end a company's plan. The app charges nobody; the founder invoices by hand.
  - A company keeps the price, credits and features it agreed, even when the plan changes later.
  - Unused plan credits stay in the balance unless the plan is set to end them each month. Introductory and staff-given credits never end.
  - Every plan includes everything built so far (AI requests, files, reports) until the founder switches something off. A company without a plan may use everything, so the pilot works as before.

## D-36 — An outside virus scanner until our own runs
- **Date:** 2026-12-26 · **Status:** Chosen by the founder (Cloudmersive free plan); made-up data only until the founder decides otherwise
- **Context:** Our own scanner (ClamAV, D-34) needs a server with more memory than the free one has.
- **Decision:**
  - `CLOUDMERSIVE_API_KEY` set and `CLAMAV_HOST` empty: files of companies with made-up data are checked by Cloudmersive before they are saved. The file's contents are sent to them, without its name or the company's.
  - Real clients still cannot add files. Their files would go to an outside company, and Cloudmersive calls its free plan an evaluation plan. Opening it to them needs the founder's separate decision.
  - Tested on the test link with the real service on 2026-12-26: a clean made-up file was saved as "Scanned, no virus found"; the harmless EICAR test file was refused ("A virus was found") and nothing of it was saved.
  - Only a clear "clean" answer saves a file. No answer, a timeout, a used-up allowance or a wrong key refuses it.
  - Free plan: files up to 3.5 MB (people are told 3.3 MB), 600 scans a month, one at a time.
  - When `CLAMAV_HOST` is set, our own scanner is used instead and nothing is sent out.

## D-37 — The founder's launch answers of 27 December
- **Date:** 2026-12-27 · **Status:** Answers given by the founder; points 1, 4 and 6 still to confirm
- **Context:** The soft-launch list (SOFT_LAUNCH.md) asked the founder for eight things.
- **Decision:**
  - **Legal pages (A1):** "Approve". Open: whether the legal team signed off, and on which text. The pages stay marked as drafts until that is confirmed.
  - **Company details (A2):** Connect2Consult LLC, Albuquerque Plaza, Office 806, 201 Third Street NW, Albuquerque, NM 87102, United States; email Hi@connect2consult.ai. **No phone** anywhere: contact is online, through the website and a chatbot. The email is shown only once the domain receives mail.
  - **Email service:** a Resend account exists. The app needs a sending-only key, which the founder enters in the hosting dashboard; it never goes in chat or git.
  - **Real clients and data (A10):** not decided; to be discussed. D-17 (made-up data only) still applies.
  - **Pilot setup (A11):** a separate free setup is approved. Each account, project or service is still confirmed when it is created.
  - **Backups:** the founder reports the backup key is copied off the laptop and a practice restore is done. Not yet confirmed in the notes.
  - **Pilot billing (A9):** the pilot is free.
  - **Trying the app:** every person who signs up gets 10 free AI requests, then a plan is recommended from their real usage. This needs a design first (per person or per company, repeat sign-ups, a full shared AI allowance, a daily cap on new trials) and plan sizes from the founder (`plans.monthly_credits` is empty, D-35). Open sign-up for real people waits for A10, email and A1, so it is built switched off.
  - **Chatbot:** wanted. A short design comes first.

