"""evals/synth_run.py: score the search on the synthetic cases of leg G1.

    python -m evals.synth_run                                     # the 1,000 cases, the panel and the checked cases
    python -m evals.synth_run --cases FILE --extracted FILE       # another writer's notes for the same companies

It sends every case down the path the web app sends a note, with evals.run.run_cases(), on
the Postgres backend the app uses. It calls no model and costs nothing (working rule W10):
what the extraction step read from each note comes from a file src/datum/extract.py saved
earlier. Top-1, recall at 5 and wrong_match are evals/run.py's own, so a synthetic case is
scored exactly as a checked case is.

It reads a file of cases (evals/synth_build.py wrote it), the saved extraction of each case,
and the answer key evals/synth_companies.csv, for each company's principal city. It writes
the tables it prints to evals/synth_scores.md and one line per case to
evals/synth_results.csv. Git ignores all of these: they hold real company names and
addresses that nobody has checked. A model wrote the notes, and a model's notes are tidier
than a contractor's, so these scores are a ceiling and decide nothing (working rule S1).
"""

import argparse                             # reads the file names from the command line
import csv                                  # reads the cases, the extraction and the key, and writes the results
import os                                   # reads the optional DATUM_PG_DSN environment variable
import sys                                  # the import path, and the exit code
import time                                 # times each search
from collections import Counter             # counts the causes of a miss
from collections.abc import Callable
from dataclasses import dataclass           # writes __init__ and friends for a class of plain fields
from pathlib import Path                    # file paths that work on any operating system

REPO_ROOT = Path(__file__).resolve().parents[1]            # this file is evals/synth_run.py → go up 1 folder to the repo root
sys.path.insert(0, str(REPO_ROOT / "src"))                 # so `import datum.search` works when this is run as python -m evals.synth_run
sys.path.insert(0, str(REPO_ROOT))                         # and so does `import evals.run`

from datum.search import holds_every_word, name_key  # noqa: E402  (the path lines above have to come first)
from evals.run import Case, CaseResult, percentile, read_cases, run_cases, stores_of  # noqa: E402
from evals.synth_build import CASES, COMPANIES, PANEL_CASES, STYLES  # noqa: E402

EXTRACTED = REPO_ROOT / "evals" / "synth_extracted.csv"
PANEL_EXTRACTED = REPO_ROOT / "evals" / "synth_panel_extracted.csv"
SCORES = REPO_ROOT / "evals" / "synth_scores.md"
RESULTS = REPO_ROOT / "evals" / "synth_results.csv"
RESULT_COLUMNS = ("file", "case_id", "style", "same_name_count", "input_text", "business_name", "city", "street", "is_specific", "searched",
                  "top1", "in_top5", "wrong_match", "place", "candidates", "typed_word_missing", "cause", "first_document_number",
                  "first_entity_name", "expected_document_number", "expected_entity_name", "milliseconds")
ADDRESS_STYLES = frozenset({"c", "address", "address only"})
# The styles whose notes are an address and name no business. A second writer names its own styles, and this script cannot tell
# an address from a name by looking at a note ("40 acres roofing" would be a name), so that writer's address style must carry one of these
# names. A note of any other style is taken to name a business.
OWN_STYLE = "a style of the writer's own"   # what a style is called when another writer's file uses one this leg did not define
CAUSES = {                                  # where a case that is not first on the page went wrong, in the order the note travels
    "name_dropped": "the note named a business, and the extraction step returned no business name to search",
    "address_as_name": "the note was an address, and the extraction step read a business name into it",
    "address_not_usable": "the note was an address, and the extraction step returned no street the address search can use",
    "address_none": "the address search found no active company",
    "address_others": "the address search listed other companies and not the expected one",
    "address_not_first": "the expected company is on the address list, below the first (of several companies with that principal address, the lowest document number comes first)",
    "no_candidates": "the name search found no candidate at all",
    "not_a_candidate": "the name search found candidates, and the expected company was not among them",
    "below_fifth": "the expected company was a candidate, ranked below the fifth",
    "not_first": "the expected company is on the page, below the first",
}


