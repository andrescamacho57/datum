"""read_brands.py: ask the real model to read one-word brands, and score each reading.

Why it exists: "Target 32259" once lost the word Target, and the app asked for a business name.
The model does that only now and then, so each note is read several times. The tests never call
the model. The notes are in tests/fixtures/one_word_brands/notes.csv.

    python scripts/read_brands.py          # five times each
    python scripts/read_brands.py 1        # once each

It needs ANTHROPIC_API_KEY. Every reading is a paid call, about $0.08 for five times.
"""

import csv
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
NOTES = ROOT / "tests" / "fixtures" / "one_word_brands" / "notes.csv"


def fault(row: dict, read: dict) -> str:
    """What is wrong with a reading, or "" when it is right. Capitals and punctuation don't count, but for a quotation mark that code put around the note."""
    def plain(text):
        return "".join(letter for letter in text.lower() if letter.isalnum())
    named = bool(read["is_specific"] and read["business_name"].strip())
    if not row["business_name"]:
        return f"searched as {read['business_name']!r}" if named else ""
    if not named:
        return "asked for a name"
    fields = ("business_name", "city", "zip_code")
    right = all(plain(read[field]) == plain(row[field]) for field in fields) and not read["street"] and '"' not in read["business_name"]
    return "" if right else "read as " + ", ".join(repr(read[field]) for field in (*fields, "street"))


def main(times: int = 5) -> int:
    import anthropic

    from datum.extract import extract_fields

    client = anthropic.Anthropic()
    with NOTES.open(newline="") as file:
        rows = [row for row in csv.DictReader(file) for _ in range(times)]
    with ThreadPoolExecutor(4) as pool:
        faults = list(pool.map(lambda row: fault(row, extract_fields(client, row["note"])), rows))
    read, right = Counter(row["kind"] for row in rows), Counter(row["kind"] for row, wrong in zip(rows, faults) if not wrong)
    for kind in read:
        print(f"{right[kind]} of {read[kind]} right: {kind}")
    for (note, wrong), count in Counter((row["note"], wrong) for row, wrong in zip(rows, faults) if wrong).items():
        print(f"  {count} of {times}  {note}: {wrong}")
    return 0


if __name__ == "__main__":
    sys.exit(main(*map(int, sys.argv[1:2])))
