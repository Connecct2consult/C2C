# API Documentation

| | |
|---|---|
| **Document** | API_DOCUMENTATION.md (Part 24, backlog E10-3) |
| **Updated** | 2026-12-24 |
| **Source of truth** | [`apps/web/openapi.json`](../apps/web/openapi.json), generated from the code. CI fails when it and the code disagree, so the field-by-field detail lives there, not here |

The C2C API is a FastAPI service (`apps/api`). Browsers never call it directly: the Next.js server
calls it on the person's behalf with their sign-in token (DECISION_LOG D-06). Interactive docs are
at `/docs` on every environment except production.

---

## 1. Conventions

**Base path.** Everything except the health checks is under `/v1`.

**Sign-in.** Every `/v1` route except the public website routes needs
`Authorization: Bearer <Supabase access token>`. The API checks the token's signature
(`core/security.py`), then:

1. **Two-factor sign-in.** A person who has switched it on must have passed it in this session
   (`aal2`), or the answer is `403 mfa_required`. High-risk actions (deleting an organisation, every
   C2C staff tool) need it even if the person never set it up.
2. **Signed-out sessions.** If the token's session has been signed out (sign-out, or a password
   change from another browser), the answer is `401`, even before the token expires (migration 0027).
3. **Rate limit.** 300 requests a minute per person across the API, plus tighter limits on some
   actions (section 4).

**Organisations (tenancy).** Company data sits under `/v1/orgs/{org_id}/…`. The API never trusts the
id from the client: it must match an active membership of the signed-in person, and the database's
Row Level Security checks it again on every query. Someone who is not a member gets `404`, so the
organisation's existence is not disclosed. Permissions come from the member's role
(`core/permissions.py`); a missing one gives `403` naming it.

**C2C staff routes** (`/v1/platform/…`) need a platform role (`platform_owner`, `platform_admin`, …)
holding the named `platform.*` permission, plus two-factor sign-in. Staff see company metadata, not
company content, unless the company has granted time-limited support access (`/support/grants`).

**Errors.** Always JSON:

```json
{ "error": { "code": "not_found", "message": "Not found", "request_id": "3f2c…" } }
```

| Status | `code` | When |
|---|---|---|
| 400 | `bad_request` (or a more specific code) | The request makes no sense for this record |
| 401 | `unauthorized` | No token, a bad or expired one, or a signed-out session. Sent with `WWW-Authenticate: Bearer` |
| 402 | `credits_insufficient` | The company has too few AI credits for the task |
| 403 | `forbidden`, `mfa_required` | Missing permission, or two-factor sign-in needed |
| 404 | `not_found` | Does not exist, or not open to this person |
| 409 | `conflict` | Duplicate, or the record changed state meanwhile |
| 422 | `validation_error` | Fields failed validation; `details` lists `loc`, `msg`, `type` per field |
| 429 | `rate_limited` | Too many requests; `Retry-After` gives the seconds to wait |

**Request ids.** Send `x-request-id` (8–64 of `A–Z a–z 0–9 . _ -`) or the API makes one. It comes
back in the `x-request-id` header and in every error, and is stored in the audit log and logs.

**Lists.** Long lists take `limit` (usually 1–200, default 50) and, where needed, `offset`.

**AI credits.** Giving the AI a task sets credits aside first (`402` if the company has too few);
the cost is settled when the task ends (`GET /v1/orgs/{org_id}/credits`, `/usage`).

## 2. Routes by area

Request and response shapes: `openapi.json` or `/docs`.

