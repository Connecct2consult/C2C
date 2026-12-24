#!/usr/bin/env bash
# Take a backup of the C2C database (SOFT_LAUNCH A3). Runs where the Postgres 17 client tools are on PATH
# (the nightly workflow runs it inside the pgvector/pgvector:pg17 image).
#
#   SOURCE_URL  postgresql://user:password@host:5432/postgres   (Supabase: use the session pooler, port 5432)
#   OUT_DIR     folder to write into (created if missing)
#
# Writes:
#   c2c-data.dump   data of every table in schema c2c (custom format)
#   auth-data.dump  data of the Supabase auth schema (sign-ins), if that schema exists
#   c2c-schema.sql  the c2c schema as it is in the database, for comparison only (restores use the migrations)
#   counts.tsv      row count of every c2c table at backup time, for the restore check
#   files.tsv       path and checksum of every file companies added; files.py copies the files themselves
#   revision.txt    the Alembic migration the database is on
# Prints only file sizes and totals: the workflow log of a public repository is public.
set -euo pipefail
: "${SOURCE_URL:?SOURCE_URL is required}"
: "${OUT_DIR:?OUT_DIR is required}"
mkdir -p "$OUT_DIR"

psql_q() { psql "$SOURCE_URL" -X -v ON_ERROR_STOP=1 -At -c "$1"; }

psql_q "SELECT version_num FROM public.alembic_version" > "$OUT_DIR/revision.txt"

pg_dump "$SOURCE_URL" --format=custom --data-only --schema=c2c --file="$OUT_DIR/c2c-data.dump"
pg_dump "$SOURCE_URL" --schema-only --schema=c2c --no-owner --no-privileges --file="$OUT_DIR/c2c-schema.sql"

if [ "$(psql_q "SELECT count(*) FROM pg_namespace WHERE nspname = 'auth'")" = "1" ]; then
  pg_dump "$SOURCE_URL" --format=custom --data-only --schema=auth --file="$OUT_DIR/auth-data.dump"
fi

# Exact counts, one query per table (the database is small). Not the same snapshot as the dump, so a
# busy database may differ by a few rows; restore.sh allows for that with ALLOW_DRIFT.
: > "$OUT_DIR/counts.tsv"
for t in $(psql_q "SELECT tablename FROM pg_tables WHERE schemaname = 'c2c' AND tablename <> 'alembic_version' ORDER BY 1"); do
  printf '%s\t%s\n' "$t" "$(psql_q "SELECT count(*) FROM c2c.\"$t\"")" >> "$OUT_DIR/counts.tsv"
done

if [ -n "$(psql_q "SELECT to_regclass('c2c.knowledge_documents')")" ]; then
  psql "$SOURCE_URL" -X -v ON_ERROR_STOP=1 -At -F $'\t' \
    -c "SELECT storage_path, sha256 FROM c2c.knowledge_documents ORDER BY 1" > "$OUT_DIR/files.tsv"
fi

echo "Backup written: revision $(cat "$OUT_DIR/revision.txt"), $(wc -l < "$OUT_DIR/counts.tsv") tables, $(awk -F'\t' '{s+=$2} END {print s+0}' "$OUT_DIR/counts.tsv") rows"
ls -l "$OUT_DIR" | awk 'NR>1 {print "  " $5 "\t" $9}'
