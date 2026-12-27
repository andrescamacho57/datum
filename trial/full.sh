#!/bin/bash
# bash trial/full.sh REPO    The saved searches and freshly drawn ones, before and after. Reads datum_dev only; no model call.
set -euo pipefail
T="$(cd "$(dirname "$0")/.." && pwd)"; REPO="$1"; D="$REPO/data/chain-and-city/full"; PY="$REPO/.venv/bin/python"; mkdir -p "$D"; rm -rf "$D/out"
export PYTHONPATH="$REPO/data/full-test/pkgs"
if [ ! -f "$D/notes/sealed.csv" ]; then SEED=27 SIZE=0.35 "$PY" "$T/trial/build.py" "$D/notes" | grep -v "^   "; for f in "$REPO"/data/full-test/notes/*.csv; do n=$(basename "$f"); [ "$n" = known.csv ] && n=saved_known.csv; cp "$f" "$D/notes/$n"; done; fi
rm -rf "$D/code-main"; mkdir -p "$D/code-main"; git -C "$REPO" archive origin/main | tar -x -C "$D/code-main"
"$PY" "$T/trial/run.py" "$D/notes" "$D/out" "$T" new
"$PY" "$T/trial/compare.py" "$D/out" main new touched
FULL_TEST_LIST="$D/out/touched.json" "$PY" "$T/trial/run.py" "$D/notes" "$D/out" "$D/code-main" main
"$PY" "$T/trial/compare.py" "$D/out" main new need
FULL_TEST_ONLY="$D/out/need.json" "$PY" "$T/trial/run.py" "$D/notes" "$D/out" "$D/code-main" main-again
FULL_TEST_ONLY="$D/out/need.json" "$PY" "$T/trial/run.py" "$D/notes" "$D/out" "$T" new-again
"$PY" "$T/trial/compare.py" "$D/out" main new
