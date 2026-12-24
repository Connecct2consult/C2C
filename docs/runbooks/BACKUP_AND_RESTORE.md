# Backup and restore runbook

Covers [SOFT_LAUNCH.md](../SOFT_LAUNCH.md) item A3. The Supabase free plan keeps no backups, so we take our own.

The files companies add (Supabase Storage) are in the same backup once the third secret below is set.

## What happens every night

The GitHub workflow [`.github/workflows/backup.yml`](../../.github/workflows/backup.yml) runs at 02:30 UTC (and on demand from the Actions tab, "Database backup", "Run workflow"):

1. Copies the data out of Supabase with [`scripts/backup/dump.sh`](../../scripts/backup/dump.sh): every `c2c` table, the Supabase `auth` tables (sign-ins), the schema for reference, a row count per table and the migration revision.
2. Builds an empty Postgres 17 from our own migrations at that revision and loads the copy into it with [`scripts/backup/restore.sh`](../../scripts/backup/restore.sh). The job **fails if any table's row count is off by more than 5** (the live database keeps changing while it is copied). So every successful run is also a tested restore.
3. Copies the files companies added with [`scripts/backup/files.py`](../../scripts/backup/files.py). Each file must match the checksum in the database and is encrypted on its own. Only new files are downloaded, because the free plan allows about 5 GB of downloads a month; the others are kept, encrypted, in the GitHub Actions cache. A file its company deletes leaves the next backup, and is gone from all of them after 30 days.
4. Encrypts the whole copy with the founder's backup **public** key and keeps it as a workflow artifact for 30 days. The log shows only totals.
5. Checks on the restored copy that every company's credit balance equals its ledger, with [`scripts/backup/check-credits.sh`](../../scripts/backup/check-credits.sh). If this step fails, the backup itself is already kept: open C2C staff > Administration to see which company, and change no credits until the cause is known.
6. Fails if any company file could not be copied, so a gap is never silent. The rest of the backup is already kept. A file deleted during the few seconds of the copy also causes this: run the job again.

If the job fails, GitHub emails the repository owner. GitHub turns off scheduled jobs in a repository with no activity for 60 days; re-enable it from the Actions tab.

## One-time setup (founder)

1. **Make a backup key pair** on your own computer (Git Bash has `gpg`). Choose a strong passphrase when asked:
   ```
   gpg --quick-gen-key "C2C backups" default default never
   gpg --armor --export "C2C backups" > c2c-backup-public.asc
   gpg --armor --export-secret-keys "C2C backups" > c2c-backup-PRIVATE.asc
   ```
   Keep `c2c-backup-PRIVATE.asc` and its passphrase in your password manager and one offline copy. **Without it no backup can be opened.** Never put it in GitHub, Slack or email.
2. **Add three repository secrets** in GitHub: Settings, Secrets and variables, Actions, New repository secret:
   - `BACKUP_GPG_PUBLIC_KEY`: the whole text of `c2c-backup-public.asc`.
   - `BACKUP_DATABASE_URL`: Supabase dashboard, Connect, **Session pooler**, URI, for the `postgres` user, with the database password filled in. Easiest: run `powershell -ExecutionPolicy Bypass -File scripts/backup/make-address.ps1` (Docker running). It asks for the password, tests it and copies the finished address. By hand, symbols in the password must be written as %XX; the job refuses a broken address. It must be the pooler (port 5432 on `...pooler.supabase.com`), because GitHub's machines can't reach Supabase's direct address.
   - `BACKUP_STORAGE_KEY`: a Supabase secret key made only for this. Supabase dashboard, Project Settings, API Keys, Secret keys, New secret key, name `backup`. A key of its own can be cancelled without stopping the app.
3. Run the workflow once by hand and check it is green and has an artifact.

Do this for the pilot database as soon as it exists (SOFT_LAUNCH A11). The test project `c2c-test` holds made-up data only, so backing it up is optional; it is a good first run.

## Restore drill (do once before the pilot, then every 3 months)

Proves a human can open a backup and get the data back. About 15 minutes. Needs Docker and this repository.

1. Download the newest artifact from the Actions tab, "Database backup", latest run, Artifacts. Unzip it.
2. Decrypt (asks for the key passphrase):
   ```
   mkdir restore && gpg --decrypt c2c-db-*.tar.gpg | tar -C restore -xf -
   ```
3. Start a scratch Postgres 17 and build the tables from our migrations at the backup's revision:
   ```
   docker run -d --rm --name c2c-restore -p 55433:5432 -e POSTGRES_PASSWORD=drill pgvector/pgvector:pg17
   cd apps/api
   MIGRATION_DATABASE_URL=postgresql+asyncpg://postgres:drill@127.0.0.1:55433/postgres uv run python -m alembic upgrade "$(cat ../../restore/revision.txt)"
   cd ../..
   ```
4. Load and check:
   ```
   MSYS_NO_PATHCONV=1 docker run --rm --add-host=host.docker.internal:host-gateway -v "$PWD:/w" \
     -e TARGET_URL=postgresql://postgres:drill@host.docker.internal:55433/postgres -e IN_DIR=/w/restore \
     pgvector/pgvector:pg17 bash /w/scripts/backup/restore.sh
   ```
   It ends with `Restore check passed: N tables, N rows`. Then check the company files (asks for the key passphrase; must end with `N of N opened and checked`):
   ```
   IN_DIR=restore python scripts/backup/files.py check
   ```
   Then `docker rm -f c2c-restore` and delete the `restore` folder (it holds plain client data).
5. Write the date, backup file name, row total and time taken in the log below.

## Rebuilding a lost Supabase project (real disaster)

Not yet rehearsed on Supabase itself; the drill above uses plain Postgres 17.

1. Create a new Supabase project (founder; same region, Frankfurt).
2. Load the sign-ins first, as the `postgres` user over the session pooler: `pg_restore --data-only --disable-triggers --dbname=<url> auth-data.dump`. If Supabase refuses `--disable-triggers`, run it inside `SET session_replication_role = replica;`.
3. Run the migrations and `scripts/db-bootstrap.sql` as in [ENVIRONMENT_SETUP.md](../ENVIRONMENT_SETUP.md).
4. Run `scripts/backup/restore.sh` with `TARGET_URL` set to the new project's owner connection (`c2c_owner`, which owns the tables).
5. Put the company files back (creates the private bucket): `IN_DIR=restore STORAGE_URL=https://<new-ref>.supabase.co STORAGE_KEY=<new secret key> python scripts/backup/files.py upload`.
6. Point Render's `DATABASE_URL` and the web app's Supabase settings at the new project, and set new keys.

## Drill log

| Date | Backup | Tables / rows | Time | Result | By |
|---|---|---|---|---|---|
| 2026-12-22 | Local drill: made-up data from the API tests, Postgres 17, encrypted with a throwaway key | 35 / 990 | ~30 s end to end (restore 4 s) | Passed: every table's count matched; first run found two script bugs, both fixed | Engineer |
| 2026-12-24 | Local drill of company files only: made-up files in local Supabase Storage, throwaway key | 4 files | a few seconds | Passed: copied, nothing downloaded twice, opened, checksums matched, uploaded back | Engineer |
| 2026-12-24 | First full online backup of c2c-test (GitHub run 11), restored by the job itself; not yet opened with the founder's private key | 37 / 273, 1 file | 1 min 37 s | Passed | Nightly job |
