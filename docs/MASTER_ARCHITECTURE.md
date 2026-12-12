# Connect2Consult (C2C) — Master Architecture

| | |
|---|---|
| **Document** | MASTER_ARCHITECTURE.md |
| **Date** | 2026-12-12 |
| **Status** | **Approved by founder 2026-12-12.** Nothing here is built yet. Choices marked *(D-nn)* are recorded in `DECISION_LOG.md` |
| **Inputs** | Master Execution Plan v1.0; `PROJECT_AUDIT.md` |

Diagrams use Mermaid, which GitHub and VS Code render.

---

## 1. Current architecture (as audited)

No application exists. What exists is a development machine that is only partly ready:

```mermaid
flowchart LR
  subgraph Laptop["Dell Latitude 7420 · Win 11 Pro · 4C/8T · 32 GB · Iris Xe (no CUDA)"]
    subgraph C["C: 200 GB (86 GB free)"]
      P["C:\Users\DELL\C2C AI<br/>empty, no git<br/>(docs/ only)"]
      N["Node 24.10 · npm 11.6"]
      PY["Python 3.12.10 · pip · pipx"]
      G["Git 2.56 (no identity set)"]
      DK["Docker CLI 29.10 / Compose v5.8<br/>ENGINE STOPPED"]
      CC["Claude Code 2.1.346"]
    end
    subgraph D["D: 273 GB (264 GB free) — same physical SSD"]
      E[" (unused for dev) "]
    end
    X1["WSL — NOT INSTALLED"]:::missing
    X2["Ollama — NOT INSTALLED"]:::missing
    X3["Postgres / Redis — NONE"]:::missing
  end
  DK -. needs .-> X1
  classDef missing fill:#fde8e8,stroke:#c0392b,color:#7b1d1d;
```

---

## 2. Architectural principles (from spec Part 5.8, applied)

1. **Modular monolith.** One FastAPI codebase and one Next.js app, with strict module boundaries. Run as two kinds of process (API + worker), not as microservices.
2. **The backend is the only gateway to data.** The browser never queries Postgres or Storage directly, so tenant checks live in one place *(D-06)*.
3. **Defence in depth for tenancy:**
   - application-level checks of organisation membership and permissions;
   - PostgreSQL Row Level Security keyed on a per-transaction `app.current_org_id` setting;
   - a database role without `BYPASSRLS`.
4. **The LLM proposes, code decides.** Tool permissions, approval levels, credit limits and delegation depth are enforced by deterministic code around every model call, never by prompt text.
5. **Interchangeable model providers** behind one internal interface. A deterministic `fake` provider keeps tests offline and free.
6. **Everything that matters is a database row:** tasks, steps, events, approvals, credit transactions and audit logs. Queues only dispatch work; Postgres holds the truth.
7. **Configuration is data:** plans, pricing rules, agents, prompts, model configs and feature flags. No commercial rule is hard-coded (Part 22).
8. **Honest UI:** every metric has a defined source, and "not connected" states are explicit (Part 4.3).

---

## 3. Target system context

```mermaid
flowchart TB
  subgraph Users
    V[Visitor]
    CU["Client users<br/>(org owner, admin, finance mgr, employee, viewer)"]
    FO["Founder / Platform owner"]
    AD["Platform admin / C2C staff"]
  end

  subgraph Edge["Cloudflare (DNS, TLS, WAF, rate limiting)"]
  end

  subgraph Web["apps/web — Next.js (App Router, TS, Tailwind, shadcn/ui)"]
    PUB["(public) website"]
    APP["(app) client portal + Command Center"]
    FDR["(founder) dashboard"]
    ADM["(admin) dashboard"]
  end

  subgraph API["apps/api — FastAPI modular monolith"]
    REST["REST /v1 + SSE streams"]
    WH["Webhook receivers"]
  end

  subgraph Worker["apps/api worker process"]
    ORCH["Orchestrator + agent executor"]
    DOCW["Document ingestion"]
    SYNC["Integration sync / notifications"]
  end

  subgraph Data["Data plane"]
    PG[("PostgreSQL 16<br/>+ pgvector + RLS")]
    RD[("Redis<br/>queue / cache / rate limits")]
    OBJ[("S3-compatible storage<br/>(Supabase Storage)")]
  end

  AUTH["Supabase Auth<br/>(JWT, MFA, OAuth)"]

  subgraph AI["Model providers"]
    OA[OpenAI]; AN[Anthropic]; GE[Gemini]; OL["Ollama (local dev)"]; FK["Fake (tests)"]
  end

  subgraph Ext["External services (credentials pending)"]
    ST[Stripe test mode]; QB[QuickBooks]; AW[Airwallex]; DC[Discord]; EM[Email]; CA[Calendar]
  end

  V & CU & FO & AD --> Edge --> Web
  Web -- "auth only" --> AUTH
  Web -- "Bearer JWT" --> REST
  REST --> PG & RD & OBJ
  REST -- "verify JWT (JWKS)" --> AUTH
  REST -- enqueue --> RD --> Worker
  Worker --> PG & OBJ
  ORCH --> AI
  SYNC --> Ext
  Ext -- signed webhooks --> WH
```

