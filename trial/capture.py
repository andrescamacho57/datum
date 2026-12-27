"""Captures the replies of note_place_replies.json again with this checkout's call. python capture.py CHECKOUT NOTES.txt OUT.json"""
import datetime, hashlib, json, sys
sys.path.insert(0, sys.argv[1] + "/src")
import anthropic
from datum import extract
client = anthropic.Anthropic(); real = client.messages.create; rows, now = [], [""]
class Kept:
    messages = None
    def create(self, **k):
        r = real(**k); rows.append({"note": now[0], "stop_reason": r.stop_reason, "reply_text": next(b.text for b in r.content if b.type == "text")}); return r
c = Kept(); c.messages = c
for note in [l.strip() for l in open(sys.argv[2]) if l.strip()]:
    now[0] = note; extract.ask_model(c, note)
json.dump({"captured_on": datetime.date.today().isoformat(), "model": extract.MODEL, "effort": extract.EFFORT, "prompt_sha256": hashlib.sha256(extract.SYSTEM_PROMPT.encode()).hexdigest(), "replies": rows}, open(sys.argv[3], "w"), indent=1)
print(len(rows), "replies")
