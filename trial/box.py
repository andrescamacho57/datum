"""python box.py OUT need|again|report    The box above the list: which searches show one, whether the list under it changed, and whom the box names."""
import collections, json, sys
O, step = sys.argv[1:3]
load = lambda t: {(x["set"], x["id"]): x for x in json.load(open(f"{O}/{t}.json"))}
N = load("new")
if step == "need":
    rest = [k for k in N if not N[k]["fired"] and k[0] != "known"]
    keys = [k for k in N if N[k]["fired"] or k[0] == "known"] + rest[::4]
    json.dump(keys, open(f"{O}/need.json", "w")); print(len(N), "searches,", sum(bool(x["fired"]) for x in N.values()), "with a box;", len(keys), "to search on main too"); sys.exit()
M = load("main")
differ = lambda a, b: a["docs"] != b["docs"] or a["code"] != b["code"]
if step == "again":
    shown = [k for k in M if N[k]["fired"]]; plain = [k for k in M if not N[k]["fired"] and not differ(M[k], N[k])]
    keys = [k for k in M if differ(M[k], N[k]) or M[k]["log"] or N[k]["log"]] + shown[:60] + plain[::max(1, len(plain) // 150)][:150]
    keys = list(dict.fromkeys(keys)); json.dump(keys, open(f"{O}/again.json", "w")); print(len(keys), "to search again, one at a time"); sys.exit()
A, B = load("main-again"), load("new-again")
bad = [k for k in A if differ(A[k], B[k])]
print("not a page:", sum(x["code"] != 200 for x in N.values()), "| warnings in", sum(bool(x["log"]) for x in N.values()), "searches", collections.Counter(line for x in N.values() for line in x["log"]).most_common(5))
print("the LIST differs from main, all workers:", sum(differ(M[k], N[k]) for k in M), "of", len(M), "| one at a time:", len(bad), "of", len(A))
for k in bad: print("  LIST CHANGED", k, repr(N[k]["typed"]), A[k]["names"], "->", B[k]["names"])
mid = lambda x: sorted(x)[len(x) // 2] if x else 0
for name, ks in (("with a box", [k for k in A if N[k]["fired"]]), ("without", [k for k in A if not N[k]["fired"]])):
    print(f"one at a time, {name}: {len(ks)} searches, median ms {mid([A[k]['ms'] for k in ks]):.0f} -> {mid([B[k]['ms'] for k in ks]):.0f}, slowest {max([A[k]['ms'] for k in ks] or [0]):.0f} -> {max([B[k]['ms'] for k in ks] or [0]):.0f}")
box = [k for k in N if N[k]["fired"]]; judged = [k for k in box if N[k]["right"]]
first = lambda x: bool(x["docs"]) and x["docs"][0] in x["right"]
print(len(box), "searches with a box,", len(judged), "with a known answer")
print("  the box names the right company:", sum(N[k]["box"] in N[k]["right"] for k in judged), "| of these the list had it first:", sum(N[k]["box"] in N[k]["right"] and first(N[k]) for k in judged), "| not among the five:", sum(N[k]["box"] in N[k]["right"] and not set(N[k]["docs"][:5]) & set(N[k]["right"]) for k in judged))
wrong = [k for k in judged if N[k]["box"] not in N[k]["right"]]
lost = [k for k in wrong if first(N[k])]
print("  the box names another company:", len(wrong), "| WORSE, the list has the right one first and the box stands above it:", len(lost))
for k in lost + [k for k in wrong if k not in lost]: print("   ", "WORSE" if k in lost else "other", k, repr(N[k]["typed"]), "right", N[k]["right"][:2], "| list", N[k]["names"][:3], "| box", N[k]["in_box"][:260])
print("per set:", dict(collections.Counter(k[0] for k in box)))
print("KNOWN")
for k in sorted(k for k in N if k[0] == "known"): print("  ", N[k]["typed"], "|", N[k]["title"], "| box:", N[k]["in_box"][:200], "| list", N[k]["names"][:3])
print("20 boxes with no known answer")
for k in [k for k in box if not N[k]["right"] and k[0] != "known"][:20]: print("  ", repr(N[k]["typed"]), "|", N[k]["in_box"][:200], "| list", N[k]["names"][:2])
