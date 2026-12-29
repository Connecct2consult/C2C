# Soft launch checklist (pilot with a few real clients)

| | |
|---|---|
| **Started** | 2026-12-22 |
| **Goal** | Let a small number of real clients use C2C safely, before the full launch (EXECUTION_PLAN M10 and M13) |
| **Sources** | PROJECT_STATUS, MASTER_BACKLOG (E3, E10, E13-1), DECISION_LOG (D-09, D-13, D-17, D-28), EXECUTION_PLAN (M10), CLOUD_PLATFORM_PLAN, and the governing spec (Parts 18 and 23) |

**Owners.** *Founder* decides, pays, signs and creates accounts. *Engineer* builds, tests and writes things down.
Nothing that costs money, creates an account or touches real client data happens without the founder's yes.

**Status key.** ✅ done · 🟡 in progress · ⬜ not started · ⛔ blocked on a founder decision

## A. Must be done before the first real client signs in

| # | Item | Status | Owner | Done means |
|---|---|---|---|---|
| A1 | **Legal review of the privacy and terms pages** (E3-4) | 🟡 Founder answered "Approve" on 2026-12-27; **still open**: not yet confirmed that the legal team signed off, or on which text (D-37) | Founder (engineer applies the edits) | The legal team signs off on both pages. The privacy page's AI section names **Cloudflare, Inc.** (Workers AI) as the AI provider and says prompts are not used for training (D-09). The approved wording is live on the website |
| A2 | **Legal company name, address and contact details** on the website | 🟡 Details given 2026-12-27 (D-37): Connect2Consult LLC, Albuquerque Plaza, Office 806, 201 Third Street NW, Albuquerque, NM 87102, United States. No phone, by decision. Name and address are on the public website since 2026-12-27; the email (Hi@connect2consult.ai) is held until the domain receives mail (its DNS did not resolve on 2026-12-27) | Founder gives them, engineer adds them | The legal entity name, registered address, contact email and phone appear in the footer, Contact page, privacy page and terms page, and match each other |
| A3 | **Backups with a tested restore** (E13-1; Supabase free plan has no backups, D-28) | 🟡 Built and drilled locally 2026-12-22 (35 tables, 990 rows, all matched). The nightly runs of 23 and 24 December copied nothing (secrets were missing, the job still showed green); it now fails instead. Key made and secrets added 2026-12-24; first full online backup the same day (run 11: 37 tables, 273 rows, 1 company file, 4 credit balances, all checked). The founder reports both remaining steps done (2026-12-27: key kept off the laptop, one drill opening an online backup with it), but the drill log has no such drill. **Left:** its date and backup name in the log, or do it once. See [runbooks/BACKUP_AND_RESTORE.md](runbooks/BACKUP_AND_RESTORE.md) | Engineer built it; founder makes the key and adds the secrets | A scheduled job takes a daily backup of the database, kept privately and encrypted, never in the public repo. A restore into a scratch database has been done once, row counts checked, and the steps written in a runbook with the time it took |
| A4 | **The 8 Part 18 critical security tests** (E10-1) | 🟡 5 of 8 pass, 1 partly, 2 wait for their feature; the sign-out gap is fixed (section C); #2 (restricted financial information) passes on branch `finance-records` since 2026-12-27, not merged yet | Engineer | Each of the 8 scenarios has a named automated test that runs in CI and passes. Scenarios for features that don't exist yet (Stripe, documents) are marked "pending with the feature", not passed |
| A5 | **Real-client AI rules checked** (D-09) | 🟡 **Before the first real client: set `AI_BACKUPS_FOR_ALL` to `false` on Render** (on since 2026-12-25, founder: no real clients yet). Otherwise checked 2026-12-24. Code: the one AI call site passes `client_data` from the made-up-data list, client data is the default, and every backup is marked not cleared for client data. Test: `test_ai_backups_db.py` (a real company never reaches the backup; a listed one does). Test link: every AI answer so far came from Cloudflare; no backup has ever answered. The pilot runbook (section 1) has the check to run for each pilot company | Engineer | Pilot companies are **not** in `c2c.ai_test_organizations`, so their AI requests go only to Cloudflare and never to the NVIDIA, Groq or other test backups. Checked on the test link with one made-up company of each kind |
| A6 | **Real-client AI capacity on Cloudflare's free plan only** (founder decided: no paid plan) | 🟡 Measured 2026-12-24: one AI request takes about 260 neurons (3 calls of the large model), so the free 10,000 a day gives **about 35–40 requests a day for all companies together**, or about 25 on days the AI test runs use the same Cloudflare account. The "used up, try again tomorrow" message is shown, not an error (tested). Draft note for the founder to approve: *"During the pilot, C2C AI runs on a free plan with a shared daily limit of about 35 requests for all pilot companies. If it is used up, the app says so and the AI is available again from 00:00 UTC each day."* | Founder decides wording, engineer measures | We know roughly how many AI requests a day the free 10,000-neuron allowance gives (measured: about 35–40 requests, shared by all clients). Pilot clients are told the daily limit, and the "allowance used up, try again tomorrow" message is shown, not an error |
| A7 | **Free-hosting limits understood and handled** | 🟡 Daily keep-awake ping added (`.github/workflows/keepalive.yml`); it calls the API's readiness check, which touches the database, and fails (GitHub emails the owner) if the API or database is down. Render is not kept awake all day: its 750 free hours a month would not cover two services | Engineer (founder accepts the limits) | Render sleeps after 15 minutes: first visit after a quiet spell is slow but works, and the app shows a "waking up" state. Supabase pauses after 7 days without use: a free scheduled ping keeps it awake, and the runbook says how to un-pause. Pilot clients are told about the slow first load |
| A8 | **Error alerts and uptime** | ✅ Sentry projects `c2c-api` and `c2c-web` created 2026-12-22 (founder's OK), each with Sentry's default alert that emails the team about new high-priority issues. API: sentry-sdk, on when `SENTRY_DSN` is set. Web: server errors (pages, actions, route handlers) through Next's `onRequestError` (`src/lib/error-report.ts`). Neither sends personal data, cookies, query strings, request bodies, SQL values, AI prompts or local variables. A deliberate test error reached each project (C2C-API-1, C2C-WEB-1). Uptime: a Sentry check calls the API's readiness check (API + database) every hour, with a 60-second limit so a waking Render service is not counted as down; it alerts after 2 failures. The founder confirmed the alert emails arrive. Live on the test link since 2026-12-22 17:12 UTC (both servers); the live API's traces arrive in Sentry. Browser errors in the signed-in app (added 2026-12-24): an error page for `/app` and a listener for uncaught errors post a short report (type, message, stack, path without query string) to our own `/app/client-error`, which checks the session, caps size and rate, and forwards it with the server's `SENTRY_DSN`. No CSP change, no build variable, and Sentry never sees the visitor's IP address. On 2026-12-24 16:19 UTC a test report sent from a signed-in page on the test link arrived in `c2c-web` as C2C-WEB-2 | Engineer | Sentry sends the founder an email for new errors in the web app and the API, tested with one deliberate error. An uptime check (UptimeRobot free, or Sentry's own) pings the web and API and alerts within about 5 minutes |
| A9 | **Billing by hand until Phase 8** | ✅ Decided 2026-12-27: the pilot is free (D-37) | Founder | The founder invoices pilot clients outside the app (or pilots are free). The pricing page and app don't promise online payment. Credits are added by staff in the app |
| A10 | **Real-data rule changed on purpose** (D-17 says made-up data only) | ⛔ **Open**: the founder wants to discuss which clients and data first (2026-12-27) | Founder | A new decision in DECISION_LOG says which clients, which data, which environment, and that the test link's made-up data stays separate from real data |
| A11 | **Where the pilot runs** (D-13: deploy needs approval) | 🟡 Founder approved a separate free setup on 2026-12-27 (D-37). Creating each new project or service is still confirmed with the founder at the time. Plan with limits, steps and open decisions: [PILOT_SETUP_PLAN.md](PILOT_SETUP_PLAN.md); nothing created yet | Founder decides, engineer sets up | Either a separate "pilot" Supabase project and Render services (free plans, no test data mixed in), or a written choice to reuse the test ones after a clean-out. Secrets set in the hosting dashboards, never in git |

