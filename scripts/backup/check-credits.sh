#!/usr/bin/env bash
# Nightly credit check (backlog E8-7): every company's credit balance must equal what its ledger adds
# up to. Runs on the restored copy, so it never touches the live database, and changes nothing.
# Prints only totals: this repository's logs are public. Staff see which company on the
# Administration page.
#
#   TARGET_URL   the restored database
set -euo pipefail
: "${TARGET_URL:?TARGET_URL is required}"
psql_q() { psql "$TARGET_URL" -X -v ON_ERROR_STOP=1 -At -c "$1"; }

if [ -z "$(psql_q "SELECT to_regprocedure('c2c._credit_mismatches()')")" ]; then
  echo "::notice::This copy is from before migration 0029, so there is no credit check to run."
  exit 0
fi
wallets="$(psql_q "SELECT count(*) FROM c2c.credit_wallets")"
wrong="$(psql_q "SELECT count(*) FROM c2c._credit_mismatches()")"
if [ "$wrong" -ne 0 ]; then
  echo "::error::Credit check FAILED: $wrong of $wallets balances do not match their ledger. Open C2C staff > Administration to see which."
  exit 1
fi
echo "Credit check passed: $wallets balances match their ledger"
