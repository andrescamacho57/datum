#!/bin/bash
# bash trial/second.sh REPO    The finished rule after full.sh: first the notes that main has answers for, then all the others. Reads datum_dev only; no model call.
set -euo pipefail
T="$(cd "$(dirname "$0")/.." && pwd)"; REPO="$1"; D="$REPO/data/chain-and-city/full"; PY="$REPO/.venv/bin/python"; O="$D/out"
export PYTHONPATH="$REPO/data/full-test/pkgs"
R=("$PY" "$T/trial/run.py" "$D/notes" "$O"); C=("$PY" "$T/trial/compare.py" "$O")
[ -f "$O/first-new.json" ] || { mkdir -p "$D/first"; cp "$O"/*.json "$D/first/"; cp "$O/new.json" "$O/first-new.json"; }
rm -f "$O/main-again.json" "$O/new2-again.json"
FULL_TEST_LIST="$O/touched.json" "${R[@]}" "$T" new2
"${C[@]}" main new2 need
FULL_TEST_ONLY="$O/need.json" "${R[@]}" "$D/code-main" main-again
FULL_TEST_ONLY="$O/need.json" "${R[@]}" "$T" new2-again
"${C[@]}" main new2
"$PY" - "$O" <<'P'
import csv, glob, json, os, sys
O = sys.argv[1]; load = lambda t: {(x["set"], x["id"]): x for x in json.load(open(f"{O}/{t}.json"))}
m, a, n, na = load("main"), load("main-again"), load("new2"), load("new2-again")
print("\nmain against itself, one at a time: other companies or another order in", sum(m[k]["docs"] != a[k]["docs"] for k in a), "of", len(a), [k for k in a if m[k]["docs"] != a[k]["docs"]][:12])
quiet = [k for k in a if not na[k]["fired"]]; loud = [k for k in a if na[k]["fired"]]
mid = lambda x: sorted(x)[len(x) // 2] if x else 0
for name, ks in (("not touched", quiet), ("touched", loud)): print(f"one at a time, {name}: {len(ks)} notes, median ms {mid([a[k]['ms'] for k in ks]):.0f} -> {mid([na[k]['ms'] for k in ks]):.0f}, slowest {max([a[k]['ms'] for k in ks] or [0]):.0f} -> {max([na[k]['ms'] for k in ks] or [0]):.0f}")
rest = [[os.path.basename(f)[:-4], r["id"]] for f in glob.glob(f"{O}/../notes/*.csv") for r in csv.DictReader(open(f)) if (os.path.basename(f)[:-4], r["id"]) not in m]
json.dump(rest, open(f"{O}/rest.json", "w")); print(len(rest), "notes left")
P
echo "##### PART 1 DONE"
FULL_TEST_LIST="$O/rest.json" "${R[@]}" "$T" rest
"$PY" - "$O" <<'P'
import json, sys
O = sys.argv[1]; load = lambda t: {(x["set"], x["id"]): x for x in json.load(open(f"{O}/{t}.json"))}
r, f = load("rest"), load("first-new"); hit = [k for k in r if r[k]["fired"]]
print("the rest:", len(r), "notes, touched:", len(hit), "; not a page:", sum(x["code"] != 200 for x in r.values()), "; warnings:", sum(bool(x["log"]) for x in r.values()), "(first version", sum(bool(f[k]["log"]) for k in r), ")")
print("the rest, against the first version: other companies or another order in", sum(r[k]["docs"] != f[k]["docs"] for k in r), [(k, r[k]["typed"]) for k in r if r[k]["docs"] != f[k]["docs"]][:25])
for k in hit[:40]: print("  ", k, r[k]["typed"], r[k]["right"], f[k]["names"], "->", r[k]["names"])
json.dump(hit, open(f"{O}/hit.json", "w"))
P
