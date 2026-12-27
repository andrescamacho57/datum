"""python trial/shops.py OUT ROOT: opens the page of every location in every brand box of OUT/new.json (main's run). Reads datum_dev only."""
import collections, html, json, re, sys, time
O, ROOT = sys.argv[1:3]
sys.argv = ["run.py", "", "", ROOT, ""]
sys.path.insert(0, ROOT + "/trial")
import run
run.start(); S = run.S; words = run.words
jobs = [x for x in json.load(open(f"{O}/new.json")) if x["kind"] == "brand"]
notes = {}
import csv, glob
for f in glob.glob(f"{O}/notes/*.csv"):
    for r in csv.DictReader(open(f)): notes[(f.split("/")[-1][:-4], r["id"])] = r
made, ms, seen = [], [], set()
for x in jobs:
    r = notes.get((x["set"], x["id"]))
    if not r: print("no note", x["set"], x["id"]); continue
    S["read"] = dict(business_name=r["name"], city=r["city"], street=r["street"], zip_code=r["zip_code"], name_with_zip=r.get("name_with_zip", ""), is_specific=True)
    if (key := tuple(S["read"].items())) in seen: continue
    seen.add(key); S["log"].clear()
    page = S["page"].post("/search", data={"note": "a note"}).text
    for link in re.findall(r'href="(/location\?from=[^"]*at=b\d+)"', page):
        began = time.perf_counter(); got = S["page"].get(html.unescape(link)); ms.append((time.perf_counter() - began) * 1000); t = got.text
        cards = re.findall(r"<article>.*?</article>", t, re.S)
        reports = [S["page"].get(html.unescape(re.search(r'href="(/company/[^"]+)"', c)[1])).status_code for c in cards]
        ties = ["address" if "Gave the state" in c else "other" if "record of another" in c else "record" for c in cards]
        made.append(dict(typed=x["typed"], code=got.status_code, street=words(re.search(r"<h1.*?</h1>", t, re.S)[0]), name=words((re.search(r"On record as.*?</p>", t, re.S) or [""])[0]), ties=ties, reports=reports,
                         names=[words(re.search(r"<h3.*?</h3>", c, re.S)[0]) for c in cards], why=[words(re.search(r"</h3>.*?<dl", c, re.S)[0])[:260] for c in cards], log=list(S["log"])))
json.dump(made, open(f"{O}/shops.json", "w"), indent=1)
C = collections.Counter
print(len(seen), "searches,", len(made), "locations | codes", C(m["code"] for m in made), "| reports", C(c for m in made for c in m["reports"]), "| warnings", C(l for m in made for l in m["log"]).most_common(4))
print("ties", C(tuple(m["ties"]) for m in made).most_common())
ms.sort(); print(f"page ms median {ms[len(ms)//2]:.0f}, 95th {ms[int(len(ms)*.95)]:.0f}, most {ms[-1]:.0f}")
print("LOCAL COMPANY AT THE ADDRESS, each location once")
for m in {(m["street"], tuple(m["names"])): m for m in made if "address" in m["ties"]}.values(): print("  ", m["typed"], "|", m["street"], "|", m["name"], "|", list(zip(m["names"], m["ties"])), "|", m["why"][0][:200])
print("KNOWN")
for m in made:
    if re.search("v pizza|chick-fil-a", m["typed"], re.I) and "32259" in m["typed"]: print("  ", m["typed"], "|", m["street"], "|", m["name"], list(zip(m["names"], m["ties"])))
print("20 without a company")
for m in [m for m in made if "other" in m["ties"]][::max(1, sum("other" in m["ties"] for m in made) // 20)]: print("  ", m["typed"], "|", m["street"], "|", m["name"], m["names"])
