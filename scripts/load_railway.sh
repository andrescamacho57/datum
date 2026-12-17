#!/usr/bin/env bash
# load_railway.sh: load the exported marts from this Mac into a Postgres database on Railway (or any host).
#
#     read -s HOST_DSN                                  # paste Railway's DATABASE_PUBLIC_URL, then press Enter
#     bash scripts/load_railway.sh "$HOST_DSN"
#     unset HOST_DSN
#
# The one argument is the target database's address, which holds its password. `read -s` keeps it
# off the screen and out of the shell's history, and only the word "$HOST_DSN" is saved there.
# This script never prints the address.
#
# What it does, in order, and it stops at the first step that fails:
#   1. checks there is exactly one argument and that it is a postgres:// or postgresql:// address
#   2. checks the exported files are where the loader reads them, data/export/
#   3. turns on the pg_trgm extension in the target database. The name search needs it, and the
#      loader does not turn it on itself (docs/hosting_options.md, step 3)
#   4. runs the existing loader, src/datum/load_postgres.py, with DATUM_PG_DSN set to the address
#      for that one command. The loader checks every file, loads into new tables, compares every
#      row count with Snowflake's and swaps the tables in one step
#
# Run it from anywhere; it finds the repo from its own path. docs/deploy_railway.md, step 3, says when.

set -uo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
# The overrides exist for tests/test_load_railway.py, which runs this script offline with stand-ins.
psql="${DATUM_LOAD_PSQL:-/opt/homebrew/opt/postgresql@17/bin/psql}"   # Homebrew's Postgres 17 is not on the PATH
python="${DATUM_LOAD_PYTHON:-$root/.venv/bin/python}"
export_dir="${DATUM_LOAD_EXPORT_DIR:-$root/data/export}"

if [ "$#" -ne 1 ]; then
  echo "Usage: bash scripts/load_railway.sh \"\$HOST_DSN\"   (one argument: the target database's address)" >&2
  exit 2
fi
target="$1"
case "$target" in
  postgres://*|postgresql://*) ;;
  *) echo "The argument is not a postgres:// or postgresql:// address, so nothing was loaded." >&2   # the value is not repeated
     exit 2 ;;
esac

if [ ! -d "$export_dir" ] || [ -z "$(ls -A "$export_dir" 2>/dev/null)" ]; then
  echo "No exported files under $export_dir, so nothing was loaded. Run the export first (snowflake/23_export_marts.sql)." >&2
  exit 1
fi

echo "Step 1 of 2: turning on pg_trgm in the target database."
if ! "$psql" "$target" -v ON_ERROR_STOP=1 -q -c "CREATE EXTENSION IF NOT EXISTS pg_trgm;"; then
  echo "pg_trgm could not be turned on, so nothing was loaded. The name search cannot work without it." >&2
  exit 1
fi

echo "Step 2 of 2: loading the exported marts. On the Mac a full load took about 12 minutes; over the internet it takes longer."
if ! DATUM_PG_DSN="$target" "$python" "$root/src/datum/load_postgres.py"; then
  echo "The loader stopped. Its own message above says why. The app's tables were not swapped, so they are as they were." >&2
  exit 1
fi
echo "Done. Compare each 'Postgres loaded' count with its 'Snowflake exported' count above."