---

## 4. Backend module map (apps/api)

Each module owns its tables, its service layer and its routes. Modules call each other only through service interfaces, never through each other's tables. This keeps a later service split cheap if measurements ever justify one.

```mermaid
flowchart LR
  subgraph core["core (shared kernel)"]
    cfg[config/settings] --- db[db session + RLS context] --- sec[authn JWT verify] --- authz[permission checker] --- audit[audit writer] --- idem[idempotency] --- evt[domain events]
  end
  identity --> core
  tenancy["tenancy (orgs, members, invites)"] --> core
  rbac["rbac (roles, permissions, policies)"] --> core
  agents["agents (registry, versions, prompts, tools, model configs)"] --> core
  providers["llm_providers (OpenAI/Anthropic/Gemini/Ollama/Fake)"] --> core
  orchestrator["orchestrator (planner, DAG executor, limits)"] --> agents & providers & tasks & approvals & credits & knowledge
  tasks["tasks (tasks, steps, deps, events, outputs, attachments)"] --> core
  approvals["approvals (policies, requests, decisions)"] --> core
  knowledge["knowledge (bases, docs, chunks, embeddings, permissions)"] --> providers
  billing["billing (plans, subscriptions, invoices, Stripe)"] --> core
  credits["credits (wallets, ledger, pricing rules, usage)"] --> core
  integrations["integrations (framework, credentials vault, sync logs, webhooks)"] --> core
  ops["business_ops (clients, projects, service requests, deliverables, reports, metrics)"] --> core
  notify["notifications (in-app, email, Discord)"] --> integrations
  analytics["analytics (metric definitions + calculators)"] --> ops & billing & credits & tasks
  admin["admin (feature flags, system health, jobs)"] --> core
```

The spec's `services/*` folders (ai-orchestrator, document-intelligence, workflow-engine, notification-service, integration-service) map to these **Python packages inside the monolith** *(D-02)*.

---

## 5. AI workforce engine

### 5.1 Agent definition (registry)

Agents are **data**, versioned in `agents` / `agent_versions`. They're seeded from version-controlled files (`agents/<slug>/agent.yaml` + `prompt.md`), so prompts get code review and admins can still activate, deactivate, re-model and re-prompt them at runtime (Part 6.2, 12).

```yaml
# agents/finance/agent.yaml (illustrative shape)
slug: finance
name: Finance AI
role: specialist          # executive | specialist
version: 1
model: { provider: anthropic, model: <configured-by-admin>, temperature: 0.2, max_output_tokens: 4000 }
tools: [knowledge.search, finance.read_records, calc.evaluate]   # allow-list
permissions: [finance.records.read, knowledge.read]               # checked against the *requesting user* too
approval_level_max: 1     # this agent can never run L2/L3 tools itself
memory: { scope: task, retain_days: 30 }
limits: { max_steps: 8, max_tool_calls: 12, timeout_s: 180, max_credits: 40 }
input_schema: schemas/finance_input.json
output_schema: schemas/finance_output.json
evaluation: evals/finance/*.yaml
```

### 5.2 Orchestration flow

