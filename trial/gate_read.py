"""python gate_read.py MAIN_CHECKOUT OUT.csv    Reads the saved notes with this checkout's prompt. Finished rows are kept. Prints counts only."""
import concurrent.futures as cf, csv, os, sys, threading
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "src"))
import anthropic
from datum import extract as x
E, OUT = Path(sys.argv[1]) / "evals", Path(sys.argv[2])
def load(path, note): return [(path.stem, r["case_id"], r[note]) for r in csv.DictReader(path.open(newline=""))]
notes = load(E / "synth_r1/sealed_notes.csv", "note") + load(E / "synth_r1/sealed2_notes.csv", "note") + load(E / "synth_panel.csv", "input_text") + load(ROOT / "pipeline/seeds/test_set.csv", "input_text")
done = {(r["set"], r["case_id"]) for r in csv.DictReader(OUT.open(newline=""))} if OUT.exists() else set()
client, lock, spent = anthropic.Anthropic(max_retries=6, timeout=60), threading.Lock(), [0.0]
class App:
    def __init__(self): self.messages = self
    def create(self, **k):
        r = client.messages.create(**k)
        with lock: spent[0] += (r.usage.input_tokens * .10 + r.usage.output_tokens * .50) / 1e6
        return r
F = ["set", "case_id", "business_name", "city", "street", "unit", "is_specific", "zip_code", "name_with_zip"]
new = not OUT.exists(); h = OUT.open("a", newline=""); w = csv.DictWriter(h, F)
if new: w.writeheader()
def go(n):
    if spent[0] > float(os.environ.get("LIMIT", "0.9")): return "limit"
    try: r = x.extract_fields(App(), n[2])
    except Exception as e: return type(e).__name__
    with lock: w.writerow({"set": n[0], "case_id": n[1], **r}); h.flush()
    return "read"
import collections
with cf.ThreadPoolExecutor(6) as p: print(len(notes), "notes,", len(done), "read before,", dict(collections.Counter(p.map(go, [n for n in notes if n[:2] not in done]))), f"${spent[0]:.2f}")