@dataclass(frozen=True)                     # frozen = fields can't change after creation
class Synth:
    """One synthetic case: the note, what the extraction step made of it, the answer, and how the search did."""

    case: Case                              # evals.run's own case, with the style as its case group
    note: str                               # what the writer typed
    expected_name: str                      # the expected company's legal name
    same_name_count: int                    # how many OTHER active companies share that name, legal suffixes aside
    principal_city: str                     # the expected company's principal city, from the key
    result: CaseResult | None = None        # filled in by score()
    seconds: float = 0.0                    # how long the case's search took

    @property
    def city_typed(self) -> bool:
        """True when every word of the company's principal city is among the words of the note."""
        wanted = name_key(self.principal_city).split()
        return bool(wanted) and set(wanted) <= set(name_key(self.note).split())

    @property
    def city_dropped(self) -> bool:
        """The note held the company's city, and the extraction step returned no city."""
        return self.city_typed and not self.case.city.strip()

    @property
    def name_dropped(self) -> bool:
        """The note was written from a name, and the app would not search it by name. A note of an address style names no business."""
        return self.case.case_group not in ADDRESS_STYLES and self.result.searched != "name"

    @property
    def typed_word_missing(self) -> bool:
        """The extracted name holds a word the registered name does not: a typo, an abbreviation, a place or a trade name."""
        return bool(self.case.business_name.strip()) and not holds_every_word(name_key(self.case.business_name), name_key(self.expected_name))

    @property
    def cause(self) -> str:
        """A key of CAUSES for a case whose company is not first on the page, and "" for one that is."""
        result, address_note = self.result, self.case.case_group in ADDRESS_STYLES
        if result.top1_correct:
            return ""
        if self.name_dropped:
            return "name_dropped"
        if address_note and result.searched != "address":
            return "address_as_name" if result.searched == "name" else "address_not_usable"
        if result.searched == "address":
            return "address_not_first" if result.place else "address_others" if result.candidates else "address_none"
        if result.place is None:
            return "not_a_candidate" if result.candidates else "no_candidates"
        return "below_fifth" if result.place > 5 else "not_first"


def read_synth(cases_file: Path, extracted_file: Path, companies_file: Path = COMPANIES) -> list[Synth]:
    """The cases of one file, each joined to its saved extraction and to the key, by case_id. A case with no extraction is an error, not a skip."""
    def by_id(path: Path) -> dict[str, dict]:
        with path.open(newline="") as handle:
            return {row["case_id"]: row for row in csv.DictReader(handle)}
    extracted, key = by_id(extracted_file), by_id(companies_file)
    cases = []
    for case_id, row in by_id(cases_file).items():
        fields = extracted[case_id]
        cases.append(Synth(
            case=Case(case_id=int(case_id), case_group=row["style"], expected_document_number=row["expected_document_number"],
                      business_name=fields["business_name"], city=fields["city"], street=fields["street"],
                      is_specific=fields["is_specific"] == "True"),          # extract.py writes Python's True or False as text
            note=row["input_text"], expected_name=row["expected_entity_name"], same_name_count=int(row["same_name_count"]),
            principal_city=key[case_id]["principal_city"],
        ))
    return cases


def score(cases: list[Synth], backend, clock: Callable[[], float] = time.perf_counter, store_backend=None) -> list[Synth]:
    """Every case with its result and the time its search took. One case at a time, so that each can be timed."""
    scored = []
    for synth in cases:
        started = clock()
        result = run_cases([synth.case], backend, address_backend=backend, store_backend=store_backend)[0]   # the app's own path: name search, address search or ask
        scored.append(Synth(**{**synth.__dict__, "result": result, "seconds": clock() - started}))
    return scored


def measures(rows: list[Synth]) -> dict:
    """The counts of one line of the table. The p95 is over the cases that ran a search: a case that was asked about takes no time."""
    searched = [row.seconds for row in rows if row.result.searched != "ask"]
    return {
        "cases": len(rows), "top1": sum(row.result.top1_correct for row in rows), "recall5": sum(row.result.in_top5 for row in rows),
        "wrong_match": sum(row.result.wrong_match for row in rows), "asked": sum(row.result.searched == "ask" for row in rows),
        "city_typed": sum(row.city_typed for row in rows), "city_dropped": sum(row.city_dropped for row in rows),
        "name_dropped": sum(row.name_dropped for row in rows),
        "p95_ms": round(percentile(searched, 0.95) * 1000) if searched else None,
    }


