"""read_two_businesses.py: ask the real model to read the notes that name a payer and a job site, and score each reading.

Why it exists: the tests never call the model, so they can't say whether the prompt of
src/datum/extract_two.py works. This does, on the invented notes of
tests/fixtures/two_businesses/notes.csv, each with the answer it should give. Every reply is
saved beside them, and tests/test_two_businesses.py replays the saved ones.

    python scripts/read_two_businesses.py

It needs ANTHROPIC_API_KEY and makes one paid call per note, about $0.01 for all of them.
"""

import csv
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
FOLDER = ROOT / "tests" / "fixtures" / "two_businesses"
FIELDS = {"name": "business_name", "street": "street", "city": "city", "zip": "zip_code"}


def differs(row: dict, read: dict) -> list[str]:
    """What the reading gives another way than the answer, capitals and punctuation aside."""
    def plain(text):
        return " ".join(re.findall(r"[a-z0-9]+", text.lower()))
    parts = {"payer": read.get("payer", {}), "site": read.get("job_site", {})}
    return [f"{part}_{short}: {parts[part].get(field, '')!r} and not {row[f'{part}_{short}']!r}"
            for part in parts for short, field in FIELDS.items() if plain(parts[part].get(field, "")) != plain(row[f"{part}_{short}"])]


def main() -> int:
    import anthropic

    from datum.extract_two import extract_note

    client, replies = anthropic.Anthropic(), {}

    def ask(row):
        class Kept:                         # hands the call on, and keeps the text of the reply
            messages = None

            def create(self, **request):
                response = client.messages.create(**request)
                replies[row["case"]] = next((block.text for block in response.content if block.type == "text"), "")
                return response
        kept = Kept()
        kept.messages = kept
        return differs(row, extract_note(kept, row["note"]))

    rows = list(csv.DictReader((FOLDER / "notes.csv").open(newline="")))
    with ThreadPoolExecutor(4) as pool:
        wrong = list(pool.map(ask, rows))
    for row, faults in zip(rows, wrong):
        if faults:
            print(f"{row['case']}. {row['note']}\n     " + "\n     ".join(faults))
    print(f"{sum(not faults for faults in wrong)} of {len(rows)} notes read as they should be")
    (FOLDER / "replies.json").write_text(json.dumps({row["case"]: json.loads(replies[row["case"]]) for row in rows}, indent=1, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