| Area (tag) | Routes | What it covers |
|---|---|---|
| health | `GET /health`, `GET /health/ready` | Process up; database and Redis reachable. No sign-in |
| identity | `GET /v1/me`; `/v1/me/mfa/recovery-codes` (count, create, delete); `POST /v1/me/mfa/recover` | Who am I (memberships, staff role and permissions); recovery codes for a lost phone |
| organizations | `/v1/orgs` (list, create); `/v1/orgs/{org_id}` (get, edit, delete); members (list, change role, remove); invitations (create, cancel); `POST /v1/invitations/accept` | Companies, their people and invitations |
| business | `/clients`, `/projects`, `/deliverables`, `/service-requests` (list, create, get, edit, delete each); `/business/summary`, `/business/dashboard` | A company's own records and its overview figures |
| tasks | `/tasks` (list, create, get, retry); `/tasks/{task_id}/stream` (Server-Sent Events: `progress`, then `done`); `/tasks/{task_id}/export` (`pdf`, `docx`, `xlsx`); `/agents`; `/ai/notes`; `/credits`; `/usage`; `/plan` (the company's plan or null, `billing.read`) | Work given to the AI employees (AI_AGENT_SPECIFICATIONS.md), their answers and costs. A task's `sources` are the company files its answer came from, with `cited` when the answer names them; files the person may no longer see are left out. Creating a task takes `attachment_ids` (up to 5 company files, each once, that the person may see and whose text C2C could read: otherwise 404 `attachment_not_found` or 409 `attachment_no_text`, and no task is made); a task shows its `attachments` (`document_id`, `name`, `kind`) while the person may see them, and `attachments_cut` when the AI team was given only part of their text |
| team | `/team` (list), `/team/{key}` (`PATCH`: `name`, `face`; `null` = the default; `settings.manage`) | The company's AI employees with their names, job titles, faces, whether they are ready, how many requests each finished in the last 7 days, and whether the newest work is for a colleague (`working`, `next` or `done`, and when it was asked; nothing else, because requests are private). `/agents`, tasks, approvals, notifications and downloads show the same names. The AI is never given them: "Prepared by Finance AI" is stored as written and becomes "Prepared by David (Finance AI)" when shown |
| approvals | `/approvals` (list, get, decide); `/approvals/policies` (list, set per action type) | Actions that wait for a person's yes before they happen |
| reports | `/reports` (list, create, get, delete) | Saved reports |
| files | `/files` (list, add, get with its text and versions, change, delete), `/files/{id}/content` (GET download, PUT a new version) | Company files. The file is the request body, its name in `X-File-Name` (percent-encoded). A new version keeps the name, folder and access and must be the same type. Types: PDF, DOCX, XLSX, CSV, TXT, PNG and JPG (also named .jpeg); the text in pictures (PNG at most 20 million pixels, JPG 40 million) and in scanned PDF pages (at most 10 a file) is read by text recognition, in English; `text_cut` is true when some of a file's text could not be read or kept. `knowledge.read` to see, `knowledge.manage` to change |
| finance | `/finance/records` (list with `start`, `end`, `kind`, `currency`, `category`, `client_id`, `project_id`, `q`, `limit`, `offset`; add), `/finance/records/{id}` (get, change, delete), `/finance/summary` (`start`, `end`; default the last 12 months, at most 3 years: totals, months and categories, one line per currency) | A company's own income and expenses. Reading needs `finance.records.read`, changes `finance.records.write` (403 otherwise). Amounts are decimal strings with two decimals. Errors: `invalid_client_id`, `invalid_project_id`, `invalid_dates` (400), 404 for a record of another company |
| knowledge | `/knowledge/search?q=` | Pieces of the company's files that answer a question, each with its file and place (page, sheet), among the files this person may see. Ranked by meaning and by words; `pending` counts pieces not yet ready for search by meaning. 60 an hour per person; no plan feature needed (like listing files). `knowledge.read` |
| support | `/v1/orgs/{org_id}/support` and grants (create, end); `/v1/platform/support/orgs` | A company lets C2C staff in for a limited time, with a reason |
| notifications | `/v1/me/notifications` (list, unread count, mark read, mark all read); `/v1/me/notification-preferences` | In-app notifications |
| search | `GET /v1/search` | Search across the person's own companies |
| metrics | `GET /v1/metrics` | Figures for the signed-in person's dashboard |
| platform | `/v1/platform/overview`, `/orgs`, `/orgs/{org_id}/credits`, `/plans` (list, `PUT /plans/{key}`), `/orgs/{org_id}/plan` (start) and `/plan/end`, `/audit`, `/enquiries`, `/agents` (versions, activate), `/ai/runs` | C2C staff tools. The overview adds AI requests (last and previous 30 days, success rate, credits per completed request) and approvals waiting across companies for staff holding `platform.audit.read` |
| sales | `/v1/platform/sales/leads` (create, read, edit, delete; activities), `/summary`, `/staff`, `/from-enquiry/{enquiry_id}` | C2C's own sales pipeline |
| admin | `/v1/platform/admin/health`, `/users`, `/switches`, `/jobs` | System health, user list, which switches are on (read only, never a key) and the AI request queue (ids, company, status, times, failure kind; never client text) for staff |
| website | `POST /v1/public/enquiries` | The public contact form. No sign-in |

One route is left out of `openapi.json` on purpose: `POST /v1/public/cal-webhook`, called by the
booking calendar and checked with `CAL_WEBHOOK_SECRET` (INTEGRATIONS.md).

## 3. Who can call what

| Caller | How | Can reach |
|---|---|---|
| Visitor (no account) | Website form | `POST /v1/public/enquiries` only |
| Signed-in person | Web app, with their token | `/v1/me…`, `/v1/search`, `/v1/metrics`, and `/v1/orgs/{org_id}/…` for companies they belong to, as far as their role allows |
| C2C staff | Web app, with two-factor sign-in | `/v1/platform/…` as far as their platform role allows; company content only with a support grant |
| Booking calendar | Webhook with a shared secret | `POST /v1/public/cal-webhook` |

## 4. Rate limits

Counted per signed-in person, never per IP (every request comes through the web server), in Redis
(`core/ratelimit.py`). If Redis is down, requests are allowed and a warning is logged; `/health/ready`
shows it.

| Limit | Allowance |
|---|---|
| Any signed-in `/v1` request | 300 a minute |
| Create an organisation | 10 an hour |
| Create invitations | 30 an hour |
| Accept an invitation | 10 per 10 minutes |
| Recover with a recovery code | 5 per 15 minutes |
| Create recovery codes | 10 an hour |
| Give the AI a task | 20 an hour, within the shared daily AI allowance (AI_AGENT_SPECIFICATIONS.md) |
| Add a file | 60 an hour |
| Website enquiry (public) | 30 an hour per sending address |

## 5. Changing the API

1. Change the route and its Pydantic models in `apps/api/src/c2c_api/modules/<area>/`.
2. Regenerate the contract and the web app's types:
   `uv run python scripts/export_openapi.py ../web/openapi.json` (in `apps/api`), then
   `pnpm --filter web api:types`. CI checks both.
3. Add tests in `apps/api/tests/` (tenancy and permission tests for anything under `/v1/orgs`).
4. Update section 2 when a new area or a new kind of caller appears.
