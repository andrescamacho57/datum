#!/bin/bash
# bash trial/box.sh REPO    The box above the list (d67), with all saved notes. Reads datum_dev only; no model call.
set -euo pipefail
T="$(cd "$(dirname "$0")/.." && pwd)"; REPO="$1"; D="$REPO/data/chain-and-city/full"; PY="$REPO/.venv/bin/python"; O="$D/box"
export PYTHONPATH="$REPO/data/full-test/pkgs"
mkdir -p "$O"; rm -rf "$D/code-main"; mkdir -p "$D/code-main"; git -C "$REPO" archive origin/main | tar -x -C "$D/code-main"
"$PY" "$T/trial/run.py" "$D/notes" "$O" "$T" new
"$PY" "$T/trial/box.py" "$O" need
FULL_TEST_LIST="$O/need.json" "$PY" "$T/trial/run.py" "$D/notes" "$O" "$D/code-main" main
"$PY" "$T/trial/box.py" "$O" again
FULL_TEST_ONLY="$O/again.json" "$PY" "$T/trial/run.py" "$D/notes" "$O" "$D/code-main" main-again
FULL_TEST_ONLY="$O/again.json" "$PY" "$T/trial/run.py" "$D/notes" "$O" "$T" new-again
"$PY" "$T/trial/box.py" "$O" report
