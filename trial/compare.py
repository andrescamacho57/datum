"""python compare.py OUT BEFORE AFTER    Counts per set and the notes that got worse, better or changed."""
import collections, json, sys
OUT, b, a = sys.argv[1:4]
load = lambda t: {(x["set"], x["id"]): x for x in json.load(open(f"{OUT}/{t}.json"))}
if sys.argv[4:] == ["touched"]:
    A = load(a); rest = [k for k in A if not A[k]["fired"] and k[0] != "known"]
    keys = [k for k in A if A[k]["fired"] or k[0] == "known"] + rest[::5]
    json.dump(keys, open(f"{OUT}/touched.json", "w")); print(len(A), "notes searched;", len(A) - len(rest), "touched by the rule:", dict(collections.Counter("+".join(x["fired"]) for x in A.values())), "; main searches", len(keys)); sys.exit()
B, A = load(b), load(a)
quiet = [k for k in B if not A[k]["fired"] and (B[k]["docs"] != A[k]["docs"] or B[k]["title"] != A[k]["title"])]
print("notes the rule did not touch that still changed:", len(quiet), quiet[:10])
A = {k: A[k] for k in B}
if sys.argv[4:] == ["need"]:
    keys = [k for k in B if k[0] == "known" or B[k]["docs"] != A[k]["docs"] or B[k]["title"] != A[k]["title"] or B[k]["log"] or A[k]["log"] or A[k]["code"] != 200]
    json.dump(keys, open(f"{OUT}/need.json", "w")); print(len(keys), "notes to search again, one at a time"); sys.exit()
import os
for X, t in ((B, b), (A, a)):
    if os.path.exists(f"{OUT}/{t}-again.json"):
        ms = {k: X[k]["ms"] for k in X}; X.update(load(t + "-again"))
        for k in X: X[k]["ms"] = ms[k]
first = lambda x: bool(x["docs"]) and x["docs"][0] in x["right"]
five = lambda x: bool(set(x["docs"][:5]) & set(x["right"]))
print(f"\n##### {b} -> {a}")
W = []; G = []; C = []
for s in sorted({k[0] for k in B}):
    ks = [k for k in B if k[0] == s and B[k]["right"]]
    w = [k for k in ks if first(B[k]) > first(A[k]) or five(B[k]) > five(A[k]) or A[k]["code"] != 200]; g = [k for k in ks if first(A[k]) > first(B[k]) or five(A[k]) > five(B[k])]
    ch = [k for k in B if k[0] == s and (B[k]["docs"] != A[k]["docs"] or B[k]["title"] != A[k]["title"])]
    W += w; G += g; C += [k for k in ch if k not in w and k not in g]
    med = lambda X: sorted(X[k]["ms"] for k in B if k[0] == s)[len([k for k in B if k[0] == s]) // 2]
    print(f"{s:28} {len(ks):5} with an answer | first {sum(first(B[k]) for k in ks)} -> {sum(first(A[k]) for k in ks)} | five {sum(five(B[k]) for k in ks)} -> {sum(five(A[k]) for k in ks)} | worse {len(w)} better {len(g)} changed {len(ch)} | warnings {sum(bool(B[k]['log']) for k in ks)} -> {sum(bool(A[k]['log']) for k in ks)} | ms {med(B):.0f} -> {med(A):.0f}")
def show(t, ks, n):
    print(f"\n{t}: {len(ks)}")
    seen = collections.Counter()
    for k in ks:
        seen[k[0]] += 1
        if seen[k[0]] <= n: print(f"  {k[0]} \"{B[k]['typed']}\" right {B[k]['right'][:3]} | {B[k]['title']} {B[k]['names'][:3]} -> {A[k]['title']} {A[k]['names'][:3]}")
show("WORSE", W, 40); show("BETTER", G, 12); show("CHANGED", C, 8)
print("\nKNOWN")
for k in sorted((k for k in B if k[0] == "known"), key=lambda k: int(k[1][1:])): print(f"  {B[k]['typed']}: {B[k]['title']} {B[k]['names']} -> {A[k]['title']} {A[k]['names']}")
