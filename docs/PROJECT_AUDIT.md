# Connect2Consult (C2C) — Phase 0 Project Audit

| | |
|---|---|
| **Document** | PROJECT_AUDIT.md |
| **Phase** | 0 — Discovery and Technical Audit |
| **Date** | 2026-12-12 |
| **Author** | Claude Code (engineering lead) |
| **Governing spec** | `C2C_Master_Execution_Plan.md` v1.0 (12 Dec 2026), 1,815 lines, read in full |
| **Status** | Complete; decisions approved by founder 2026-12-12 (see `DECISION_LOG.md`) |

Every finding below comes from commands actually run on this machine on 2026-12-12. Anything I could not verify is marked **Unverified**.

---

## 1. Executive summary

1. **No Connect2Consult codebase exists on this machine.** No folder, git repository, code, schema, documentation or brand asset related to C2C was found. The founder chose `C:\Users\DELL\C2C AI` as the project folder; it was empty and not a git repository when inspected. **This is a greenfield project.** Nothing exists to reuse, migrate or preserve, apart from the master plan itself.
2. **The development machine differs a lot from the one Part 19 describes.** The spec describes an ASUS G614JV with an RTX 4060, WSL2 Ubuntu, Ollama with local models, a 2 TB external SSD and project storage under `E:\AI-Lab`. None of these is present. That changes the local-AI strategy (CPU-only) and the storage strategy (one internal SSD).
3. **The local environment is not yet able to run the target stack.** Node 24, Python 3.12, Git and the Docker CLI are installed. However, the **Docker engine is stopped and WSL is not installed**, so Docker Desktop cannot run containers yet. There is no Ollama, no PostgreSQL, no Redis, no `pnpm`/`uv`, and no GitHub CLI, and git has no user identity configured.
4. **Implemented: nothing. Simulated: nothing. Pending: everything in Parts 3–23.** This is stated plainly so it can't be misread later.

---

## 2. Repository discovery

### 2.1 Search performed

