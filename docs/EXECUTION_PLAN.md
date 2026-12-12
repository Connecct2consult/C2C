# Connect2Consult (C2C) — Execution Plan

| | |
|---|---|
| **Document** | EXECUTION_PLAN.md |
| **Date** | 2026-12-12 |
| **Status** | **Approved by founder 2026-12-12** (sequencing per D-16). M0 is in progress |
| **Related** | `MASTER_BACKLOG.md` (items), `MASTER_ARCHITECTURE.md` (design), `DECISION_LOG.md` (choices) |

---

## 1. Sequencing principles

1. **Retire the biggest risk first.** The AI workforce engine is both the product and the hardest part, so a thin end-to-end slice is built straight after the foundation (D-16).
2. **No dashboards on fabricated data.** Each founder or admin metric is built when its data source exists.
3. **Each milestone is demoable and test-gated.** Following the Part 25 cycle, nothing is "done" until its tests pass and the docs are updated.
4. **External dependencies start early.** QuickBooks, Airwallex and Stripe accounts, plus brand assets, have lead times outside engineering. They're requested in M0 so they don't block later phases.

## 2. Dependency graph

```mermaid
flowchart LR
  M0["M0 Environment & repo<br/>(founder actions)"] --> M1["M1 Foundation<br/>(Phase 1)"]
  M1 --> M2["M2 AI walking skeleton<br/>(Phase 4a + 6a)"]
  M1 --> M3["M3 Public website<br/>(Phase 2)"]
  M2 --> M4["M4 Orchestration engine<br/>(Phase 4)"]
  M4 --> M5["M5 Five AI employees<br/>(Phase 5)"]
  M4 --> M6["M6 Command Center & approvals<br/>(Phase 6)"]
  M4 --> M7["M7 Knowledge & documents<br/>(Phase 7)"]
  M2 --> M8["M8 Billing & credits<br/>(Phase 8)"]
  M5 & M6 & M7 & M8 --> M9["M9 Dashboards complete<br/>(Phase 3)"]
  M3 --> M10
  M9 --> M10["M10 MVP release candidate<br/>(Part 23 checklist)"]
  M10 --> M11["M11 Integrations (Phase 9)"]
  M10 --> M12["M12 Advanced (Phase 10)"]
  M11 & M12 --> M13["M13 Production readiness (Phase 11)<br/>deploy needs approval"]
  BR["Brand assets (D-12)"] -.-> M3
  KEYS["Stripe test keys"] -.-> M8
  AIB["AI dev budget (D-09)"] -.-> M5
  QBO["QuickBooks/Airwallex dev access"] -.-> M11
```

M3 (website) and M8 (billing) can run in parallel with the M4–M7 chain.

## 3. Milestones and acceptance criteria

### M0 — Environment and repository (blocking; mostly founder actions)
- **Founder actions:**
  - Approve D-03 (location).
  - Install WSL2 (D-15) and reboot.
  - Start Docker Desktop and move its disk to `D:`.
  - Set git identity.
  - Create a private GitHub repo (D-04).
- **Engineering actions:**
  - `git init`.
  - `.gitignore` / `.gitattributes`.
  - Enable `corepack` (pnpm); install `uv`.
  - Optionally install Ollama with models on `D:`.
