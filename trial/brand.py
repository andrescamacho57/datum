"""python brand.py OUT need|again|report"""
import collections, json, random, sys
O, step = sys.argv[1:3]
load = lambda t: {(x["set"], x["id"]): x for x in json.load(open(f"{O}/{t}.json"))}
N = load("new"); fired = [k for k in N if N[k]["kind"] == "brand"]
if step == "need":
    rest = [k for k in N if k not in set(fired) and k[0] != "known"]
    json.dump(fired + [k for k in N if k[0] == "known"] + rest[::3], open(f"{O}/need.json", "w")); print(len(N), "searches,", len(fired), "with the brand box"); sys.exit()
M = load("main"); differ = lambda a, b: a["docs"] != b["docs"] or a["code"] != b["code"]
if step == "again":
    keys = [k for k in M if differ(M[k], N[k]) or M[k]["log"] or N[k]["log"]][:200] + [k for k in fired if k in M][:80] + [k for k in M if k not in set(fired)][:80]
    json.dump(list(dict.fromkeys(keys)), open(f"{O}/again.json", "w")); sys.exit()
A, B = load("main-again"), load("new-again")
print("not a page:", sum(x["code"] != 200 for x in N.values()), "| warnings", collections.Counter(l for x in N.values() for l in x["log"]).most_common(5))
bad = [k for k in A if differ(A[k], B[k])]
print("LIST differs from main, all workers:", sum(differ(M[k], N[k]) for k in M), "of", len(M), "| one at a time:", len(bad), "of", len(A))
for k in bad[:20]: print("  CHANGED", k, N[k]["typed"], A[k]["names"][:3], "->", B[k]["names"][:3])
mid = lambda x: sorted(x)[len(x) // 2] if x else 0
for name, ks in (("box", [k for k in A if B[k]["kind"] == "brand"]), ("no box", [k for k in A if B[k]["kind"] != "brand"])): print(f"one at a time, {name}: {len(ks)}, median ms {mid([A[k]['ms'] for k in ks]):.0f} -> {mid([B[k]['ms'] for k in ks]):.0f}")
print("rows opened", sum(N[k]["opened"] for k in N))
for s in sorted({k[0] for k in N}):
    ks = [k for k in N if k[0] == s and N[k]["right"]]; f = [k for k in ks if N[k]["kind"] == "brand"]; right = lambda k: set(N[k]["right"])
    inbox = lambda k: any(d in right(k) for d, *_ in N[k]["rows"]); top = lambda k: bool(N[k]["docs"]) and N[k]["docs"][0] in right(k); five = lambda k: bool(right(k) & set(N[k]["docs"][:5]))
    print(f"{s}: {len(ks)} with an answer, first on the list {sum(map(top, ks))}, on it {sum(map(five, ks))} | {len(f)} boxes: right company in the box {sum(map(inbox, f))}; of these not first on the list {sum(inbox(k) and not top(k) for k in f)}, not on the list at all {sum(inbox(k) and not five(k) for k in f)} | list right first and the box WITHOUT it {sum(top(k) and not inbox(k) for k in f)}, list right first, box has it {sum(top(k) and inbox(k) for k in f)}")
    print("   right company visible before the fold", sum(bool(set(N[k]["seen"]) & right(k)) for k in f), "| boxes with fewer than two companies", sum(len(set(N[k]["seen"])) < 2 for k in f))
    for k in [k for k in f if top(k) and not inbox(k)][:12]: print("   LIST RIGHT, BOX WITHOUT IT", repr(N[k]["typed"]), "right", N[k]["names"][0], "| box", [r[2][:110] for r in N[k]["rows"][:4]])
print("rows per box", collections.Counter(len(N[k]["rows"]) for k in fired).most_common(12), "| rows without a company", sum(not r[1] for k in fired for r in N[k]["rows"]), "of", sum(len(N[k]["rows"]) for k in fired))
print("KNOWN")
for k in sorted(k for k in N if k[0] == "known"): print("  ", N[k]["typed"], "|", N[k]["kind"], [r[2] for r in N[k]["rows"]][:8], "| list", N[k]["names"][:5])
random.seed(1); print("25 boxes at random")
for k in random.sample(fired, min(12, len(fired))): print("  ", repr(N[k]["typed"]), N[k]["title"], "|", [r[2][:120] for r in N[k]["rows"][:6]], "| list", N[k]["names"][:3])