| Location searched | Method | Result |
|---|---|---|
| `E:\AI-Lab` (spec's stated location) | `ls /e/` | **The `E:` drive doesn't exist** |
| `C:\Users\DELL` (to depth 6, excluding AppData) | `find` for `*connect2consult*`, `c2c*`, `*connect*consult*`, `AI-Lab` | No match |
| `C:\Users\DELL` (to depth 6) | `find -name .git` | Only Claude Code plugin marketplaces under `~/.claude/plugins/marketplaces/` — not project repos |
| `D:\` (to depth 5) | `find` for the same names plus `.git` | No match. `D:` holds personal folders and unrelated digital products |
| `~\code`, `~\source`, `~\repos`, `~\projects` | `ls` | These folders don't exist |
| `~\Desktop`, `~\Documents`, `~\OneDrive` | `ls`, text grep for "connect2consult" | No C2C material. The only match anywhere is the master plan in `~\Downloads` |
| WSL home | `wsl -l -v` | **WSL is not installed** |
| Repos named in the brief (freellmapi, strix, claude-mem) | `find` to depth 6 on `C:\Users\DELL` and `D:\` | Not found in those locations. They don't matter for C2C and were not used |

### 2.2 Chosen project location

`C:\Users\DELL\C2C AI` — chosen by the founder through the folder picker on 2026-12-12.

| Check | Result |
|---|---|
| Contents | Empty (only `docs/` created by this audit) |
| Git | `fatal: not a git repository` |
| Drive | `C:` (internal SSD, 86 GB free of 200.7 GB) |
| Path | Contains a space (`C2C AI`) — see risk R-07 |

### 2.3 Git status and history

None exists. There's no repository, no commits, no remote and no branches. Git global config has **no `user.name`** set and no `init.defaultBranch`. Git can't record authorship until this is configured.

---

## 3. Existing code, APIs, schemas and documentation

| Area (Part 26 items 4–9) | Finding |
|---|---|
| Project structure | None (empty folder) |
| README / docs | None, apart from the master plan (`~\Downloads\C2C_Master_Execution_Plan.md`) |
| Frameworks and dependencies | None in the project. No `package.json`, `pyproject.toml` or lockfiles |
| Database configuration | None. No migrations, schema or connection config. No local PostgreSQL install (`psql` not found) |
| Frontend modules | None |
| Backend modules | None |
| AI integrations / model configs | None. No provider SDKs, prompts, agent definitions or model configs. No Ollama install (`%LOCALAPPDATA%\Programs\Ollama` and `~\.ollama` both absent) |
| Existing APIs | None |
| Tests / CI | None |
| Docker / infrastructure | No `Dockerfile` or `docker-compose.yml` |

### 3.1 Brand assets (Part 26 item 10)

**No approved C2C brand assets were found:** no logo, wordmark, colour palette, typography files or brand guide. Image files found on the machine are **not** C2C assets and must not be used as such:

- Two "InvoiceFlow" dashboard/landing mockups (generic AI-generated design references, another product name).
- Two growth/analytics emblem PNGs that belong to other brands or products.

Per Part 4.1 ("Do not invent a new logo that conflicts with approved brand assets"), the brand materials that are missing must be supplied or approved before Phase 2 polish (see Decision D-12):

- Primary logo (light mode).
- **White logo for dark mode** (spec requirement).
- Favicon/app icon.
- Brand colours (navy/charcoal/silver/blue are described but have no hex values).
- Typeface choice and licences.
- Tone-of-voice and any trademark guidance.

### 3.2 Sensitive data observed nearby (privacy note)

`~\Downloads`, `~\Desktop` and `~\Documents` contain many real client bookkeeping files: ledgers, bank categorisations, invoices and financial statements. These files were **not opened**; only their names were seen in directory listings. Rules to follow:

- They must never be copied into the repository, used as seed or test fixtures, or sent to any AI provider during development.
- Development data must be synthetic.
- This is recorded as risk R-10 and as an engineering rule in `DECISION_LOG.md` (D-17).

---

## 4. Local environment inventory

### 4.1 Hardware (spec vs actual)

| Attribute | Spec (Part 19) | **Actual (measured)** | Impact |
|---|---|---|---|
| Machine | ASUS G614JV-AS73 | **Dell Latitude 7420** | — |
| OS | Windows 11 Home | **Windows 11 Pro 10.0.26200** | Positive: Hyper-V is available as a Docker backend option |
| CPU | i7-13650HX (14C/20T) | **i7-1185G7 (4C/8T)** | Builds and containers will be noticeably slower; keep the local stack lean |
| GPU | RTX 4060 Laptop | **Intel Iris Xe (integrated, no CUDA)** | **Local LLM inference is CPU-only.** Only small quantised models are practical |
| RAM | 16 GB | **31.7 GB** | Positive: enough for Postgres, Redis, the Supabase local stack, API, web and a small Ollama model at once |
| Internal SSD | 512 GB | **512 GB KIOXIA NVMe**, split `C:` 200.7 GB (86 GB free) and `D:` 273 GB (264 GB free) | — |
| External SSD | 2 TB Lexar NM790 | **Not present** | The "keep Docker/models off the internal SSD" rule can't be met literally. Best substitute: put Docker data and models on `D:` (same physical disk, more free space) |
| Project storage | `E:\AI-Lab` | **No `E:` drive.** Project at `C:\Users\DELL\C2C AI` | See D-03 |
| WSL2 Ubuntu | Present | **Not installed** | Blocks Docker Desktop's default backend |

### 4.2 Software

| Tool | Version / state | Required for | Status |
|---|---|---|---|
| Git | 2.56.1.windows.2 | Everything | ✅ Installed; ⚠️ no `user.name`/email configured |
| Node.js | v24.10.0 | Next.js frontend | ✅ |
| npm | 11.6.1 | — | ✅ |
| pnpm | not found | Monorepo workspaces (proposed) | ❌ Can be enabled through `corepack` (ships with Node) |
| Python | 3.12.10 (python.org build) | FastAPI backend | ✅ |
| pip / pipx | 25.0.1 / 1.21.1 | — | ✅ (9 global packages, none project-related) |
| uv | not found | Python env and lock management (proposed) | ❌ |
| Docker CLI / Compose | 29.10.1 / v5.8.1 | Local Postgres, Redis, Supabase | ✅ installed; ❌ **engine not running** (`com.docker.service` Stopped, Manual) |
| WSL | **Not installed** (`wsl -l -v`: "not installed"); `LxssManager`/`WslService` services absent | Docker Desktop WSL2 backend | ❌ Needs `wsl --install` (admin) and a reboot |
| Windows features (WSL, VirtualMachinePlatform, Hyper-V) | **Unverified** — querying needs elevation | — | The hypervisor reports present; firmware virtualisation reads as disabled. **Update (2026-12-12):** the original reading was right — virtualization is on (Windows security runs on it). WSL2 failed because newly enabled Windows features were waiting for a full restart (none since 2026-11-15). See ENVIRONMENT_SETUP §3.1 |
| Ollama | not installed | Local AI dev (Part 5.4, rule 9) | ❌ |
| PostgreSQL / Redis | not installed natively | DB / queue | ❌ Plan is to run both in Docker |
| GitHub CLI (`gh`) | not found | Repo creation, PRs | ❌ Optional |
| VS Code | Installer present in Downloads; `code` not on PATH | Editor | Optional |
| Claude Code | 2.1.346 | Engineering | ✅ |
| Smart App Control | **On (enforce)** — found in Phase 1 | — | Blocks unsigned native binaries; see ENVIRONMENT_SETUP §3.2 and D-22 |

### 4.3 What the environment means for the plan

- **Phase 1 is blocked on environment setup** until Docker can run containers. The founder needs to do one of these (each needs admin rights, and WSL needs a reboot):
  - **Option A (recommended):** run `wsl --install --no-distribution`, reboot, start Docker Desktop with the WSL2 backend, and move Docker's disk image to `D:`.
  - **Option B:** enable Hyper-V and use Docker Desktop's Hyper-V backend.
- **Local AI is constrained.** CPU-only Ollama on 4 cores runs roughly 3–8B quantised models slowly. That's fine for smoke tests, embeddings (e.g. `nomic-embed-text`) and offline development, but not for judging agent quality. **Agent-quality evaluation will need a paid API budget approved by the founder** (D-09). Automated tests will use a deterministic fake provider, clearly labelled as simulated.

---

## 5. Comparison with the master specification

Legend: **Implemented** = working and tested · **Simulated** = exists but backed by fake or demo data · **Pending** = not started.

| Spec part | Requirement | Existing | Status |
|---|---|---|---|
| 3 | Unified ecosystem, 12 modules | Nothing | Pending |
| 4 | Design system and brand | No assets, no design tokens | Pending — brand inputs required |
| 5 | Next.js/FastAPI/Postgres/pgvector/Redis stack | Runtimes only (Node, Python) | Pending |
| 6 | AI workforce engine, agent registry, orchestration, approvals | Nothing | Pending |
| 7 | AI Command Center | Nothing | Pending |
| 8 | ~60-table normalised schema, RLS | Nothing | Pending |
| 9 | RBAC, 9 roles, permission-based | Nothing | Pending |
| 10–12 | Client / founder / admin dashboards | Nothing | Pending |
| 13, 22 | Plans, credit engine, Stripe test mode | Nothing | Pending — Stripe test keys required |
| 14 | Integrations framework + 6 integrations | Nothing | Pending — external credentials required for each |
| 15 | Document intelligence, RAG | Nothing | Pending |
| 16 | i18n (EN, HI, ES, FR, AR + RTL) | Nothing | Pending |
| 17 | 18 mandatory security controls | Nothing | Pending |
| 18 | Test strategy incl. cross-tenant tests | Nothing | Pending |
| 19 | Dev environment & infra rules | Partially available (see §4) | Partially met — WSL/Docker/Ollama missing; storage rule only partly achievable |
| 20 | Monorepo structure | Empty folder | Pending |
| 24 | 14 maintained documents | 6 Phase 0 docs created by this audit | In progress |

**Reusable components: none.** Reuse in this project will come from well-chosen open-source building blocks (see `MASTER_ARCHITECTURE.md` §7), not from existing C2C code.

---

## 6. Security and architecture weaknesses

With no code there are no code-level vulnerabilities to report. The weaknesses are environmental and procedural, and they'll become code risks unless they're addressed in Phase 1:

| # | Weakness | Severity | Recommendation |
|---|---|---|---|
| S-1 | No version control. Work can be lost and there's no audit trail of changes | High | `git init`, configure identity, create a **private** GitHub repo (D-04) |
| S-2 | No secret-management convention exists yet | High | `.env` git-ignored from the first commit; `.env.example` only; pre-commit secret scanning (gitleaks) |
| S-3 | Real client financial data sits in the user profile next to the dev folder | High | Never used as fixtures; synthetic data generator in Phase 1; `.gitignore` excludes `*.xlsx`/`*.csv` data outside `tests/fixtures/` |
| S-4 | Single internal disk, no external backup target observed | Medium | Push to GitHub (code); database backups defined before any real customer data (Phase 11, earlier if pilots start) |
| S-5 | Spec mixes Supabase Auth with a separate FastAPI backend. If the frontend talks to Supabase directly, tenant enforcement splits across two places | High (design) | Frontend uses Supabase **only for auth**; all data access goes through FastAPI, plus RLS as defence in depth (D-06) |
| S-6 | Agent tool execution and prompt injection through uploaded documents (Part 15) | High (design) | Tool permissions enforced in code outside the LLM; documents passed as data and never as instructions; Level 2/3 actions gated by the approval service (MASTER_ARCHITECTURE §5) |
| S-7 | Credit double-charging on retries (Part 13) | Medium (design) | Reserve→commit ledger with an idempotency key per execution attempt and a unique DB constraint |
| S-8 | Regulated services (tax, legal, payroll disbursement, company formation) | High (business) | Workflows route to licensed partners; UI copy must not imply C2C holds licences it doesn't (Part 2.2) |

---

## 7. Phase 0 deliverables map (Part 21)

| Deliverable | Where |
|---|---|
| 1. Repository audit | This document §2–3 |
| 2. Current architecture diagram | `MASTER_ARCHITECTURE.md` §1 (current state: environment only) |
| 3. Technology inventory | This document §4 |
| 4. Risk register | `EXECUTION_PLAN.md` §6 |
| 5. Recommended architecture | `MASTER_ARCHITECTURE.md` |
| 6. Implementation backlog | `MASTER_BACKLOG.md` |
| 7. Estimated complexity | `EXECUTION_PLAN.md` §4 |
| 8. Proposed milestones | `EXECUTION_PLAN.md` §3 |

No files outside `docs/` were created or changed. Nothing was installed, deployed, purchased or committed.
