#!/usr/bin/env bash
# load_railway.sh: load the exported marts from this Mac into a Postgres database on Railway (or any host).
#
#     bash scripts/load_railway.sh -        # then paste Railway's DATABASE_PUBLIC_URL and press Enter; nothing shows
#
#     bash scripts/load_railway.sh - --only-name-lookup    # builds only the search's lookup tables, from what the database holds. No file is read
#     bash scripts/load_railway.sh - --only-places         # loads the stores alone (company_places), then builds the lookup tables again
#
# The first argument is the target database's address, which holds its password. Given as "-", the
# script reads the address from the keyboard without showing it, and it never appears in the
# shell's history or in the list of running programs. The address itself can be given as the
# argument too, but then any program on this Mac can read it in that list while the load runs,
# so the guide, docs/deploy_railway.md, uses "-".
# This script never prints the address. If the loader cannot connect, its own error may name the
# host and the user, never the password.
#
# What it does, in order, and it stops at the first step that fails:
#   1. checks that the first argument is "-" or a postgres:// or postgresql:// address, and that the second, when there is one, is --only-name-lookup or --only-places
#   2. refuses an address whose options could weaken the connection: an sslmode other than require, verify-ca or
#      verify-full, a channel_binding other than require, or any percent-encoded option, which could hide either
#   3. checks the exported files are where the loader reads them, data/export/ (not with --only-name-lookup), and sets PGSSLMODE=require and
#      PGCHANNELBINDING=require, which the Postgres driver uses when the address names neither. Channel binding ties
#      the login to the connection the Mac actually made, so a machine in the middle cannot relay it
#   4. turns on the pg_trgm extension in the target database. The name search needs it, and the
#      loader does not turn it on itself (docs/hosting_options.md, step 3)
#   5. runs the existing loader, src/datum/load_postgres.py, with DATUM_PG_DSN set to the address
#      for that one command. The loader checks every file, loads into new tables, compares every
#      row count with Snowflake's and swaps the tables in one step. With --only-places it swaps the
#      stores in first, and the lookup tables after it built them
#
# Run it from anywhere; it finds the repo from its own path. docs/deploy_railway.md, step 3, says when.

set -uo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
# The overrides exist for tests/test_load_railway.py, which runs this script offline with stand-ins.
python="${DATUM_LOAD_PYTHON:-$root/.venv/bin/python}"
export_dir="${DATUM_LOAD_EXPORT_DIR:-$root/data/export}"

only="${2:-}"
if [ "$#" -lt 1 ] || [ "$#" -gt 2 ] || { [ "$#" -eq 2 ] && [ "$only" != "--only-name-lookup" ] && [ "$only" != "--only-places" ]; }; then
  echo "Usage: bash scripts/load_railway.sh - [--only-name-lookup | --only-places]   (then paste the target database's address)" >&2
  exit 2
fi
target="$1"
if [ "$target" = "-" ]; then
  [ -t 0 ] && printf "Paste the target database's address, then press Enter (nothing will show): " >&2
  IFS= read -rs target || true
  [ -t 0 ] && echo >&2
fi
case "$target" in
  postgres://*|postgresql://*) ;;
  *) echo "That is not a postgres:// or postgresql:// address, so nothing was loaded." >&2   # the value is not repeated
     exit 2 ;;
esac

weak() {
  echo "That address's options could allow an unencrypted or relayed connection, so nothing was loaded. Remove them and try again." >&2
  exit 2
}
options=""
case "$target" in *\?*) options="${target#*\?}" ;; esac
options="$(printf '%s' "$options" | tr '[:upper:]' '[:lower:]')"   # the driver reads option names in any case
case "$options" in *%*) weak ;; esac
IFS='&' read -ra pairs <<< "$options"
for pair in ${pairs[@]+"${pairs[@]}"}; do
  case "$pair" in
    sslmode=require|sslmode=verify-ca|sslmode=verify-full|channel_binding=require) ;;
    sslmode=*|channel_binding=*) weak ;;
  esac
done

if [ "$only" != "--only-name-lookup" ] && { [ ! -d "$export_dir" ] || [ -z "$(ls -A "$export_dir" 2>/dev/null)" ]; }; then
  echo "No exported files under $export_dir, so nothing was loaded. Run the export first (snowflake/23_export_marts.sql, or 31_export_places.sql for the stores alone)." >&2
  exit 1
fi

export PGSSLMODE=require PGCHANNELBINDING=require   # the driver's defaults; a stronger sslmode in the address wins
export DATUM_PG_DSN="$target"               # from here on the address travels only in the environment, never as an argument

echo "Step 1 of 2: turning on pg_trgm in the target database."
# psycopg's errors can repeat a malformed address, password included, so any error becomes this fixed sentence.
if ! "$python" -c '
import os, sys
import psycopg
try:
    with psycopg.connect(os.environ["DATUM_PG_DSN"], connect_timeout=30) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
except Exception as error:
    print(f"pg_trgm could not be turned on ({type(error).__name__}), so nothing was loaded.", file=sys.stderr)
    sys.exit(1)
'; then
  echo "Check the address and that the database accepts connections from this Mac. The name search cannot work without pg_trgm." >&2
  exit 1
fi

if [ "$only" = "--only-places" ]; then
  echo "Step 2 of 2: loading the stores, then building the search's lookup tables again, which took about 6 minutes on a test copy. It prints nothing until the end."
elif [ -n "$only" ]; then
  echo "Step 2 of 2: building the search's lookup tables from what the database holds. It took about 6 minutes on a test copy, can take longer on Railway, and prints nothing until the end."
else
  echo "Step 2 of 2: loading the exported marts. On the Mac a full load took about 12 minutes before it built the lookup tables, which add about 6; over the internet it takes longer."
fi
if ! "$python" "$root/src/datum/load_postgres.py" ${only:+"$only"}; then
  if [ "$only" = "--only-places" ]; then   # the stores can be live already when the lookup tables fail, and then the loader says so
    echo "The loader stopped. Its own message above says why. Unless it says that company_places is loaded and live, or shows the row counts, no table was swapped." >&2
  else
    echo "The loader stopped. Its own message above says why. The app's tables were not swapped, so they are as they were." >&2
  fi
  exit 1
fi
if [ "$only" = "--only-places" ]; then
  echo "Done. The 'Postgres loaded' count above should equal the 'Snowflake exported' count, and in the line 'lookup tables' the two counts of each kind should be the same."
elif [ -n "$only" ]; then
  echo "Done. In the line 'lookup tables' above, the two counts of each kind should be the same."
else
  echo "Done. Compare each 'Postgres loaded' count with its 'Snowflake exported' count above."
fi