```mermaid
sequenceDiagram
  autonumber
  participant U as User (Command Center)
  participant API as FastAPI
  participant Q as Redis queue
  participant O as Orchestrator (worker)
  participant EX as Executive AI
  participant SP as Specialist AI(s)
  participant CR as Credits ledger
  participant AP as Approvals
  participant DB as Postgres

  U->>API: POST /v1/tasks {prompt, attachments}
  API->>DB: insert task (org-scoped), task_event(created)
  API->>Q: enqueue plan(task_id)
  API-->>U: 202 + SSE stream URL
  O->>CR: reserve(est. credits, idem_key=task:plan:attempt)
  O->>EX: classify + decompose (structured output = plan DAG)
  O->>O: validate plan: known agents, allowed tools, depth ≤ 1, steps ≤ N
  O->>DB: insert task_steps + task_dependencies
  loop each ready step (deps satisfied)
    O->>CR: reserve(step estimate, idem_key=step:attempt)
    O->>SP: execute with permission-filtered context + tools
    SP-->>O: tool call request
    O->>O: check tool ∈ agent allow-list ∩ user permissions; level?
    alt Level 1
      O->>O: run tool
    else Level 2
      O->>AP: create approval_request → step = awaiting_approval
    else Level 3
      O-->>DB: refuse; log restricted attempt
    end
    SP-->>O: output (validated against output_schema)
    O->>CR: commit(actual tokens × pricing rule); release remainder
    O->>DB: task_output, task_event(step_completed)
  end
  O->>EX: consolidate (with provenance links)
  O->>DB: final output, task completed
  API-->>U: SSE progress events throughout
```

**Hard controls**
- **Delegation depth is 1:** Executive → specialists. Specialists can't spawn agents.
- Per task: a step cap, a tool-call cap, wall-clock timeouts, and retries with exponential backoff (max 2).
- Any step that fails is marked `failed`, and the task can be resumed from its last good step.
- Uploaded document text is always passed inside a delimited data block, labelled as untrusted, and is never concatenated into system instructions (Part 15).

### 5.3 Approval levels (Part 6.4)

Approval levels are attached to **tools**, not agents. Examples:
- `email.send` = L2.
- `payment.execute` = L3, and no L3 tool has an executor at all: the platform can only *prepare* the action for a human to carry out outside the platform.
- An `approval_policy` can raise a level per organisation. It can never lower L3.
- Self-approval is blocked unless a policy explicitly allows it.

### 5.4 Credit engine (Part 13)

- `credit_transactions` is **append-only.** There are no UPDATE/DELETE grants on it.
- Entry types: `grant`, `purchase`, `reserve`, `commit`, `release`, `adjustment`, `expire`.
- `UNIQUE(org_id, idempotency_key)` makes retries no-ops, which prevents double charging.
- Cost formula, defined in `pricing_rules` and versioned:
  `credits = ceil((input_tokens × in_rate + output_tokens × out_rate) × model_multiplier + Σ tool_fees)`.
- The wallet balance is a materialised projection of the ledger, rebuilt nightly and checked against it.

---

## 6. Data architecture

### 6.1 Tenancy model

```mermaid
erDiagram
  organizations ||--o{ organization_members : has
  users ||--o{ organization_members : joins
  organization_members }o--|| roles : assigned
  roles ||--o{ role_permissions : grants
  permissions ||--o{ role_permissions : in
  organizations ||--o{ tasks : owns
  tasks ||--o{ task_steps : has
  task_steps ||--o{ task_dependencies : depends
  task_steps ||--o{ task_executions : attempts
  tasks ||--o{ approval_requests : may_raise
  approval_requests ||--o{ approval_decisions : decided_by
  organizations ||--|| credit_wallets : has
  credit_wallets ||--o{ credit_transactions : ledger
  organizations ||--o{ knowledge_documents : owns
  knowledge_documents ||--o{ document_chunks : split_into
  document_chunks ||--|| document_embeddings : vector
  organizations ||--o{ subscriptions : has
  subscription_plans ||--o{ subscriptions : instance_of
  agents ||--o{ agent_versions : versioned
  organizations ||--o{ audit_logs : scoped
```

**Rules applied to all ~60 tables from Part 8:**
- Every organisation-owned table has `org_id uuid not null`, an index that leads with `org_id`, and an RLS policy `USING (org_id = current_setting('app.current_org_id')::uuid)`.
- Standard columns: `id uuid` (v7), `created_at`, `updated_at`, plus `deleted_at` where soft deletion applies.
- Global tables (`subscription_plans`, `permissions`, `model_providers`, published `agents`) are read-only to tenants.
- Migrations: **Alembic is the single migration owner** *(D-07)*. Destructive migrations need a backup and approval (Part 1).
- Vectors: pgvector with HNSW indexes. Chunk retrieval always filters on `org_id` and on document permissions **before** ranking.

