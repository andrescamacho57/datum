"""evals/extract_eval.py: score the extraction step on the synthetic notes of leg G1, with plain code and no model (leg G2).

    python -m evals.extract_eval                                   # the 1,000 cases, then the panel
    python -m evals.extract_eval --cases FILE --extracted FILE     # one file of notes and what a prompt read from each
    python -m evals.extract_eval --examples 0                      # the counts only, with no note printed

The extraction step is the one call to the Claude API in a search: src/datum/extract.py turns a
contractor's note into a business name, a city and a street. evals/synth_run.py scores the SEARCH on
what that step returned. This script scores the step itself, one note at a time, by comparing the words
of the note with the words of the fields that came back. Nothing here calls a model or opens a
database (working rule W10), so the same files and the same prompt text always give the same numbers.

It reads a file of cases (evals/synth_build.py wrote it), the saved extraction of each case, and the
answer key evals/synth_companies.csv, which says what kind of note each one is and which company it
was written for. It prints four measures for each style of note:

    no business name   the note names a business, and the app would not search it by name: the name came
                       back empty, or the step marked the note as naming no specific business. A
                       placeholder in angle brackets, such as <UNKNOWN>, counts as an empty name. That is
                       the one place where this differs from the app, which would search a placeholder's
                       letters as a name if the step also called the note specific
    a word not typed   the business name holds a word that is neither in the note nor an expansion the
                       prompt documents (it writes those as `grp -> Group`). A corrected spelling counts
    a typed word       a word of the note reached none of the three fields. Code cannot tell a place from
    dropped            another word, so every dropped word counts except AND and THE, which the search does not
                       test, and the company's city is counted apart
    a street in the    the note is an address and nothing else, and a business name came back
    name

Under the table it lists the most common failure patterns, each with a few notes as examples. The
examples hold real company names and real addresses that nobody has checked, so the output is saved to
evals/synth_extract_eval.md, which git ignores, and a leg report quotes it only where no address and no
person's name is shown. Pass --examples 0 to print counts alone.
"""

import argparse                             # reads the file names from the command line
import csv                                  # reads the cases, the extraction and the key
import re                                   # finds the `abbreviation -> Expansion` pairs in a prompt
import sys                                  # the import path, and the exit code
from collections import Counter             # counts the failure patterns
from dataclasses import dataclass           # writes __init__ and friends for a class of plain fields
from pathlib import Path                    # file paths that work on any operating system

REPO_ROOT = Path(__file__).resolve().parents[1]            # this file is evals/extract_eval.py → go up 1 folder to the repo root
sys.path.insert(0, str(REPO_ROOT / "src"))                 # so `import datum.search` works when this is run as python -m evals.extract_eval
sys.path.insert(0, str(REPO_ROOT))                         # and so does `import evals.synth_run`

from datum.search import FILLER_WORDS, name_key, search_kind  # noqa: E402  (the path lines above have to come first)
from evals.synth_build import CASES, COMPANIES, PANEL_CASES, STYLES  # noqa: E402
from evals.synth_run import ADDRESS_STYLES, EXTRACTED, PANEL_EXTRACTED  # noqa: E402

SAVED = REPO_ROOT / "evals" / "synth_extract_eval.md"      # where the printed lines are saved. The name matches evals/synth_*.md, which git ignores
ARROW = re.compile(r"([A-Za-z]+) -> ([A-Z][A-Za-z]*(?: [A-Z][A-Za-z]*)*)")
# How a prompt documents an expansion: a bare short form, an arrow and the words it becomes, as in `grp -> Group` or
# `AC -> Air Conditioning`. An EXAMPLE in a prompt is written in quotes ("harbor 9" -> Harbor 9), and the quote keeps it from matching.
PATTERNS = {                                # every failure pattern this script can find, in the order the note travels
    "no_name": "the note names a business, and the business name came back empty or as a placeholder",
    "not_specific": "the note names a business, a name came back, and the step marked it as naming no specific business",
    "street_for_a_name": "the note names a business, and a street came back",
    "street_in_name": "the note is an address and nothing else, and a business name came back",
    "address_not_usable": "the note is an address, and no street came back that begins with a house number, so the app would ask",
    "street_respelled": "the street came back with a word that was not typed",
    "respelled_to_registered": "a typed word came back respelled, as a word the company's registered or trade name holds",
    "respelled_to_other": "a typed word came back respelled, as a word the company's names do not hold",
    "expanded_to_registered": "a short form the prompt does not document came back expanded, to a word the company's names hold",
    "expanded_to_other": "a short form the prompt does not document came back expanded, to a word the company's names do not hold",
    "split_or_joined": "one typed word came back as two, or two came back as one",
    "invented_word": "the business name holds a word that no typed word accounts for",
    "city_dropped": "the note holds the company's principal city, and a word of it reached no field",
    "city_left_in_name": "the note holds the company's principal city, which is no part of its names, and it came back inside the business name",
    "city_not_typed": "a city came back that was not typed and is not the company's principal city",
    "name_word_as_city": "a word of the company's own name came back as the city, and that city is not its principal city",
    "number_or_letter_dropped": "a typed number or single letter reached no field",
    "word_dropped": "another typed word reached no field",
}
NAME_MISSING = ("no_name", "not_specific")                 # the patterns behind each of the four measures
WORD_NOT_TYPED = ("respelled_to_registered", "respelled_to_other", "expanded_to_registered", "expanded_to_other", "split_or_joined", "invented_word")
WORD_DROPPED = ("city_dropped", "number_or_letter_dropped", "word_dropped")
STREET_IN_NAME = ("street_in_name",)