def table(rows: list[Synth], title: str, extra: dict[str, dict] | None = None) -> list[str]:
    """One table as Markdown lines: a line per style, a line for all, and then any `extra` lines, such as the checked cases."""
    def share(count: int, of: int) -> str:
        return f"{count} ({count / of:.1%})" if of else "0"
    lines = [f"\n{title}\n", "| group | cases | top-1 | recall at 5 | wrong_match | asked | city typed | city dropped | name dropped | p95 ms |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    groups = {f"{style} {STYLES.get(style, '')}".strip(): measures([row for row in rows if row.case.case_group == style])
              for style in sorted({row.case.case_group for row in rows})}
    for name, m in {**groups, "ALL": measures(rows), **(extra or {})}.items():
        n = m["cases"]
        lines.append(f"| {name} | {n} | {share(m['top1'], n)} | {share(m['recall5'], n)} | {share(m['wrong_match'], n)} | {share(m['asked'], n)} | "
                     f"{m.get('city_typed', '-')} | {m.get('city_dropped', '-')} | {m.get('name_dropped', '-')} | {m.get('p95_ms', '-')} |")
    return lines


def checked_measures(results: list[CaseResult]) -> dict:
    """The checked cases of pipeline/seeds/test_set.csv as one line. The extraction columns do not apply: no key holds their cities."""
    return {"cases": len(results), "top1": sum(r.top1_correct for r in results), "recall5": sum(r.in_top5 for r in results),
            "wrong_match": sum(r.wrong_match for r in results), "asked": sum(r.searched == "ask" for r in results)}


def panel_summary(rows: list[Synth]) -> list[str]:
    """The five-tries panel: each company has one note per style, five in this leg. How many companies does at least one note find?"""
    by_company: dict[str, dict[str, Synth]] = {}
    for row in rows:
        by_company.setdefault(row.case.expected_document_number, {})[row.case.case_group] = row
    lines, total = [], len(by_company)
    styles_written = sorted({row.case.case_group for row in rows})    # the styles of this file, which need not be this leg's five
    for label, worked in (("top-1", lambda row: row.result.top1_correct), ("recall at 5", lambda row: row.result.in_top5)):
        found = {number: [style for style, row in sorted(notes.items()) if worked(row)] for number, notes in by_company.items()}
        per_style = Counter(style for styles in found.values() for style in styles)
        ranked = sorted(styles_written, key=lambda style: (-per_style[style], style))
        most, least = ranked[0], ranked[-1]
        none = [number for number, styles in found.items() if not styles]
        lines.append(f"\nPanel, by {label}: {total - len(none)} of {total} companies were found by at least one of their {len(styles_written)} notes and {len(none)} by none. "
                     f"A company was found by {sum(len(styles) for styles in found.values()) / total:.2f} of its {len(styles_written)} styles on average. "
                     f"The style that worked most often was {most} ({STYLES.get(most, OWN_STYLE)}, {per_style[most]} companies) and the one that "
                     f"worked least often was {least} ({STYLES.get(least, OWN_STYLE)}, {per_style[least]} companies).")
        lines.append("Companies found by each style: " + ", ".join(f"{style} {per_style[style]}" for style in styles_written) + ".")
        for number in none:                                        # local output only: evals/synth_scores.md is ignored by git
            notes = by_company[number]
            lines.append(f"- no style found {number} {next(iter(notes.values())).expected_name}: "
                         + "; ".join(f"{style} \"{notes[style].note}\"" for style in sorted(notes)))
    return lines


