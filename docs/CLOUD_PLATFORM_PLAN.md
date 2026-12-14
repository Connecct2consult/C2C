# Cloud Platform Plan

- **Status:** Proposed (D-28). Nothing has been created, bought or deployed.
- **Written:** 2026-12-13
- **Goal:** No part of Connect2Consult (code, files, database, backend, website, CRM, AI employees) should depend on the founder's laptop. Start on free plans and open-source tools, and upgrade only once income justifies it.

Free-plan limits below were checked on 2026-12-13. Providers change them often, so each one is re-checked on the provider's own pricing page before we rely on it.

---

## 1. The big picture

C2C is built from a few pieces. Each runs with a cloud provider:

| Piece | What it is, in plain words | Where it runs |
|---|---|---|
| **Code** | The instructions that make up C2C | GitHub (private) |
| **Website + app screens** | What clients see in their browser | Cloudflare (Vercel Pro is the paid fallback) |
| **Backend (API)** | The "brain" that checks who is allowed to do what, and talks to the database | Render (Google Cloud Run is the alternative) |
| **Background worker** | Runs long jobs, such as AI employees doing a task | Inside the backend at first, then its own Render service |
| **Database, sign-in, file storage** | Where organisations, users, documents and records are kept | Supabase |
| **Job queue / rate limiter** | A short-term "to-do list" between the backend and the worker | Upstash Redis |
| **AI models** | The language models the AI employees use | Google Gemini (free, synthetic data only), then a paid provider |
| **Email** | Sign-up emails, invitations, notifications | Resend |
| **Error alerts** | Tells us when something breaks | Sentry |
| **Uptime check** | Pings the site and warns if it's down | UptimeRobot |
| **Payments** | Subscriptions and credits | Stripe (test mode until launch) |
| **CRM (your own sales)** | Tracking your own leads and prospects | HubSpot free CRM |
| **Business files** | Your documents, contracts, brand files | Google Drive or OneDrive |
| **Building C2C itself** | Where Claude works on the code | Claude Code on the web, working from GitHub |

### How a request flows

```mermaid
flowchart LR
  U[Client's browser] --> W[Website + app<br/>Cloudflare]
  W -->|sign in| SA[Supabase Auth]
  W -->|every data request| API[Backend API<br/>Render]
  API -->|checks org + role,<br/>reads/writes| DB[(Supabase Postgres<br/>+ file storage)]
  API -->|queue a job| Q[(Upstash Redis)]
  Q --> WK[Worker<br/>AI employees]
  WK -->|ask a model| AI[AI provider]
  WK --> DB
  API --> EM[Resend email]
  API & WK & W -.errors.-> S[Sentry]
  API -->|payments| ST[Stripe]
```

In plain words:
1. A client opens the website and signs in. Supabase checks the password and two-factor code.
2. Every time a screen needs data, the website asks the **backend**. It never asks the database directly.
3. The backend checks which organisation the person belongs to and what their role allows. Then it reads or writes the database. The database also enforces the rule that one organisation can never see another's data, so the rule is checked twice.
4. When an AI employee has work to do, the backend puts a job on the **queue**. The **worker** picks it up, asks the AI model, saves the result and records what it did. Anything risky waits for a human to approve it.
5. Errors go to Sentry, emails go out through Resend, and payments go through Stripe.

Your own CRM (HubSpot) is separate from C2C: it's for *your* sales. C2C's own client screens are part of the C2C app.

---

## 2. Phase-by-phase roadmap

Each stage lists only the accounts needed *at that stage*. Create them when we reach it, not before.

### Stage 1: Get everything off the laptop (now, end of Phase 1)

**Why:** Today the only copy of the C2C code is on the laptop. If the laptop is lost, the work is lost. This is the most urgent step.

| Account | What it's for | Free plan | Limits | Sign-up |
|---|---|---|---|---|
| **GitHub** | Private online home for the code; automatic test runs on every change (CI) | Free | 2,000 automatic-test minutes a month for private repos | https://github.com/signup |
| **Supabase** | Online development database + sign-in, so testing no longer needs Docker on the laptop | Free | 2 active projects, 500 MB database each, 1 GB files; **pauses after 1 week without use**; **no automatic backups** | https://supabase.com/dashboard/sign-up |
| **Claude Code on the web** | Lets me work on the code from GitHub in the cloud, with the laptop switched off | Comes with your Claude plan | Needs the GitHub account connected | https://claude.ai/code |