def documented_expansions(prompt: str) -> dict[str, tuple[str, ...]]:
    """The short forms a prompt tells the model to expand, each with the words it becomes: {"GRP": ("GROUP",), "AC": ("AIR", "CONDITIONING")}."""
    return {name_key(short): tuple(name_key(full).split()) for short, full in ARROW.findall(prompt)}


def edit_distance(left: str, right: str) -> int:
    """How many single-letter slips turn one word into the other: a letter added, left out or replaced, or two neighbors swapped."""
    previous_row, row = None, list(range(len(right) + 1))
    for i, a in enumerate(left, start=1):
        before_previous, previous_row, row = previous_row, row, [i]
        for j, b in enumerate(right, start=1):
            best = min(previous_row[j] + 1, row[j - 1] + 1, previous_row[j - 1] + (a != b))
            if before_previous is not None and j > 1 and a == right[j - 2] and left[i - 2] == b:
                best = min(best, before_previous[j - 2] + 1)       # two neighbors swapped count as one slip, as in "roofnig"
            row.append(best)
    return row[-1]


def respelled(typed: str, returned: str) -> bool:
    """True when the returned word is the typed word with one or two slips mended. A word of three letters or fewer is never taken for a respelling."""
    return min(len(typed), len(returned)) >= 4 and edit_distance(typed, returned) <= 2


def shortened(typed: str, returned: str) -> bool:
    """True when the typed word is a short form of the returned one: the same first letter, and its letters in order inside it ("svcs" and SERVICES)."""
    if len(typed) < 2 or len(typed) >= len(returned) or typed[0] != returned[0]:
        return False
    letters = iter(returned)
    return all(letter in letters for letter in typed)              # `in` on an iterator reads forward, so the order of the letters is kept


@dataclass(frozen=True)                     # frozen = fields can't change after creation
class Reading:
    """One note, what the extraction step returned for it, and the failure patterns found in that."""

    case_id: str
    style: str
    note: str
    business_name: str
    city: str
    street: str
    is_specific: bool
    expected_name: str
    patterns: tuple[str, ...]

    def has(self, wanted: tuple[str, ...]) -> bool:
        """True when the reading shows at least one of the patterns asked about."""
        return any(pattern in self.patterns for pattern in wanted)


