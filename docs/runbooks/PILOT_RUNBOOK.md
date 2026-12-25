# Pilot runbook

The everyday jobs for running the soft-launch pilot (SOFT_LAUNCH B6). Plain steps, in the order you
are most likely to need them. Every service is on a free plan, and everything here is free.

Where things live:

| What | Where |
|---|---|
| Database and sign-in | Supabase project (dashboard: supabase.com) |
| API and web app | Render services (dashboard: render.com) |
| Error alerts and uptime | Sentry, projects `c2c-api` and `c2c-web` (connect2consult-llc.sentry.io) |
| AI | Cloudflare Workers AI, free plan only (10,000 neurons a day) |
| Nightly backup, daily keep-awake | GitHub Actions: "Database backup", "Keep awake" |

Until the founder decides A11 (SOFT_LAUNCH), "the pilot" below means whichever Supabase project
and Render services the pilot runs on.

---

## 1. Add a pilot company and its people

**Before the email service (B1) is set up, read this first.** Supabase's built-in mailer only sends
to members of the founder's Supabase team. A pilot client who signs up never gets the confirmation
email, and "forgot password" never arrives either. The stopgap below works. Give the person the
password by a different channel than the email address (for example by phone), and ask them to
change it at once on **Security → Password** after their first sign-in. That page checks the current
password and signs out every other browser:

1. In Supabase: **Authentication → Users → Add user → Create new user**. Enter the person's email,
   set a long, random password, and tick **Auto Confirm User**.
2. Give the person the password by phone or in person, never in the same message as the link.
3. Ask them to switch on two-factor sign-in (**Security** in the app), so the password alone is
   not enough.

Once B1 is done, people just sign up on the website, confirm by email, and can reset their password.

Then, in the app:

4. The person signs in and creates their company (first screen after sign-in). They become its
   **owner**.
5. The owner invites colleagues: **Members → Invite a member**, choosing each person's role. The app
   shows the invitation link **once**: copy it and send it to the person yourself (the app does not
   email it). Links expire after 7 days; an unused one can be revoked on the same page.
6. **Switch NVIDIA off for real companies:** on Render, service `c2c-test-api`, set `AI_BACKUPS_FOR_ALL`
   to `false` (it was on while there were no real clients). Then **check the AI rule (D-09):** a real pilot company must NOT be listed as made-up data. As the
   database owner, in the Supabase SQL editor:

   ```sql
   SELECT o.name FROM c2c.organizations o JOIN c2c.ai_test_organizations t ON t.org_id = o.id;
   ```

   The pilot company must not appear. If it does, remove it:
   `DELETE FROM c2c.ai_test_organizations WHERE org_id = '<company id>';`

## 2. Add AI credits to a company

A company on a plan gets its monthly credits by itself: **Client organizations**, find the company,
**Manage plan**. Use the steps below for anything extra.

Billing is by hand until Phase 8 (SOFT_LAUNCH A9).

1. You need the C2C staff role **Platform Owner**. It is granted once, from a computer with the
   repository, using the database owner's connection:

   ```powershell
   cd apps/api; $env:MIGRATION_DATABASE_URL = "<owner connection string>"; uv run python -m c2c_api.cli grant-platform-role --email <your email> --role platform_owner
   ```

   Staff roles cannot be granted through the app, on purpose.
2. In the app: **Client organizations**, find the company, **Add or remove credits**, enter the
   amount and a reason (e.g. the invoice number), and save. A minus sign takes credits away. Every
   change is kept in the company's credit history.

## 3. The free AI allowance ran out

Cloudflare's free plan gives 10,000 neurons a day for the whole account, reset at 00:00 UTC. One
ordinary AI request uses about 260 (measured on the test link: plan, work and combine, about 1,000
words in and 700 out each), so roughly **35–40 requests a day across all companies**. If the AI
test runs ("evals") use the same Cloudflare account, they take up to about 3,000 of those, which
leaves about 25.

