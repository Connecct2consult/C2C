#!/usr/bin/env bash
# Load a backup made by dump.sh into a database that already has the C2C tables, then check row counts
# (SOFT_LAUNCH A3). Runs where the Postgres 17 client tools are on PATH.
#
#   TARGET_URL  superuser connection to the database to fill. It must already be migrated to the
#               revision in revision.txt (`alembic upgrade <revision>`) and have no c2c data in it.
#   IN_DIR      folder holding the files from dump.sh (decrypted)
#   ALLOW_DRIFT rows a table may differ by before the check fails (default 0; the nightly job uses a
#               small number because the live database keeps changing while it is copied)
#
# Restores c2c data only. When rebuilding a real Supabase project, load auth-data.dump FIRST
# (see docs/runbooks/BACKUP_AND_RESTORE.md); a plain Postgres has no auth schema, so the drill skips it.
set -euo pipefail
: "${TARGET_URL:?TARGET_URL is required}"
: "${IN_DIR:?IN_DIR is required}"
ALLOW_DRIFT="${ALLOW_DRIFT:-0}"

psql_q() { psql "$TARGET_URL" -X -v ON_ERROR_STOP=1 -At -c "$1"; }

want_rev="$(cat "$IN_DIR/revision.txt")"
have_rev="$(psql_q "SELECT version_num FROM public.alembic_version")"
if [ "$want_rev" != "$have_rev" ]; then
  echo "Target is on migration $have_rev but the backup is from $want_rev. Run: alembic upgrade $want_rev" >&2
  exit 1
fi

# Migrations may seed rows (for example the role catalogue). The backup holds those rows too,
# so empty every c2c table first; the backup is the single source of truth for data.
tables="$(psql_q "SELECT string_agg(format('c2c.%I', tablename), ', ') FROM pg_tables WHERE schemaname = 'c2c' AND tablename <> 'alembic_version'")"
# Append-only tables (audit, usage) refuse TRUNCATE through triggers; replica mode skips them for this
# one statement on this fresh target only.
psql_q "SET session_replication_role = replica; TRUNCATE $tables CASCADE" > /dev/null

# --disable-triggers turns off foreign-key and audit triggers during the load (needs a superuser).
pg_restore --dbname="$TARGET_URL" --data-only --disable-triggers --single-transaction --exit-on-error \
  "$IN_DIR/c2c-data.dump"

# Sequences are part of the data dump (SELECT setval ...), so new rows will not collide.
fail=0
while IFS=$'\t' read -r t want; do
  got="$(psql_q "SELECT count(*) FROM c2c.\"$t\"")"
  diff=$(( got > want ? got - want : want - got ))
  if [ "$diff" -gt "$ALLOW_DRIFT" ]; then
    echo "MISMATCH $t: backup counted $want, restored $got" >&2
    fail=1
  fi
done < "$IN_DIR/counts.tsv"

total="$(awk -F'\t' '{s+=$2} END {print s+0}' "$IN_DIR/counts.tsv")"
if [ "$fail" -ne 0 ]; then
  echo "Restore check FAILED" >&2
  exit 1
fi
echo "Restore check passed: $(wc -l < "$IN_DIR/counts.tsv") tables, $total rows, revision $want_rev"