def find_patterns(note: str, fields: dict, address_note: bool, expected_name: str, trade_name: str, principal_city: str,
                  documented: dict[str, tuple[str, ...]]) -> tuple[str, ...]:
    """The failure patterns of one extraction, as keys of PATTERNS, in that dict's order.

    Everything is compared as the search compares it: in capitals, with anything that is not a letter
    or a digit read as a space (datum.search.name_key). The work is one account of where each typed
    word went. A returned word that was not typed is explained by a typed word that reached no field,
    when one fits: a documented expansion, a split or a join, a respelling, or a short form. What is
    left over on the returned side was invented, and what is left over on the typed side was dropped.
    """
    raw_name = fields["business_name"].strip()
    placeholder = raw_name.startswith("<") and raw_name.endswith(">")     # prompt v3 often answers "<UNKNOWN>" where it has no name
    typed = name_key(note).split()
    name = [] if placeholder else name_key(raw_name).split()
    city, street = name_key(fields["city"]).split(), name_key(fields["street"]).split()
    company_words = set(name_key(expected_name).split()) | set(name_key(trade_name).split())
    city_words = name_key(principal_city).split()
    found = set()

    kind = search_kind("" if placeholder else raw_name, fields["street"], fields["is_specific"])
    # The app's own choice, with one difference: a placeholder is read as no name. The app would search "<UNKNOWN>" as a name
    # when the step also calls the note specific, and that search could find nothing the contractor meant.
    if address_note:
        if name:
            found.add("street_in_name")
        if kind == "ask":
            found.add("address_not_usable")
    else:
        if kind != "name":
            found.add("not_specific" if name else "no_name")
        if street:
            found.add("street_for_a_name")

    returned = name + city + street
    lost = [word for word in typed if word not in returned]                # typed words that reached no field as typed
    new_name = [word for word in name if word not in typed]                # returned words that were not typed, field by field
    new_city = [word for word in city if word not in typed]
    new_street = [word for word in street if word not in typed]

    for word in typed:                                                     # 1. an expansion the prompt documents explains its words, and is no failure
        expansion = documented.get(word)
        if expansion and all(part in returned for part in expansion):
            if word in lost:                                               # not when the word is still there, as in boca -> Boca Raton
                lost.remove(word)
            new_name = [w for w in new_name if w not in expansion]
            new_city = [w for w in new_city if w not in expansion]

    for word in list(lost):                                                # 2. one typed word that came back as two neighbors ("quartzline" as QUARTZ LINE)
        for first, second in zip(name, name[1:]):
            if first in new_name and second in new_name and (first + second == word or respelled(word, first + second)):
                found.add("split_or_joined")
                lost.remove(word)
                new_name.remove(first)
                new_name.remove(second)
                break
    for first, second in zip(typed, typed[1:]):                            # and two typed neighbors that came back as one word
        if first in lost and second in lost and first + second in new_name:
            found.add("split_or_joined")
            lost.remove(first)
            lost.remove(second)
            new_name.remove(first + second)

    def explain(new_words: list[str], field: str) -> list[str]:
        """Pair each new word of one field with a lost typed word it respells or lengthens, and return the new words nothing explains."""
        unexplained = []
        for word in new_words:
            source = next((t for t in lost if respelled(t, word)), None) or next((t for t in lost if shortened(t, word)), None)
            if source is None:
                unexplained.append(word)
                continue
            lost.remove(source)
            if field == "name":
                where = "registered" if word in company_words else "other"
                found.add(f"respelled_to_{where}" if respelled(source, word) else f"expanded_to_{where}")
            elif field == "street":
                found.add("street_respelled")                              # the prompt asks for the street exactly as typed
        return unexplained

    if explain(new_name, "name"):
        found.add("invented_word")
    if any(word not in city_words for word in explain(new_city, "city")):  # "boca" completed to BOCA RATON is the company's own city, and is no failure
        found.add("city_not_typed")
    if explain(new_street, "street"):
        found.add("street_respelled")

    city_typed = bool(city_words) and all(word in typed for word in city_words)
    if city_typed and any(word in lost for word in city_words):            # one dropped word of a city of two is enough: the city no longer matches
        found.add("city_dropped")
        lost = [word for word in lost if word not in city_words]
    if city_typed and not address_note and all(word in name for word in city_words) and not all(word in company_words for word in city_words):
        found.add("city_left_in_name")
    if not address_note and city and not all(word in city_words for word in city) and all(word in company_words for word in city if word in typed) \
            and any(word in typed for word in city):
        found.add("name_word_as_city")
    for word in lost:
        if word in FILLER_WORDS:                                           # AND and THE: the search leaves them out of its word test, so dropping one costs nothing
            continue
        found.add("number_or_letter_dropped" if word.isdigit() or len(word) == 1 else "word_dropped")
    return tuple(pattern for pattern in PATTERNS if pattern in found)


def read_readings(cases_file: Path, extracted_file: Path, companies_file: Path, documented: dict[str, tuple[str, ...]]) -> list[Reading]:
    """The notes of one file, each joined to its saved extraction and to the key by case_id. A case with no extraction is an error, not a skip."""
    def by_id(path: Path) -> dict[str, dict]:
        with path.open(newline="") as handle:
            return {row["case_id"]: row for row in csv.DictReader(handle)}
    extracted, key = by_id(extracted_file), by_id(companies_file)
    readings = []
    for case_id, row in by_id(cases_file).items():
        fields = {**extracted[case_id], "is_specific": extracted[case_id]["is_specific"] == "True"}    # extract.py writes Python's True or False as text
        company = key[case_id]
        patterns = find_patterns(row["input_text"], fields, row["style"] in ADDRESS_STYLES, row["expected_entity_name"], company["trade_name"],
                                 company["principal_city"], documented)
        readings.append(Reading(case_id, row["style"], row["input_text"], fields["business_name"], fields["city"], fields["street"],
                                fields["is_specific"], row["expected_entity_name"], patterns))
    return readings


def measures(readings: list[Reading]) -> dict:
    """The counts of one line of the table. The first measure is over the notes that name a business, and the last over the address notes."""
    named = [reading for reading in readings if reading.style not in ADDRESS_STYLES]
    addresses = [reading for reading in readings if reading.style in ADDRESS_STYLES]
    return {
        "notes": len(readings), "named": len(named), "addresses": len(addresses),
        "name_missing": sum(reading.has(NAME_MISSING) for reading in named),
        "name_empty": sum(reading.has(("no_name",)) for reading in named),
        "word_not_typed": sum(reading.has(WORD_NOT_TYPED) for reading in readings),
        "word_dropped": sum(reading.has(WORD_DROPPED) for reading in readings),
        "city_dropped": sum(reading.has(("city_dropped",)) for reading in readings),
        "street_in_name": sum(reading.has(STREET_IN_NAME) for reading in addresses),
    }