### 6.2 Request lifecycle (tenant enforcement)

1. Next.js sends `Authorization: Bearer <Supabase JWT>`. Org-scoped routes carry the org id in the path (`/v1/orgs/{org_id}/...`; D-23).
2. FastAPI verifies the JWT signature against the Supabase JWKS, then loads the membership of (`user`, path `org_id`). If none is found, it returns **404**, not 403, so the response doesn't reveal whether the organisation exists.
3. It resolves the member's permission set (cached in Redis, invalidated on role change) and checks the route's required permission.
4. It opens a transaction and runs `SET LOCAL app.current_org_id`, `SET LOCAL app.current_user_id`. RLS applies to every query.
5. Privileged cross-tenant access (platform staff) needs a recorded `support_access_grant` with a reason and expiry, and it's audited (Part 9).

---

## 7. Technology choices

| Concern | Choice | Notes / alternatives |
|---|---|---|
| Frontend | Next.js (App Router) + React + TypeScript + Tailwind + shadcn/ui + Lucide | As per spec. **One** Next.js app with route groups `(public)`, `(app)`, `(founder)`, `(admin)`, not four apps *(D-02)* |
| i18n | `next-intl`; Tailwind logical properties for RTL | Built in from Phase 1 so Arabic RTL isn't a retrofit |
| Forms / validation | react-hook-form + zod (web); Pydantic v2 (API) | Types generated from OpenAPI → `packages/api-client` |
| Backend | FastAPI, Pydantic v2, SQLAlchemy 2 (async), Alembic | As per spec |
| Background jobs | **Arq** (asyncio, Redis) *(D-08)* | Spec says "Celery or equivalent". Arq fits the async FastAPI codebase and is simpler. Celery remains a fallback |
| Database | PostgreSQL 16 + pgvector | As per spec |
| Auth | **Supabase Auth** *(D-05)* | Free tier; MFA, OAuth and magic links. The backend verifies JWTs; no supabase-js data access |
| Object storage | Supabase Storage (S3-compatible) | MinIO is an option if Supabase is rejected |
| Cache / queue / rate limit | Redis 7 | As per spec |
| LLM access | Thin in-house provider interface over the official SDKs *(D-10)* | Keeps token metering, retries and fakes under our control. No agent framework (LangChain/CrewAI) in the MVP |
| Embeddings | Provider-configurable; local `nomic-embed-text` via Ollama for dev | Embedding dimension fixed per knowledge base |
| Document parsing | pypdf / python-docx / openpyxl / csv; OCR deferred | Image OCR is Phase 7b |
| Payments | Stripe **test mode** only (Checkout, Billing Portal, webhooks) | Live keys need explicit approval |
| Automation | n8n **deferred to Phase 9+** *(D-11)* | Internal workflows use the orchestrator/worker; n8n is reserved for customer-specific automations |
| Monorepo tooling | pnpm workspaces (via corepack) + uv for Python | Turborepo optional later |
| Quality | Ruff, mypy, pytest; ESLint, Prettier, Vitest, Playwright; gitleaks pre-commit; GitHub Actions CI | — |
| Observability | Structured JSON logs + request IDs; Sentry (free tier) when deployed; OpenTelemetry later | — |
| Hosting (later) | Decided in Phase 11 *(D-13)* | Candidates: Vercel/Cloudflare for web; Fly/Render/Railway/Hetzner for API and worker; Supabase cloud for DB/Auth/Storage |

---

## 8. Proposed repository structure

Adapted from Part 20 for a modular monolith. Spec folders that would only hold one Python package become modules instead of separate services.