## B. Should be done for the pilot (can follow in the first weeks)

| # | Item | Status | Owner | Done means |
|---|---|---|---|---|
| B1 | **Email service** for enquiry and notification emails (E3-3, D-33; Resend proposed, not chosen) | ⛔ Founder to choose. **Needed before the first real client** (found 2026-12-24): Supabase's built-in mailer only sends to the founder's Supabase team, so pilot clients get no sign-up confirmation or password-reset email. Stopgap in the pilot runbook, section 1. A change-password page (Security → Password) was added on 2026-12-24, so a client can replace the password we set | Founder picks and creates the account, engineer wires it | Staff get an email for each website enquiry; invitations and key notifications arrive by email. Sending address is on our own domain (needs B2). Until then, staff check the Enquiries screen daily |
| B2 | **A domain** (about US$10–15 a year via Cloudflare Registrar) | ⛔ Founder to buy | Founder buys, engineer connects | Website and app answer on the domain with HTTPS; the GitHub Pages and Render addresses forward to it; email sending records (SPF, DKIM) are set |
| B3 | **Search indexing switched on** (`SITE_INDEXABLE`) | ⬜ Keep off until A1, A2 and B2 are done | Founder says go, engineer flips it | `SITE_INDEXABLE=true` in the Pages workflow, robots.txt allows crawling, sitemap uses the real domain, and the site is submitted to Google Search Console |
| B4 | **Part 23 checklist evidence** (E10-2) | ✅ 2026-12-24: [PROJECT_STATUS.md section 4](PROJECT_STATUS.md) lists all 20 with their tests: 15 done, 2 in progress (AI final check; 3 security scenarios that wait for their feature), 3 pending on outside accounts (Knowledge Hub, plans, Stripe) | Engineer | PROJECT_STATUS section 4 lists all 20 Part 23 items with a link to the test or screen that proves each one, or "pending" with the reason (AI employees, Knowledge Hub, Stripe billing) |
| B5 | **PROJECT_STATUS brought up to date** | ✅ Header and phase tracker updated 2026-12-24 | Engineer | Phase tracker shows Phases 0–4 and 6 done, Phase 5 in progress, 7 and 8 not started |
| B6 | **Pilot runbook** (E13-1) | ✅ [runbooks/PILOT_RUNBOOK.md](runbooks/PILOT_RUNBOOK.md), 2026-12-24 | Engineer | One page: how to add a pilot company and its people, add credits, restore a backup, un-pause Supabase, rotate a key, and who to call |
| B7 | **Remaining Part 24 docs** (E10-3: API, AI agents, integrations, deployment) | ✅ 2026-12-24: all four exist and were checked against the code: [API_DOCUMENTATION.md](API_DOCUMENTATION.md), [INTEGRATIONS.md](INTEGRATIONS.md), [DEPLOYMENT.md](DEPLOYMENT.md), [AI_AGENT_SPECIFICATIONS.md](AI_AGENT_SPECIFICATIONS.md) | Engineer | The four documents exist and match the code |

