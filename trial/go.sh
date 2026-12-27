#!/bin/bash
# bash trial/go.sh REPO    (REPO is the datum folder on the Mac. Reads datum_dev only; no model call.)
set -euo pipefail
T="$(cd "$(dirname "$0")/.." && pwd)"; REPO="$1"; D="$REPO/data/chain-and-city/${NAME:-small}"; PY="$REPO/.venv/bin/python"; mkdir -p "$D"
export PYTHONPATH="$REPO/data/full-test/pkgs"
export SIZE="${SIZE:-0.2}"; [ -f "$D/notes/known.csv" ] || "$PY" "$T/trial/build.py" "$D/notes"
rm -rf "$D/code-main"; mkdir -p "$D/code-main"; git -C "$REPO" archive origin/main | tar -x -C "$D/code-main"
"$PY" "$T/trial/run.py" "$D/notes" "$D/out" "$D/code-main" main
"$PY" "$T/trial/run.py" "$D/notes" "$D/out" "$T" holds
TOWN_WHOLE=equals "$PY" "$T/trial/run.py" "$D/notes" "$D/out" "$T" equals
"$PY" "$T/trial/compare.py" "$D/out" main holds
"$PY" "$T/trial/compare.py" "$D/out" main equals
