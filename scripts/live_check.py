"""live_check.py: type known searches into the live site and open known pages, to catch a bad release.

    python scripts/live_check.py                                 # the live site
    python scripts/live_check.py --base http://127.0.0.1:8000    # an app on this machine that asks for no access code
    python scripts/live_check.py --report live-check.md          # also save the result as Markdown

GitHub runs it after every release (.github/workflows/live-check.yml). That happens on GitHub's
own machine, so a bad release is noticed even when Claude has hit a usage limit. It needs no key,
no database and no package outside Python, and it is never part of the test suite, which stays
offline (CLAUDE.md rule 4).

The searches come from two files:
    pipeline/seeds/test_set.csv    the cases Andres checked by hand on Sunbiz
    scripts/live_searches.csv      searches that failed once. When a person finds a bug by typing
                                   something, that something is added here with the fix. The answer
                                   in it is what the live site gave after the fix, which nobody has
                                   checked by hand.

Exit status: 0 when everything passed, 1 when anything failed.
"""

import argparse
import csv
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECKED = ROOT / "pipeline" / "seeds" / "test_set.csv"
ONCE_BROKEN = ROOT / "scripts" / "live_searches.csv"
LIVE = "https://datumriskservices.com"
NO_COMPANY = "NEEDS_MORE_INFO"              # test_set.csv's word for a note that must get a question back and no company
SECOND_TRIES = 2                            # the app allows 20 searches in 10 minutes, and tests/test_live_check.py keeps the total under that

# Each page, and words that must be on it. The tests read the same words off the pages this code renders.
PAGES = (
    ("/healthz", ("ok",)),
    ("/", ('name="note"', "Check a company")),
    ("/terms", ("not a consumer report",)),
    ("/privacy", ("what the Datum app keeps about a visit",)),
    ("/company/P24771", ("CINEMARK USA, INC.", "https://search.sunbiz.org/")),
)


@dataclass(frozen=True)
class Search:
    typed: str
    document_number: str
    within: int = 5                         # the app shows five companies, and decision d32 counts the first five


def load_searches() -> list[Search]:
    with CHECKED.open(newline="") as file:
        checked = [Search(row["input_text"], row["expected_document_number"]) for row in csv.DictReader(file)]
    with ONCE_BROKEN.open(newline="") as file:
        broken = [Search(row["typed"], row["document_number"], int(row["within"])) for row in csv.DictReader(file)]
    return checked + broken


def ask(url: str, note: str | None = None, timeout: float = 45) -> tuple[int, str]:
    """The status and the page. Status 0 means that nothing answered. A note is sent the way the search box sends it."""
    data = None if note is None else urllib.parse.urlencode({"note": note}).encode()
    request = urllib.request.Request(url, data=data, headers={"User-Agent": "datum-live-check"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as answer:
            return answer.status, answer.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8", "replace")
    except OSError as error:                # no connection, a refused certificate or no answer in time
        return 0, str(error)


def companies_on(page: str) -> list[str]:
    """The document numbers of the companies a page links to, each once, in the page's order."""
    return list(dict.fromkeys(re.findall(r'/company/([A-Z0-9]+)', page)))


def problem_with(search: Search, status: int, page: str) -> str:
    """What is wrong with the answer to a search, in one sentence, or an empty text."""
    if status != 200:
        return f"answered {status or 'nothing'} and not 200"
    shown = companies_on(page)
    if search.document_number == NO_COMPANY:
        return f"showed {len(shown)} companies, and it should ask for a name" if shown else ""
    if search.document_number not in shown[:search.within]:
        place = f"at place {shown.index(search.document_number) + 1}" if search.document_number in shown else f"not among the {len(shown)} shown"
        return f"{search.document_number} is {place}, and it belongs in the first {search.within}"
    return ""


def check(base: str, searches: list[Search], pause: float = 1.0, wait: float = 15.0) -> tuple[list[str], int]:
    """Open every page and type every search. Returns one line for each failure, and how many things were checked."""
    failures = []
    for path, words in PAGES:
        status, page = ask(base + path)
        missing = [word for word in words if word not in page]
        if status != 200 or missing:
            failures.append(f"The page {path} " + (f"answered {status or 'nothing'} and not 200." if status != 200 else f"no longer says {missing}."))
        print(f"{'FAIL' if status != 200 or missing else 'pass'}  page {path}", flush=True)

    # A model reads each note, and it can read one differently now and then, so a failed search is typed once more.
    tries_left = SECOND_TRIES
    for search in searches:
        problem = problem_with(search, *ask(base + "/search", search.typed))
        if problem and tries_left:
            tries_left -= 1
            time.sleep(wait)
            problem = problem_with(search, *ask(base + "/search", search.typed))
        if problem:
            failures.append(f'The search "{search.typed}" {problem}.')
        print(f"{'FAIL' if problem else 'pass'}  {search.typed}" + (f": {problem}" if problem else ""), flush=True)
        time.sleep(pause)
    return failures, len(PAGES) + len(searches)


def as_markdown(base: str, failures: list[str], checked: int) -> str:
    """The result for a GitHub issue: what failed, and the one step that takes the release back."""
    commit, repository = os.environ.get("GITHUB_SHA", ""), os.environ.get("GITHUB_REPOSITORY", "")
    lines = [f"{len(failures)} of {checked} checks failed on {base}.", ""] + [f"- {failure}" for failure in failures]
    if commit and repository:
        lines += ["", f"The release is [this commit](https://github.com/{repository}/commit/{commit}).",
                  "To take it back, open the pull request named there, press Revert, and merge the new pull request once its checks are green.",
                  "When every search answers 503, look at https://status.claude.com first, because the model that reads the notes may be down."]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Type known searches into the live site and open known pages.")
    parser.add_argument("--base", default=LIVE, help="the address of the site")
    parser.add_argument("--report", type=Path, help="also save the result to this file, as Markdown")
    options = parser.parse_args(argv)
    base = options.base.rstrip("/")
    started = time.monotonic()
    failures, checked = check(base, load_searches())
    print(f"{checked - len(failures)} of {checked} passed on {base} in {time.monotonic() - started:.0f} seconds.")
    if options.report:
        options.report.write_text(as_markdown(base, failures, checked))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
