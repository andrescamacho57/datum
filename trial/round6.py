"""python round6.py read FULL_TEST_NOTES_DIR OUT.csv | python round6.py score OUT.csv
Only notes of one word, or one word and a ZIP code: the only ones this change touches. Three ways: today (as typed), quoted (in quotation marks), alone (this checkout: the word alone in quotation marks)."""
import collections, concurrent.futures as cf, csv, glob, os, random, sys, threading
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT / "src"), str(ROOT / "trial")]
from datum import extract as x
F = ["set", "case_id", "note", "way", "n", "want", "right", "business_name", "city", "street", "unit", "is_specific", "zip_code", "name_with_zip"]
TRADES = "plumber Painter Locksmith landscaper Contractor electrician Roofer handyman mechanic Bakery restaurant Dentist welder carpenter Florist Barber".split()
def lone(note): return x.lone_word(note)[0]
def notes(folder):
    from notes import NOTES
    for g, note, want, city, z in NOTES:
        if lone(note) and g != "describes": yield "brands: " + g, note, note, want, "", 2
    for i, t in enumerate(TRADES): z = ("32259", "33133", "33602")[i % 3]; yield "trade and ZIP", t, f"{t} {z}", "", "", 2
    seen = set()
    for f in sorted(glob.glob(folder + "/*.csv")):
        name = Path(f).stem; rows = [r for r in csv.DictReader(open(f, newline="")) if lone(r["typed"]) and r["right"]]
        for r in rows[::2 if name.startswith("chain") else 1]:
            if r["typed"].lower() not in seen: seen.add(r["typed"].lower()); yield "saved: " + name, r["id"], r["typed"], None, r["right"], 1
def read(folder, out):
    import anthropic
    client, lock, spent = anthropic.Anthropic(max_retries=6, timeout=60), threading.Lock(), [0.0]
    class App:
        def __init__(self, note, way): self.note, self.way, self.messages = note, way, self
        def create(self, **k):
            if self.way != "alone": k["messages"] = [{"role": "user", "content": self.note if self.way == "today" else f'"{self.note}"'}]
            r = client.messages.create(**k)
            with lock: spent[0] += (r.usage.input_tokens * .10 + r.usage.output_tokens * .50) / 1e6
            return r
    def go(job):
        (s, i, note, want, right, _), way, n = job
        if spent[0] > float(os.environ.get("LIMIT", "0.6")): return None
        app = App(note, way)
        if way == "alone": got = x.extract_fields(app, note)
        else: fields = x.ask_model(app, note); got = x.with_zip_and_unit(note, fields, x.typed_zip_code(note, fields["street"]))
        return {"set": s, "case_id": i, "note": note, "way": way, "n": n, "want": want or "", "right": right, **got}
    jobs = [(row, way, n) for row in notes(folder) for way in ("today", "quoted", "alone") for n in range(row[5])]; random.Random(3).shuffle(jobs)
    with cf.ThreadPoolExecutor(6) as pool: rows = [r for r in pool.map(go, jobs) if r]
    w = csv.DictWriter(open(out, "w", newline=""), F); w.writeheader(); w.writerows(rows); print(len(rows), "of", len(jobs), f"${spent[0]:.2f}")
plain = lambda s: "".join(c for c in s.lower() if c.isalnum())
def score(path):
    from multiprocessing import get_context
    from gate_score import one, start
    rows = list(csv.DictReader(open(path, newline=""))); named = lambda r: r["is_specific"] == "True" and r["business_name"].strip() != ""
    for s in dict.fromkeys(sorted(r["set"] for r in rows if not r["set"].startswith("saved"))):
        for way in ("today", "quoted", "alone"):
            R = [r for r in rows if r["set"] == s and r["way"] == way]
            good = (lambda r: not named(r)) if s.startswith("trade") else (lambda r: named(r) and plain(r["business_name"]) == plain(r["want"]) and not r["city"] and not r["street"])
            print(f"{s:28} {way:7} {sum(map(good, R))} of {len(R)} right", dict(collections.Counter(r["note"] for r in R if not good(r))))
    saved = [r for r in rows if r["set"].startswith("saved")]; key = lambda r: tuple(r[f] for f in F[7:]); kinds = list({key(r): r for r in saved}.values())
    with get_context("spawn").Pool(4, start) as pool: page = dict(zip(map(key, kinds), pool.map(one, kinds, chunksize=4)))
    place = {}
    for r in saved: docs, ok = page[key(r)]["docs"], r["right"].split(";"); place[r["set"], r["case_id"], r["way"]] = next((i for i, d in enumerate(docs, 1) if d in ok), 99), r, page[key(r)]
    for s in dict.fromkeys(r["set"] for r in sorted(saved, key=lambda r: r["set"])):
        for way in ("today", "quoted", "alone"):
            P = [v for k, v in place.items() if k[0] == s and k[2] == way]; print(f"{s:16} {way:7} {len(P)} notes, first {sum(p == 1 for p, *_ in P)}, first five {sum(p <= 5 for p, *_ in P)}, asked {sum(q['asked'] for *_, q in P)}, warnings {sum(bool(q['log']) for *_, q in P)}")
    for way in ("quoted", "alone"):
        for (s, i, w), (p, r, q) in place.items():
            if w == way:
                b, old, _ = place[s, i, "today"]
                if (p == 1) != (b == 1) or (p <= 5) != (b <= 5): print(way, "WORSE " if p > b else "better", s, i, repr(r["note"]), "place", b, "->", p, "| read", [old[f] for f in F[7:]], "->", [r[f] for f in F[7:]])
if __name__ == "__main__": read(*sys.argv[2:4]) if sys.argv[1] == "read" else score(sys.argv[2])