- **Acceptance:**
  - `docker run hello-world` succeeds.
  - `git status` is clean in the new repo.
  - `pnpm -v` and `uv --version` work.
  - These docs are committed (on the founder's go-ahead).

### M1 — Foundation (Phase 1)
- **Scope:**
  - Monorepo skeleton.
  - Next.js app shell with design tokens, light/dark mode and `next-intl`.
  - FastAPI app with core modules (config, db, authn, authz, audit, idempotency).
  - Supabase local stack and Redis via Compose.
  - Alembic migrations for identity, tenancy, RBAC and audit tables, with RLS.
  - Registration/login, organisation creation and invitations.
  - Seeded roles and permissions (the 9 roles in Part 9).
  - App navigation for each route group.
  - CI (lint, type-check, tests, gitleaks).
- **Acceptance (spec Phase 1, made testable):**
  1. `docker compose up` plus `pnpm dev` and `uv run` start everything locally from a fresh clone using the README alone.
  2. The API's `/health` reports DB and Redis connectivity.
  3. A user can register, verify, log in and log out, and MFA can be enabled.
  4. A user can create an organisation and invite a second user, who joins with a role.
  5. **Cross-tenant tests pass:** user A gets 404 on every org-scoped endpoint of org B, and a direct SQL query under org A's RLS context returns zero rows from org B.
  6. Permission checks are enforced, e.g. a Viewer can't invite.
  7. Auth events and role changes write `audit_logs`.
  8. CI is green.

### M2 — AI walking skeleton (Phase 4a + 6a)
- **Scope:**
  - Provider interface with Fake and Ollama (plus one paid provider if D-09 is approved).
  - Agent registry tables and seed.
  - Task, step and event tables.
  - Single-hop orchestration (Executive → one specialist).
  - SSE progress.
  - Credit ledger reserve/commit.
  - A minimal Command Center page.
- **Acceptance:**
  - A user submits a request and sees streamed progress.
  - The task, steps, outputs and credit transactions are persisted.
  - Re-running a failed step doesn't double-charge (tested).
  - An agent calling a tool outside its allow-list is blocked and logged (tested).

### M3 — Public website (Phase 2)
- **Scope:**
  - Home, About, Advisory, C2C AI, Business Solutions, Industries, Pricing (read from plans config), Insights (placeholder CMS approach), Contact, Book Consultation, Privacy, Terms.
  - SEO metadata, sitemap, responsive layouts.
- **Acceptance:**
  - All pages render on mobile, tablet and desktop.
  - Contact and booking forms validate and persist to `service_requests`, with a notification to staff.
  - Lighthouse score ≥ 90 for accessibility and SEO.
  - **Content and brand dependency:** copy and assets come from the founder; placeholder text is clearly marked.

### M4 — Orchestration engine (Phase 4)
- **Scope:**
  - Plan DAG with dependencies.
  - Parallel ready-steps.
  - Retries, timeouts and resume.
  - Delegation-depth guard.
  - Prompt versioning.
  - Memory/context policy.
  - Usage metering per model and token.
  - Execution logs.
- **Acceptance:** all of the Phase 4 criteria in the spec, plus:
  - recursive delegation is rejected (tested);
  - killing the worker mid-task leaves a resumable state (tested).

### M5 — Five AI employees (Phase 5)
- **Scope:** Executive, Finance, FP&A, Business Analyst and Marketing. Each gets its YAML definition, prompt, tools, I/O schemas and an eval suite of 10 or more cases.
- **Acceptance:**
  - Each agent passes its eval threshold on the approved provider.
  - Agents only read data the requesting user can read (tested).
  - Outputs are stored and inspectable.

### M6 — Command Center and approvals (Phase 6)
- **Scope:**
  - The three-panel UI from Part 7.
  - Conversation history and attachments.
  - Approval inbox: approve, reject, request changes.
  - Approval policies.
  - Notifications.
- **Acceptance:**
  - An L2 action waits for approval and runs only after approval.
  - An L3 action can't be executed by any path (tested).
  - Self-approval is blocked by default.
  - Decisions are audited.

### M7 — Knowledge and documents (Phase 7)
- **Scope:**
  - Upload with validation and scanning.
  - Extraction for PDF, DOCX, XLSX, CSV and TXT (image OCR later).
  - Chunking, embeddings and pgvector search.
  - Document permissions, versioning, delete and re-index.
- **Acceptance:**
  - Unauthorised users and agents can't retrieve restricted chunks (tested).
  - A deleted document stops appearing in search immediately (tested).
  - Generated outputs cite their source documents.

### M8 — Billing and credits (Phase 8)
- **Scope:**
  - Configurable plans (Platform $299 + $499 setup, Foundation $699, Enterprise custom, free 3–5 credits).
  - Entitlements.
  - Stripe Checkout and Billing Portal in test mode.
  - Webhooks.
  - Wallet, ledger, expiry and admin adjustments.
  - Pricing admin UI.
- **Acceptance:**
  - A test subscription purchase updates status through the webhook.
  - Replaying a webhook is a no-op (tested).
  - Credits are allocated on plan start and consumed per the pricing rules.
  - Billing history is visible.
  - Entitlements are enforced on the backend.

### M9 — Dashboards complete (Phase 3)
- **Scope:** Client overview, founder executive, financial, customer, sales, AI workforce and operations modules, and the admin modules (Parts 10–12).
- **Rule:** Every metric has a definition entry (formula + source table) in `docs/DATABASE_SCHEMA.md`.
- **Acceptance:**
  - Role restrictions are enforced.
  - CRUD works.
  - Metrics are computed from real records.
  - "Not connected" states appear where a source isn't integrated.

### M10 — MVP release candidate
- The Part 23 checklist (20 items) passes, and `PROJECT_STATUS.md` shows evidence for each.
- The security test suite passes (Part 18 critical integration tests).
- Integrations without credentials are labelled **pending**.

### M11–M13
- **M11:** Integrations (Phase 9): Discord, Email, Calendar, QuickBooks, Airwallex, ordered by API access and value.
- **M12:** Advanced (Phase 10): languages, RTL QA, voice, additional agents, mobile polish.
- **M13:** Production readiness (Phase 11): load, backup and restore drills, runbooks, hosting decision (D-13). **Deployment needs explicit approval.**

## 4. Estimated complexity

The estimates assume Claude Code does the implementation and the founder reviews at each milestone. They're in **focused engineering-weeks**. Calendar time depends on how quickly reviews and external inputs (keys, assets, content, API approvals) arrive, and usually comes out 1.5–2× longer. These are planning estimates, not commitments.

| Milestone | Size | Eng-weeks | Main complexity drivers |
|---|---|---|---|
| M0 Environment | S | 0.5 | Founder admin actions, reboot |
| M1 Foundation | L | 3–4 | RLS + auth integration correctness; 9-role permission model; CI |
| M2 AI skeleton | L | 2–3 | Streaming, ledger idempotency, provider abstraction |
| M3 Website | M | 1.5–2.5 | Content/brand dependency more than code |
| M4 Orchestration | XL | 3–4 | DAG execution, failure/resume semantics, limits |
| M5 Five agents | L | 3–4 | Prompt and tool design, eval suites, quality iteration (needs paid API) |
| M6 Command Center + approvals | L | 2–3 | Three-panel real-time UI, policy engine |
| M7 Knowledge | L | 2–3 | Parsing variety, permission-aware retrieval, deletion guarantees |
| M8 Billing + credits | L | 2–3 | Stripe webhooks, entitlement enforcement, pricing admin |
| M9 Dashboards | XL | 3–5 | Breadth (3 dashboards, ~30 views), metric definitions |
| **MVP subtotal (M0–M10)** | | **≈ 23–32** | Roughly 6–9 calendar months at a sustainable review cadence |
| M11 Integrations | XL | 4–8 | Third-party app approvals (QuickBooks, Airwallex) can take weeks |
| M12 Advanced | XL | 6–10 | Voice, 4 languages + RTL, more agents |
| M13 Production readiness | L | 3–4 | Load/restore testing, hosting, runbooks |

## 5. Definition of Done (every backlog item)
1. Code is merged by PR with CI green: lint, types, unit/API tests, and cross-tenant tests where relevant.
2. Permissions, input validation and audit are covered (Part 25 step 5).
3. The UI has loading, empty and error states, and no decorative non-functional controls.
4. Docs are updated: `PROJECT_STATUS.md`, `MASTER_BACKLOG.md`, `CHANGELOG.md`, plus the relevant spec doc.
5. Status is labelled honestly: Implemented / Tested / Simulated / Pending.

## 6. Risk register

| ID | Risk | Likelihood | Impact | Mitigation | Owner |
|---|---|---|---|---|---|
| R-01 | **Scope:** 12 modules, ~60 tables, 8 agents, 6 integrations exceed a single-founder review capacity | High | High | Milestone gating; vertical slices; MVP = M0–M10 only; defer n8n, voice and extra agents | Founder + Eng |
| R-02 | **Tenant data leakage** | Medium | Critical | App checks + RLS + non-bypass role; automated cross-tenant suite in CI from M1 | Eng |
| R-03 | **Prompt injection / unsafe tool use** through uploaded documents or user input | High | High | Tools gated in code; untrusted-data framing; L3 has no executor; injection eval cases | Eng |
| R-04 | **Local environment not ready** (no WSL, Docker engine stopped) | Certain (today) | High (blocks M1) | D-15 founder action in M0 | Founder |
| R-05 | **No GPU:** local models too weak or slow to evaluate agents | Certain | Medium | Fake provider for tests; capped paid budget for evals (D-09) | Founder |
| R-06 | **Single internal SSD** with Docker images, volumes and models competing for space; no backup disk | Medium | Medium | Docker disk and models on `D:`; prune policy; code pushed to GitHub; backups before real data | Eng |
| R-07 | **Project path has a space** and sits on `C:` (86 GB free) | High | Low–Medium | Move to `D:\AI-Lab\c2c` (D-03) | Founder |
| R-08 | **AI cost overrun** (dev and prod) | Medium | Medium | Per-org credit limits, per-call metering, budget alerts, model tiering | Eng |
| R-09 | **Credit double-charging / ledger drift** | Medium | High | Idempotency keys + unique constraint; append-only ledger; nightly reconciliation | Eng |
| R-10 | **Real client financial data** on the dev machine used by mistake in development or prompts | Medium | Critical | D-17 synthetic-only rule; `.gitignore` guards; never pass local client files to AI | Founder + Eng |
| R-11 | **Regulatory:** presenting advisory, tax, legal or formation services as licensed; finance advice liability | Medium | High | Partner-routed workflows; legal review of website copy and T&Cs; disclaimers | Founder |
| R-12 | **Third-party API access** (QuickBooks app review, Airwallex partner access) delays integrations | High | Medium | Apply for developer access in M0; integration framework works with the Stripe/Discord pattern first | Founder |
| R-13 | **Brand assets missing,** blocking a polished website | Certain (today) | Medium | Text wordmark placeholder (D-12); request assets in M0 | Founder |
| R-14 | **Spec/hardware mismatch** leads to wrong assumptions in future sessions | Medium | Low | Audit documents the actual machine; Part 19 should be updated by the founder | Founder |
| R-15 | **Vendor coupling** (Supabase) | Low | Medium | Standard JWT/JWKS + S3 API + plain Postgres; Alembic owns schema | Eng |
| R-16 | **Compliance claims** (GDPR/UAE PDPL) made without audit | Low | High | Docs state "designed for", never "certified"; privacy review before launch | Founder |

## 7. Immediate next steps (after approval)
1. The founder answers the decisions marked **Proposed / Needs input** in `DECISION_LOG.md`.
2. The founder completes the M0 actions (WSL2/Docker, git identity, repo location, GitHub repo).
3. Engineering starts **M1 only**, then reports back with test evidence before M2.
