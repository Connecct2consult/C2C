# Pilot setup plan (SOFT_LAUNCH A11)

| | |
|---|---|
| **Written** | 2026-12-27 |
| **Status** | **Plan only. Nothing here has been created or changed** |
| **Decision** | Founder, 2026-12-27 (relayed by the C2C AI session): the pilot gets its own separate free setup, and the pilot is free of charge |
| **Not covered** | Real client data. That waits for A10; until then this setup would hold made-up data only |

## 1. Does it fit the free plans?

**Yes, for a small pilot, if the test services sleep most of the time.** The two tight limits are Render's
hours and Cloudflare's AI units. Limits read on the providers' own pages on 2026-12-27.

| Service | Free limit | Used now | With the pilot |
|---|---|---|---|
| Supabase projects | 2 active; paused ones don't count | 1 active (`c2c-test`), 1 paused and empty | 2 of 2. **Fits, with no slot left**: a third project, for example to rebuild a lost one, means pausing `c2c-test` first |
| Supabase size | 500 MB database, 1 GB files, 5 GB downloads a month, for each project (downloads: not checked whether shared) | Small | Fits a few companies. No backups included, so ours are needed |
| Render hours | 750 a month, shared by every free web service in the workspace | Not measured | About 690 by the estimate below. **Tight.** If it runs out, Render suspends **all** free services, the pilot included, until the next month |
| Render Key Value (Redis) | 1 active per workspace | 1 (`c2c-test-kv`) | No room for a second: see section 2 |
| Cloudflare AI | 10,000 units a day, reset 00:00 UTC. Treated here as shared, because both setups would use one account | Test link and AI test runs | About 35 requests a day for the pilot, all companies together, if the test side is held to 1,000 units |
| GitHub (images, backups) | Free while the repository is public | In use | Fits, but see the backup decision in section 5 |
| Sentry | Existing projects | In use | Reuse them; `ENVIRONMENT` tells pilot and test apart |

Render's own page says free services should not be used for production. For a small pilot that means:
the first visit after 15 quiet minutes takes about a minute, and there is no promise of uptime.

### Render hours, estimated for a 30-day month

Assumes the pilot is in use 10 hours a day on 22 working days. These are estimates, not measurements.

| | Hours |
|---|---|
| Pilot API and web, in use (2 × 10 × 22) | 440 |
| Pilot API woken by an hourly uptime check the rest of the time (500 h × about 16 min each) | 133 |
| Test API and web, 2 hours a day | 120 |
| **Total** | **about 690 of 750** |

- The hourly Sentry check must **move** from the test API to the pilot API. Keeping both adds about 175
  hours and goes over the limit.
- Look at the hours used in the Render dashboard every week. Past 600 before the 24th, suspend the two test services.

## 2. What would be created

| Piece | Name | Notes |
|---|---|---|
| Supabase project | `c2c-pilot`, Frankfurt | Own sign-ins, database and private file bucket. No test data copied in |
| Render API service | `c2c-pilot-api`, free, Frankfurt | Runs a chosen commit's image, not `:latest`, so a test change never reaches the pilot by accident |
| Render web service | `c2c-pilot-web`, free, Frankfurt | Needs **its own image**: the Supabase address is fixed into the web image when it is built |
| Redis | Share `c2c-test-kv`, with `RATE_LIMIT_PREFIX=c2c-pilot:rl` | It holds only counters (request limits, AI units used), no client content. The one shared piece. Alternative: a separate free Upstash store, which needs a new account and a check of its limits |
| Backup and keep-awake jobs | A second run of each, for the pilot | Separate secrets and separate kept files |

Settings that differ from the test link:

- `ENVIRONMENT=production`. The API then **refuses to start** if `AI_BACKUPS_FOR_ALL` is on, so real companies
  cannot reach NVIDIA by mistake. `AI_BACKUPS_FOR_ALL` stays off, and no NVIDIA key is set.