## C. The 8 Part 18 critical security tests (E10-1)

Checked 2026-12-22. Full map of which test covers what: [TESTING.md, "Part 18 critical tests"](TESTING.md).

| # | Scenario (spec Part 18) | State | What is left |
|---|---|---|---|
| 1 | Customer A cannot access Customer B's data | ✅ Pass, incl. a new sweep of all 16 company endpoints | Nothing |
| 2 | An unauthorised employee cannot access restricted financial information | 🟡 Staff side passes | Company financial records don't exist yet; test with that feature |
| 3 | An AI employee cannot execute a prohibited action | ✅ Pass | Nothing |
| 4 | An approval request cannot be bypassed | ✅ Pass | Nothing |
| 5 | Failed AI requests do not create duplicate charges | ✅ Pass | Nothing |
| 6 | Stripe webhooks cannot be replayed | ⬜ Pending with billing (Phase 8) | Write with Stripe |
| 7 | Revoked credentials cannot keep being used | ✅ Removed members, ended support access, revoked invitations, staff roles and signed-out sessions all pass | Sign-out gap fixed 2026-12-22: the API checks on every request that the token's Supabase session still exists (migration `0027_session_check`) |
| 8 | Deleted documents are no longer retrievable through AI search | ⬜ Pending with files and knowledge (Phase 7) | Write with E7 |

## D. Not needed for the pilot

- Stripe billing (Phase 8): billing by hand (A9).
- Paid plans (Supabase Pro, Render paid, Cloudflare Workers paid): founder decided no for now. Revisit if the pilot hits the limits in A6 and A7. Supabase Pro (US$25 a month) adds daily backups and no pausing, so it would replace part of A3 and A7.
- Integrations (Phase 9) stay labelled "pending".

## Order of work (engineer)

1. A3 backups and restore
2. A4 / section C security tests
3. A8 alerts and uptime, A7 keep-awake
4. A5 AI routing check, A6 capacity numbers
5. B4, B5, B6, B7 documents