```text
c2c/                                  # repo root (see D-03 for location/name)
├── apps/
│   ├── web/                          # Next.js — one app, four route groups
│   │   ├── app/(public)/…            # website: home, advisory, ai, solutions, pricing, contact, book
│   │   ├── app/(app)/…               # client portal + Command Center
│   │   ├── app/(founder)/…           # founder dashboard (platform_owner only)
│   │   ├── app/(admin)/…             # admin dashboard (platform_admin)
│   │   ├── components/  lib/  messages/{en,hi,es,fr,ar}.json
│   │   └── tests/ (vitest, playwright)
│   └── api/                          # FastAPI modular monolith (+ worker entrypoint)
│       ├── c2c_api/
│       │   ├── core/                 # settings, db, rls, authn, authz, audit, idempotency, events
│       │   ├── modules/
│       │   │   ├── identity/ tenancy/ rbac/
│       │   │   ├── agents/ llm_providers/ orchestrator/ tasks/ approvals/
│       │   │   ├── knowledge/        # = spec "document-intelligence"
│       │   │   ├── billing/ credits/
│       │   │   ├── integrations/     # = spec "integration-service"
│       │   │   ├── notifications/    # = spec "notification-service"
│       │   │   ├── business_ops/ analytics/ admin/
│       │   ├── main.py  worker.py
│       ├── migrations/               # Alembic (sole migration owner)
│       └── tests/                    # unit, api, rls/cross-tenant, orchestrator
├── agents/                           # versioned agent definitions (yaml + prompt + schemas + evals)
│   ├── executive/ finance/ fpa/ business-analyst/ marketing/
│   └── sales/ operations/ communication/   # later releases
├── packages/
│   ├── ui/                           # shared shadcn-based components + design tokens
│   ├── api-client/                   # generated from OpenAPI
│   └── config/                       # eslint, tsconfig, tailwind preset
├── infrastructure/
│   ├── docker/                       # Dockerfiles
│   ├── supabase/                     # local Supabase config (auth/storage only)
│   └── deployment/                   # (Phase 11)
├── scripts/                          # dev bootstrap, seed (synthetic data only)
├── docs/                             # the 14 maintained documents (Part 24)
├── .env.example  docker-compose.yml  README.md  CHANGELOG.md
└── .github/workflows/ci.yml
```

---

## 9. Local development topology

```mermaid
flowchart LR
  subgraph Host["Windows host"]
    WEB["pnpm dev → Next.js :3000"]
    APIH["uv run uvicorn → FastAPI :8000"]
    WRK["uv run arq worker"]
    OLL["Ollama :11434 (optional, CPU)"]
  end
  subgraph DockerD["Docker Desktop (WSL2 backend, disk image on D:)"]
    SB["Supabase local: Postgres+pgvector :54322,<br/>Auth :54321, Storage, Studio"]
    RDS["Redis :6379"]
    SM["Stripe CLI (webhook forwarding, test mode)"]
  end
  WEB --> APIH --> SB & RDS
  WRK --> SB & RDS & OLL
  SM --> APIH
```

The API and web app run on the host for fast reloads, and stateful services run in Docker. A pure `docker compose up` option (all services containerised) will also be provided. Docker data and Ollama models go on `D:` *(D-03)*.

---

## 10. Security architecture checklist (Part 17 → design)

| Control | Design |
|---|---|
| HTTPS | Cloudflare TLS; HSTS |
| Encryption at rest | Managed Postgres/Storage encryption. Integration credentials are additionally envelope-encrypted with an app key from the secrets manager |
| AuthN / MFA | Supabase Auth; MFA required for platform roles and org owners |
| Tenant isolation | App checks + RLS + non-bypass DB role; automated cross-tenant test suite in CI |
| RBAC | Permission strings (`finance.records.read`); roles are permission bundles; policy hooks for "no self-approval" |
| Secrets | `.env` locally (git-ignored), host secrets manager in prod; gitleaks in pre-commit + CI |
| Audit | Append-only `audit_logs` for auth events, config changes, privileged access, approvals and credit adjustments |
| Rate limiting | Redis token bucket per IP / user / org; stricter on auth and AI endpoints |
| Input/output validation | Pydantic/zod at every boundary; LLM outputs validated against JSON schemas |
| File scanning | MIME sniffing + size limits + ClamAV container before indexing (Phase 7) |
| Webhooks | Signature verification (Stripe-Signature etc.), timestamp tolerance, `webhook_events` unique on provider event id (replay-safe) |
| AI tool restrictions | Allow-lists ∩ user permissions; approval levels; L3 has no executor |
| Backups / recovery | Managed PITR in prod; documented restore drill before the first paying customer |
| Privacy | Data-retention config per org; deletion propagates to chunks/embeddings; GDPR/UAE PDPL-aware design. **No compliance claims without an audit** |