def result_rows(rows: list[Synth], file: str, names: dict[str, str]) -> list[dict]:
    """One line per case for evals/synth_results.csv. `names` gives the legal name of the company the search ranked first."""
    lines = []
    for row in rows:
        case, result = row.case, row.result
        first = result.answered[0] if result.answered else ""
        lines.append({
            "file": file, "case_id": case.case_id, "style": case.case_group, "same_name_count": row.same_name_count, "input_text": row.note,
            "business_name": case.business_name, "city": case.city, "street": case.street, "is_specific": case.is_specific,
            "searched": result.searched, "top1": result.top1_correct, "in_top5": result.in_top5, "wrong_match": result.wrong_match,
            "place": result.place or "", "candidates": result.candidates, "typed_word_missing": row.typed_word_missing, "cause": row.cause,
            "first_document_number": first, "first_entity_name": names.get(first, ""), "expected_document_number": case.expected_document_number,
            "expected_entity_name": row.expected_name, "milliseconds": round(row.seconds * 1000),
        })
    return lines


def report(main_rows: list[Synth], panel_rows: list[Synth] | None, checked: list[CaseResult]) -> list[str]:
    """Everything the command prints, as lines: the two tables, the causes of a miss, and the panel."""
    extra = {f"checked cases (pipeline/seeds/test_set.csv, {len(checked)})": checked_measures(checked)}
    lines = table(main_rows, f"All {len(main_rows)} synthetic cases, and the checked cases as a line of their own", extra)
    alone = [row for row in main_rows if row.same_name_count == 0]
    lines += table(alone, f"The {len(alone)} cases whose company shares its name with no other active company (same_name_count is 0)")
    causes = Counter(row.cause for row in main_rows if row.cause)
    lines.append(f"\nWhere the {sum(causes.values())} cases whose company is not first on the page went wrong:")
    lines += [f"- {count}: {CAUSES[cause]}" for cause, count in causes.most_common()]
    if panel_rows is not None:
        lines += table(panel_rows, f"The panel: {len(panel_rows)} notes for {len({row.case.expected_document_number for row in panel_rows})} companies")
        lines += panel_summary(panel_rows)
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score the search on the synthetic cases, with no call to the Claude API.")
    parser.add_argument("--cases", type=Path, default=CASES, help="the file of cases to score")
    parser.add_argument("--extracted", type=Path, default=EXTRACTED, help="what the extraction step read from each of those cases")
    parser.add_argument("--panel", type=Path, default=PANEL_CASES, help="the panel's cases. Left out of the run when this file or the next is absent")
    parser.add_argument("--panel-extracted", type=Path, default=PANEL_EXTRACTED, help="what the extraction step read from each panel case")
    parser.add_argument("--companies", type=Path, default=COMPANIES, help="the answer key")
    parser.add_argument("--scores", type=Path, default=SCORES, help="where to save the printed tables")
    parser.add_argument("--results", type=Path, default=RESULTS, help="where to save one line per case")
    args = parser.parse_args(argv)

    import psycopg                          # the Postgres driver, imported only when it is used
    from datum.search import PostgresBackend
    with psycopg.connect(os.environ.get("DATUM_PG_DSN", "dbname=datum_dev")) as conn:
        backend = PostgresBackend(conn)     # the backend the web app passes to the search
        stores = stores_of(conn)            # and the one it reads the locations on record from
        main_rows = score(read_synth(args.cases, args.extracted, args.companies), backend, store_backend=stores)
        has_panel = args.panel.exists() and args.panel_extracted.exists()
        panel_rows = score(read_synth(args.panel, args.panel_extracted, args.companies), backend, store_backend=stores) if has_panel else None
        checked = run_cases(read_cases(), backend, address_backend=backend, store_backend=stores)
        first = sorted({row.result.answered[0] for row in main_rows + (panel_rows or []) if row.result.answered})
        names = dict(conn.execute("select document_number, entity_name from company_search where document_number = any(%s)", (first,)).fetchall())
    lines = report(main_rows, panel_rows, checked)
    print("\n".join(lines))
    args.scores.write_text("\n".join(lines) + "\n")
    with args.results.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=RESULT_COLUMNS)
        writer.writeheader()
        writer.writerows(result_rows(main_rows, "main", names) + result_rows(panel_rows or [], "panel", names))
    print(f"\nsaved the tables to {args.scores} and one line per case to {args.results}")
    return 0


if __name__ == "__main__":                  # true only when this file is run directly
    sys.exit(main())                        # run main and pass its result to the shell