def share(count: int, of: int) -> str:
    """A count with its share of a total, such as "74 (9.2%)". A total of nothing gives "n/a", because no share exists."""
    return f"{count} ({count / of:.1%})" if of else "n/a"


def table(readings: list[Reading], title: str) -> list[str]:
    """The four measures as Markdown lines: a line per style, then a line for all the notes."""
    lines = [f"\n{title}\n",
             "| group | notes | no business name (of the notes that name one) | of which the name came back empty | a word not typed | "
             "a typed word dropped | of which the company's city | a street in the name (of the address notes) |",
             "|---|---|---|---|---|---|---|---|"]
    groups = {f"{style} {STYLES.get(style, '')}".strip(): [reading for reading in readings if reading.style == style]
              for style in sorted({reading.style for reading in readings})}
    for name, chosen in {**groups, "ALL": readings}.items():
        m = measures(chosen)
        lines.append(f"| {name} | {m['notes']} | {share(m['name_missing'], m['named'])} | {m['name_empty']} | {share(m['word_not_typed'], m['notes'])} | "
                     f"{share(m['word_dropped'], m['notes'])} | {m['city_dropped']} | {share(m['street_in_name'], m['addresses'])} |")
    return lines


def pattern_lines(readings: list[Reading], most: int = 10, examples: int = 3) -> list[str]:
    """The `most` commonest failure patterns with their counts, each followed by up to `examples` notes, in case order. A note can show several patterns."""
    counts = Counter(pattern for reading in readings for pattern in reading.patterns)
    lines = [f"\nThe {min(most, len(counts))} most common failure patterns among {len(readings)} notes "
             f"({sum(1 for reading in readings if reading.patterns)} notes show at least one):"]
    for pattern, count in counts.most_common(most):
        lines.append(f"- {count}: {PATTERNS[pattern]} (`{pattern}`)")
        for reading in [reading for reading in readings if pattern in reading.patterns][:examples]:
            lines.append(f"    - `{reading.note}` came back as name \"{reading.business_name}\", city \"{reading.city}\", street \"{reading.street}\", "
                         f"specific {reading.is_specific}. The company is {reading.expected_name}.")
    return lines


def report(readings: list[Reading], title: str, examples: int) -> list[str]:
    """Everything printed for one file of notes: the table, then the patterns."""
    return table(readings, title) + pattern_lines(readings, examples=examples)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score the extraction step on the synthetic notes, with no call to the Claude API.")
    parser.add_argument("--cases", type=Path, help="one file of cases to score. Left out, the 1,000 cases and then the panel are scored")
    parser.add_argument("--extracted", type=Path, help="what the extraction step read from each of those cases")
    parser.add_argument("--companies", type=Path, default=COMPANIES, help="the answer key")
    parser.add_argument("--prompt-file", type=Path, help="the text of the prompt that made the extraction, for the expansions it documents. "
                                                         "Left out, the prompt in src/datum/extract.py is read")
    parser.add_argument("--examples", type=int, default=3, help="how many notes to print under each failure pattern. 0 prints counts only")
    parser.add_argument("--save", type=Path, default=SAVED, help="where to save the printed lines")
    args = parser.parse_args(argv)
    if bool(args.cases) != bool(args.extracted):
        parser.error("--cases and --extracted go together: a file of notes and what was read from each of them")

    if args.prompt_file:
        prompt = args.prompt_file.read_text()
    else:
        from datum.extract import SYSTEM_PROMPT as prompt   # imported only here: importing it also loads the Anthropic SDK, which no test of the counting needs
    documented = documented_expansions(prompt)
    pairs = [(args.cases, args.extracted)] if args.cases else [(CASES, EXTRACTED), (PANEL_CASES, PANEL_EXTRACTED)]
    lines = ["The prompt documents these expansions: " + ", ".join(f"{short} -> {' '.join(full)}" for short, full in documented.items()) + "."]
    for cases_file, extracted_file in pairs:
        readings = read_readings(cases_file, extracted_file, args.companies, documented)
        lines += report(readings, f"{len(readings)} notes of {cases_file.name}, as {extracted_file.name} holds them", args.examples)
    print("\n".join(lines))
    args.save.write_text("\n".join(lines) + "\n")
    print(f"\nsaved these lines to {args.save}")
    return 0


if __name__ == "__main__":                  # true only when this file is run directly
    sys.exit(main())                        # run main and pass its result to the shell
