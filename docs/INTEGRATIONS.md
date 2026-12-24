# Integrations

| | |
|---|---|
| **Document** | INTEGRATIONS.md (Part 24, backlog E10-3) |
| **Updated** | 2026-12-24 |
| **Status** | Lists every outside service the code talks to today, what it receives, and the planned ones that are not built |

Rule for every integration: keys live only in environment variables (never in this public
repository), a missing key switches the integration off instead of breaking the app, and no client
data goes to a service that is not cleared for it (DECISION_LOG D-09, D-17).

---

## 1. Connected today

| Service | Used for | Code | Settings | What it receives |
|---|---|---|---|---|
| **Supabase Auth** | Sign-in, sign-up, two-factor codes, sessions | Web: `src/lib/supabase/`; API: `core/security.py` checks its tokens | `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` (public), `SUPABASE_URL` | Email, password (Supabase stores only a hash), two-factor factors |
| **Supabase Admin** | Removing a lost phone's two-factor factor (a person's own recovery code, or staff with `c2c_api.cli reset-mfa`) | `core/supabase_admin.py`, `modules/identity/mfa.py`, `cli.py` | `SUPABASE_SECRET_KEY` (secret) | User ids |
| **Supabase Postgres** | All application data, with Row Level Security | `core/db.py`, `migrations/` | `DATABASE_URL` (as `c2c_api`), `MIGRATION_DATABASE_URL` (owner, never on a server) | Everything the app stores |
| **Supabase email** | Sign-up confirmation, password reset | Supabase project settings | Supabase dashboard | Recipient email. **Built-in mailer reaches only the founder's Supabase team** (SOFT_LAUNCH B1) |
| **Cloudflare Workers AI** | The AI employees' model calls | `ai/gateway.py`, `ai/providers.py` | `AI_PROVIDER=cloudflare`, `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_AI_TOKEN` (secret) | Prompts with client data. Cleared for it: Cloudflare does not train on or keep prompts (D-09). Free plan, about 35–40 requests a day in all |
| **AI backups: NVIDIA, Cerebras, Groq** | Answers when Cloudflare's free allowance runs out, **only for companies marked as made-up data** (`c2c.ai_test_organizations`) | `ai/gateway.py` `build_backups` | `NVIDIA_API_KEY`, `CEREBRAS_API_KEY`, `GROQ_API_KEY` (each optional) | Made-up data only: `allowed_for_client_data=False`, so a real company's request never reaches them |
| **Cal (booking calendar)** | "Book a consultation" page; each booking is stored as a website enquiry | Web: `src/lib/site/booking.ts`; API: `modules/website/cal.py`, `POST /v1/public/cal-webhook` | `CAL_BOOKING_URL` (public link), `CAL_WEBHOOK_SECRET` (secret; without it the webhook is off) | Booker's name, email, time and notes. Every delivery's HMAC-SHA256 signature (`X-Cal-Signature-256`) is checked; body capped at 64 KB; only `BOOKING_CREATED` is stored |
| **Web3Forms** | The contact form on the **GitHub Pages website only** (no server there); it emails the founder | `src/lib/site/enquiry-static.ts` | `NEXT_PUBLIC_WEB3FORMS_KEY` (public by design: it can only send to the founder's inbox) | What the visitor typed into the form |
| **Sentry** | Error reports and the uptime check | API: `main.py` `_init_sentry`; web: `src/lib/error-report.ts`, `src/instrumentation.ts`, `/app/client-error` | `SENTRY_DSN` (send-only key) | Error type, message, stack and route only: no personal data, cookies, query strings, request bodies, SQL values, AI prompts or local variables. The browser never talks to Sentry directly |
| **Redis (Render Key Value)** | Rate limits; the day's AI usage count shared by all API instances | `core/ratelimit.py`, `ai/gateway.py` `RedisUsageCounter` | `REDIS_URL` | Counters keyed by user id, and a daily total. If it is down, requests are allowed, Cloudflare's own limit still applies, and `/health/ready` says so |
| **GitHub** | Code, CI, images, nightly backup, keep-awake check, public website | `.github/workflows/` | Repository variables and secrets (DEPLOYMENT.md) | Code; encrypted backups (only the founder's private key opens them) |
| **Render** | Runs the web app, API and Redis on the test link | `render.yaml` | Render dashboard | Everything the services handle |

The full list of settings with made-up values is in `.env.example` and `apps/web/.env.example`.

## 2. Adding an integration

1. Read the service's terms on training, storage and location. Write the decision in
   DECISION_LOG.md and whether it may see client data.
2. Put the key in an environment variable read by `core/config.py` (as `SecretStr`) or, for the web
   app, a server-only variable. Never `NEXT_PUBLIC_*` unless the key is public by design.
3. Make the app work without the key (the integration simply switches off) and say so in the log.
4. Check every incoming call (signature or shared secret, size cap, only the events we use) and
   store only the fields we need.
5. Add tests with made-up data and add a row to section 1.

## 3. Planned, not built

| Service | Planned for | Status |
|---|---|---|
| Email service (Resend proposed) | Sign-up and reset emails, invitations, notifications (E3-3, D-33) | **Needed before the first real client** (SOFT_LAUNCH B1). Founder to choose; needs a domain (B2) |
| Stripe | Subscription billing | Not started. Pilot billing is done by hand (SOFT_LAUNCH A9) |
| QuickBooks (Intuit) | Accounting data for the Finance AI employee | Waiting for developer access (backlog E0-8) |
| Airwallex | Payments and cross-border accounts | Waiting for sandbox access (backlog E0-8) |
| Oracle Cloud | A server for the ClamAV virus scanner (`CLAMAV_HOST`), which opens file upload to real clients | Waiting for the account (PROJECT_STATUS, E7-1). The scanner itself was tested on the laptop on 2026-12-24 |
