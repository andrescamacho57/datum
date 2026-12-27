"""python trial/read.py OUT.csv TIMES VARIANT,VARIANT [group pattern]   Reads the trial notes with the real model and scores them. Stops at $LIMIT (default 0.60)."""
import re, collections, concurrent.futures as cf, csv, json, os, random, sys, threading
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT / "src"), str(ROOT / "trial")]
import anthropic
from datum import extract as x
from notes import NOTES
from variants import VARIANTS
out, times, names, only = sys.argv[1], int(sys.argv[2]), sys.argv[3].split(","), sys.argv[4] if len(sys.argv) > 4 else ""
client, lock, spent = anthropic.Anthropic(max_retries=4, timeout=60), threading.Lock(), [0.0]
class App:
    def __init__(self, v): self.v, self.raw, self.messages = VARIANTS[v], "", self
    def create(self, **k):
        prompt, shape = self.v; k["system"] = prompt; k["messages"] = [{"role": "user", "content": shape(k["messages"][0]["content"])}]
        r = client.messages.create(**k)
        with lock: spent[0] += (r.usage.input_tokens * .10 + r.usage.output_tokens * .50) / 1e6
        self.raw = next((b.text for b in r.content if b.type == "text"), ""); return r
plain = lambda s: "".join(ch for ch in s.lower() if ch.isalnum())
def judge(want, city, zip_code, got):
    asks = not (got["is_specific"] and got["business_name"].strip())
    if want is None: return "ok" if asks else "searched a description"
    if asks: return "asked, no name" if not got["business_name"].strip() else "asked, had the name"
    return "ok" if (plain(got["business_name"]), plain(got["city"]), got["zip_code"]) == (plain(want), plain(city), zip_code) else "read another way"
def old_way(app, note):
    fields = x.ask_model(app, note)
    return x.with_zip_and_unit(note, fields, x.typed_zip_code(note, fields["street"]))
def go(job):
    v, (group, note, want, city, z), n = job
    if spent[0] > float(os.environ.get("LIMIT", "0.60")): return None
    app = App(v)
    try: got = x.extract_fields(app, note) if v.startswith("strip") else old_way(app, note); verdict = judge(want, city, z, got)
    except Exception as e: verdict = "error " + type(e).__name__ + " " + str(e)[:60]
    return dict(variant=v, group=group, note=note, n=n, verdict=verdict, raw=app.raw)
jobs = [(v, note, n) for v in names for note in NOTES if re.match(only, note[0]) for n in range(times)]; random.Random(5).shuffle(jobs)
with cf.ThreadPoolExecutor(6) as pool: rows = [r for r in pool.map(go, jobs) if r]
w = csv.DictWriter(open(out, "w", newline=""), rows[0]); w.writeheader(); w.writerows(rows)
groups = list(dict.fromkeys(note[0] for note in NOTES if re.match(only, note[0])))
for v in names:
    print(f"\n## {v}")
    for g in groups:
        c = collections.Counter(r["verdict"] for r in rows if r["variant"] == v and r["group"] == g); print(f"  {g:16} {c.pop('ok', 0):4} right of {sum(c.values()) + sum(r['verdict'] == 'ok' for r in rows if r['variant'] == v and r['group'] == g)}   {dict(c)}")
    bad = collections.Counter((r["note"], r["verdict"]) for r in rows if r["variant"] == v and r["verdict"] != "ok")
    for (note, verdict), n in bad.most_common(45): print(f"    {n} x {note!r}: {verdict}: " + next(r["raw"] for r in rows if (r["variant"], r["note"], r["verdict"]) == (v, note, verdict))[:200])
print(f"\n{len(rows)} readings of {len(jobs)}, ${spent[0]:.2f}")