- `AI_DAILY_UNIT_LIMIT=9000` on the pilot, `1000` on the test link (never `0`, which means no limit). The
  counters are lost if the free Redis restarts; Cloudflare's own limit still stops the calls.
- No company in `c2c.ai_test_organizations`.
- Its own keys and passwords for everything. Nothing reused from the test link, except the Cloudflare
  account and the Sentry projects.
- `PREVIEW_PASSWORD` stays on until the founder opens the pilot.

**Files:** without our own virus scanner, only companies with made-up data may add files (SECURITY.md, D-36).
So real pilot companies **cannot upload files** until the founder decides on a scanner.

## 3. Steps only the founder can do

1. Decide the questions in section 5.
2. Supabase: say yes to creating `c2c-pilot`. Keep its database password in the password manager.
3. Render: type the secret values into the pilot services (database address, Supabase secret key, Cloudflare
   token, page password). They never go in chat or git.
4. Cloudflare: make a second Workers AI token named `c2c-pilot`, so it can be cancelled on its own.
5. GitHub: add the pilot's backup secrets and public settings; the engineer gives the exact names.
6. Email: `connect2consult.ai` had no DNS on 2026-12-27, so email from it cannot work yet. Get the domain
   working, then verify it in Resend. Make a **sending-only** key for the app, then delete the full-access key.
   The key is typed into Supabase's email settings, never into chat or git.
7. Turn on two-factor sign-in for the staff account on the pilot.

Until step 6 is done, new people are added by hand (PILOT_RUNBOOK section 1).

## 4. Steps the engineer does, after a yes

1. Add a second Render Blueprint file, a pilot web image, and pilot versions of the backup and keep-awake jobs.
   Tests must pass and the test link must be unaffected.
2. Create the Supabase project; run every migration; make the restricted `c2c_api` login; hand table
   ownership to `postgres` (ENVIRONMENT_SETUP section 6).
3. Create the two Render services and deploy one tested commit.
4. Move the hourly uptime check, and lower the test link's AI limit.
5. Try it with one made-up company: sign-in, invitations, an AI request, approvals, and proof that a second
   company sees nothing. Then remove both.
6. Run the first pilot backup and open it with the founder's private key (section 6).
7. Update DEPLOYMENT, PILOT_RUNBOOK and SOFT_LAUNCH.

Each database update after that is run twice, once per setup, with the founder's yes for each.
**To undo:** delete the two Render services and pause the Supabase project. The test link is not touched.

## 5. Decisions for the founder

| # | Question | Suggestion |
|---|---|---|
| 1 | Backups are encrypted, but this repository is public, so its backup files can be downloaded by other GitHub users. Is that acceptable for real client data? | **No.** Run the pilot backup from a small private repository. GitHub's free minutes for private repositories need checking first |
| 2 | Share the Redis counters with the test link, or open an Upstash account? | Share for now |
| 3 | About 35 AI requests a day for all pilot companies together: is that enough? | Yes for 2 or 3 companies. Tell them the limit in advance (wording in SOFT_LAUNCH A6) |
| 4 | Can pilot companies work without file uploads at first? | Yes, until a scanner is chosen |

## 6. Backup key and practice restore (A3)

The founder said on 2026-12-27 that this is done. What the records show:

- **Done:** every nightly run restores its copy into an empty database and compares the row counts, before
  encrypting it. The latest successful run is number 14, 26 December.
- **No record:** an online backup downloaded from GitHub and **opened with the founder's private key**. The
  drill log in [runbooks/BACKUP_AND_RESTORE.md](runbooks/BACKUP_AND_RESTORE.md) lists only two local drills
  with throwaway keys and one automatic restore, marked "not yet opened with the founder's private key".
- **Cannot be checked from here:** whether a copy of the private key is kept off the laptop.

**Left:** if the founder did open one, add the date and backup name to the drill log. If not, do the
15-minute drill in that runbook once; the founder types the key's passphrase.