When it runs out, people see "Today's free AI allowance is used up. Please try again tomorrow." That
is expected, not a fault. Real companies never fall back to the NVIDIA, Cerebras or Groq trials:
those only serve companies listed as made-up data (while `AI_BACKUPS_FOR_ALL` is `false`, step 6 of section 1).

## 4. Supabase paused the database

The free plan pauses a project after 7 days without use. The daily "Keep awake" job prevents this,
but GitHub switches off scheduled jobs in a repository with no activity for 60 days.

Signs: the app shows errors everywhere, the "Keep awake" job fails (GitHub emails you), and
Sentry's uptime check alerts.

1. Supabase dashboard → the project → **Restore project**. It takes a few minutes.
2. Check: `https://<api address>/health/ready` shows `"database":"ok"`.
3. If "Keep awake" was switched off: GitHub → **Actions → Keep awake → Enable workflow**.

## 5. The app is slow to open

Render's free plan puts a service to sleep after 15 minutes without visits. The first visit after
that takes about a minute. It is not kept awake all day on purpose: the free plan has 750 hours a
month for the whole account, and two services awake all month would need about 1,490. Tell pilot
clients this up front.

## 6. Something is broken

1. **Sentry** emails you about new high-priority errors. Open the issue: it shows the page or API
   route that failed and the stack trace. Reports never contain client data (no names, cookies,
   form contents, search text or AI prompts).
2. **Uptime:** Sentry checks the API and its database every hour and alerts after 2 failures in a
   row. The "Keep awake" job also fails loudly once a day if the API or database is down.
3. Check each part: `https://<api address>/health/ready` (API and database), the Render dashboard
   (service status and logs), the Supabase dashboard (project status), and the status pages below.

## 7. Restore a backup

Follow [BACKUP_AND_RESTORE.md](BACKUP_AND_RESTORE.md). The nightly backup runs only once the
founder's backup key and its 2 GitHub secrets exist (SOFT_LAUNCH A3).

## 8. Someone lost their phone (two-factor sign-in)

First, ask them to use one of their recovery codes on the sign-in page. If they have none left,
confirm who they are (call a number you already have, not one they send you now), then:

```powershell
cd apps/api; $env:MIGRATION_DATABASE_URL = "<owner connection string>"; uv run python -m c2c_api.cli reset-mfa --email <their email> --reason "<how you confirmed it was them>"
```

They then sign in with their password and set up two-factor again.

## 9. Someone leaves a company

The company owner removes them on **Members**. Their access stops at once, even if they are still
signed in. If C2C staff were given support access to the company, the owner ends it on
**Support access → End access now**.

## 10. Change a key or password (after a leak, or when a person leaves)

Make the new one first, put it in place, then switch off the old one.

| Key | Made in | Put in | Then |
|---|---|---|---|
| API database login (`DATABASE_URL`) | Supabase SQL: `ALTER ROLE c2c_api PASSWORD '...'` | Render API service | Redeploy the API |
| Cloudflare AI token (`CLOUDFLARE_AI_TOKEN`) | Cloudflare → API Tokens | Render API service | Redeploy; delete the old token |
| Supabase secret key (`SUPABASE_SECRET_KEY`) | Supabase → Project Settings → API Keys | Render API service | Redeploy; revoke the old key |
| Preview password (`PREVIEW_PASSWORD`) | You choose it | Render web service | Redeploy the web app |
| Backup database URL (`BACKUP_DATABASE_URL`) | Supabase (database password) | GitHub → Settings → Secrets → Actions | Run "Database backup" once by hand |
| Sentry DSN (`SENTRY_DSN`) | Sentry → project → Client Keys | Render (both services) | Redeploy; disable the old key |

Never paste a key into a chat, an issue or the repository: the repository is public.

## 11. Who to call

| Problem | Who |
|---|---|
| Anything in the app, a deploy, a restore | The engineer (Claude Code sessions in this repository) |
| Accounts, billing, legal, which clients join | The founder |
| A provider is down | Its status page: status.render.com, status.supabase.com, www.cloudflarestatus.com, status.sentry.io |
