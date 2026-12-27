#!/bin/bash
# bash trial/brand.sh REPO    The box of a brand's shops (d69), all saved notes and 1,000 made-up ones. Reads datum_dev only; no model call.
set -euo pipefail
T="$(cd "$(dirname "$0")/.." && pwd)"; REPO="$(cd "$1" && pwd)"; O="$REPO/data/full-test/brand-box"; PY="$REPO/.venv/bin/python"
export PYTHONPATH="$REPO/data/full-test/pkgs"
rm -rf "$O"; mkdir -p "$O/notes" "$O/code-main"; cp "$REPO"/data/full-test/notes/*.csv "$O/notes/"
"$PY" - "$O/notes/known.csv" <<'P'
import csv, sys
have = {r["typed"] for r in csv.DictReader(open(sys.argv[1]))}
with open(sys.argv[1], "a") as out:
    w = csv.writer(out)
    for name, zip_code, city in (("V Pizza", "32259", ""), ("Chick-fil-A", "32259", ""), ("V Pizza", "", "Jacksonville"), ("Chick-fil-A", "", "Middleburg"), ("Hertz", "", "Ocala"), ("Target", "32259", ""), ("McDonald's", "32259", ""), ("Publix", "32259", ""), ("Subway", "32256", ""), ("Dunkin", "33101", "")):
        w.writerow([f"x{name}{zip_code}{city}", f"{name} {zip_code}{city}", name, city, "", zip_code, "", "", ""])
P
"$PY" "$T/trial/brand_notes.py" "$O/notes"
git -C "$REPO" archive origin/main | tar -x -C "$O/code-main"
"$PY" "$T/trial/run.py" "$O/notes" "$O" "$T" new
"$PY" "$T/trial/brand.py" "$O" need
FULL_TEST_LIST="$O/need.json" "$PY" "$T/trial/run.py" "$O/notes" "$O" "$O/code-main" main
"$PY" "$T/trial/brand.py" "$O" again
FULL_TEST_ONLY="$O/again.json" "$PY" "$T/trial/run.py" "$O/notes" "$O" "$O/code-main" main-again
FULL_TEST_ONLY="$O/again.json" "$PY" "$T/trial/run.py" "$O/notes" "$O" "$T" new-again
"$PY" "$T/trial/brand.py" "$O" report | tee "$O/REPORT.txt"