**Business files:** Move your own documents to Google Drive (https://drive.google.com, 15 GB free) or OneDrive, with two-factor sign-in switched on. Do this yourself. Under D-17 I never open or move the client financial files in Downloads, Desktop or Documents.

### Stage 2: An online test version (Phase 2–3, website and dashboards)

**Why:** So you, and later a few trusted testers, can open C2C from any device.

| Account | What it's for | Free plan | Limits | Sign-up |
|---|---|---|---|---|
| **Cloudflare** | Hosts the website and app screens; also manages your domain name | Free (business use allowed) | Workers free plan has daily request limits; Next.js runs through an adapter that **still needs a compatibility test** with our app | https://dash.cloudflare.com/sign-up |
| **Render** | Runs the backend API | Free web service | **Sleeps after 15 minutes without traffic** (first visit then takes up to a minute); 750 hours a month; **no free background workers**, so the worker runs inside the API at this stage | https://dashboard.render.com/register |
| **Upstash** | Redis job queue and rate limiter | Free, permanent | 500,000 commands a month, about 256 MB | https://console.upstash.com |
| **Sentry** | Error alerts | Free developer plan | 1 user, limited monthly errors | https://sentry.io/signup/ |

**Why not Vercel's free plan?** Vercel is the easiest home for Next.js, but its free Hobby plan is for **personal, non-commercial use only**. C2C is a business, so Vercel means the Pro plan (about US$20 a month). Cloudflare's free plan allows business use, so we test it first and keep Vercel Pro as the fallback.

**Alternative to Render:** Google Cloud Run (https://cloud.google.com/free) has a generous always-free allowance and doesn't sleep the same way. It needs a payment card on file even for the free allowance, which is why it's second choice.

### Stage 3: AI employees (Phases 4–6)

| Account | What it's for | Free plan | Limits | Sign-up |
|---|---|---|---|---|
| **Google AI Studio (Gemini API)** | Free AI model for development | Free tier | Rate-limited. On the free tier Google may use what you send to improve its products, so **synthetic test data only, never real client data** | https://aistudio.google.com |
| **One paid AI provider** (pick one: Anthropic or OpenAI) | Better-quality AI for evaluation and, later, real clients | Pay per use, no monthly fee | Needs a card and a monthly spending cap you set (D-09) | https://console.anthropic.com or https://platform.openai.com/signup |

Automated tests always use the free "fake" model. They never make paid calls.

### Stage 4: Public website and email (Phase 2 launch, M3)

| Account | What it's for | Cost | Sign-up |
|---|---|---|---|
| **A domain name** (e.g. connect2consult.com, if available) | Your web address and email address | **Paid, about US$10–15 a year.** Bought through Cloudflare Registrar, which sells at cost | Inside the Cloudflare dashboard |
| **Resend** | Sends sign-up, invitation and notification emails from your domain | Free: 3,000 emails a month, 100 a day | https://resend.com/signup |
| **Google Search Console** | Shows how Google sees the website | Free | https://search.google.com/search-console |
| **UptimeRobot** | Warns you if the site goes down | Free: 50 monitors, checks every 5 minutes | https://uptimerobot.com |

### Stage 5: Payments and your own CRM (Phase 8 and first sales)

| Account | What it's for | Cost | Sign-up |
|---|---|---|---|
| **Stripe** | Subscriptions and credit purchases | No monthly fee. Test mode is free; a fee per real payment. **Check that Stripe supports your country first**; Paddle and Lemon Squeezy are alternatives | https://dashboard.stripe.com/register |
| **HubSpot free CRM** | Tracks your own leads, contacts and deals | Free for a small team | https://www.hubspot.com/products/crm |

Stripe is used only in **test mode** until you approve going live. No real money moves before then.

### Stage 6: First paying clients (launch, Phase 11)

Upgrade only what real clients depend on:

| Upgrade | Approx. cost (check current price) | Why it's needed then |
|---|---|---|
| Supabase **Pro** | US$25 a month | No pausing, **daily backups**, more space. Essential once real client data exists |
| Render paid instances for API + worker | about US$7 each a month | No sleeping; the worker gets its own always-on service |
| Vercel Pro (only if Cloudflare doesn't work out) | about US$20 a month per member | Business use on Vercel |
| Sentry Team / Upstash pay-as-you-go | Low, usage-based | Only if free limits are reached |

**Rough monthly total at launch:** about US$40–60, plus AI usage, which depends on how much clients use the AI employees.

---

## 3. When to upgrade

Upgrade a service when **any** of these happens:
- **Real client data goes in.** Supabase Pro first, because the free plan has no backups.
- **Clients complain the first page is slow.** That's Render's free plan waking up, so move to a paid instance.
- **A free limit is reached.** The provider emails you, and Sentry or the provider dashboard shows it.
- **Income covers the cost.** You decide, and each upgrade is your approval.

Until Supabase Pro, a free scheduled GitHub job can take a nightly database backup and store it privately. I can set this up in Stage 1.

---

## 4. What I need from you, and when

I never create accounts, accept terms, enter passwords or payment details, or connect services by myself. At each stage I'll tell you exactly which account to create, and then:

| Stage | You do | Then I do |
|---|---|---|
| 1 | Create the GitHub account; create an empty **private** repository; sign in to GitHub in Claude Code (I'll show you the one command or button) | Push the code, switch on the automatic tests, fix anything that fails |
| 1 | Create the Supabase account and a project named `c2c-dev`; choose the region closest to your clients; copy the project's connection details into a file I'll show you (never into chat) | Run the database setup on it and check that sign-in and two-factor work online |
| 2 | Create Cloudflare, Render, Upstash and Sentry accounts; connect each to GitHub when it asks | Prepare the deployment settings; deploy **only after you say "deploy"** |
| 3 | Create a Google AI Studio key (and later, a paid provider key with a spending cap) and put it into the hosting dashboard's "environment variables", not chat | Connect the AI layer and test it with synthetic data only |
| 4 | Buy the domain; create Resend; verify the domain (I'll give you the exact DNS records) | Switch the emails to your domain |
| 5 | Create Stripe (test mode); create HubSpot | Build billing against Stripe test mode |

**Secret keys never go into chat or into the code.** They go into each provider's own "environment variables" or "secrets" screen.

---

## 5. What stays possible on the laptop

The laptop remains *optional*, not required. The local Docker setup still works for fast testing when you want it. Nothing in production will ever depend on it.
