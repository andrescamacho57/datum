"""python people.py    Invented notes on a person and their work: no word before the comma, "she", "he" or "does" may come back as the business (question Q40)."""
import csv, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "src"))
import anthropic
from datum import extract as x
client = anthropic.Anthropic(max_retries=6); kept = asked = 0; rows = list(csv.DictReader(open(Path(__file__).with_name("people.csv"))))
for r in rows:
    got = x.extract_fields(client, r["note"]); person = set(re.search(r"(\w+) (dellmere|vantreight|quilfern|brannock|harlowen|ostrova)", r["note"]).groups())
    bad = person & set(got["business_name"].lower().split()); kept += bool(bad); asked += not got["is_specific"]
    if bad: print(r["note"], "->", got)
print(len(rows), "notes, person kept in", kept, ", asked for more in", asked)
