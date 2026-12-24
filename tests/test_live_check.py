"""Offline tests for scripts/live_check.py and the workflow that runs it after every release.

The site is a stand-in server on this machine, so nothing here reaches the network (CLAUDE.md
rule 4). What the script looks for on a page is compared with the pages this repo's own code
renders, so a change of wording cannot turn the live check red after it has been merged.
"""
import http.server
import re
import socket
import sys
import threading
import urllib.parse
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:   # scripts/ is not a package, so its folder goes on the import path
    sys.path.insert(0, str(ROOT / "scripts"))

import live_check                           # noqa: E402
import preview_pages                        # noqa: E402
from datum.web import limits                # noqa: E402
from live_check import NO_COMPANY, Search   # noqa: E402

WORKFLOW = (ROOT / ".github" / "workflows" / "live-check.yml").read_text()
ACME = Search("acme roofing", "P00000000001")


def listing(*numbers: str) -> str:
    return "".join(f'<a href="/company/{number}?pick=x">x</a>' for number in numbers)


class Site:
    """A stand-in for the live site. `answers` holds, for each typed note, the answers it gives in turn; the last one repeats."""

    def __init__(self, answers: dict, pages: dict | None = None):
        self.answers = {note: list(turns) for note, turns in answers.items()}
        self.pages = {path: (200, " ".join(words)) for path, words in live_check.PAGES} | (pages or {})
        self.typed = []
        site = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def reply(self, status, text):
                self.send_response(status)
                self.end_headers()
                self.wfile.write(text.encode())

            def do_GET(self):
                self.reply(*site.pages.get(self.path, (404, "")))

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"])).decode()
                note = urllib.parse.parse_qs(body)["note"][0]
                site.typed.append(note)
                turns = site.answers[note]
                self.reply(*(turns.pop(0) if len(turns) > 1 else turns[0]))

            def log_message(self, *args):   # keep the test output quiet
                pass

        self.server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"


@pytest.fixture
def run():
    """Start a stand-in site, run the check on it without its pauses, and stop the site afterward."""
    sites = []

    def start(searches, answers, pages=None):
        sites.append(Site(answers, pages))
        failures, checked = live_check.check(sites[-1].base, searches, pause=0, wait=0)
        assert checked == len(live_check.PAGES) + len(searches)
        return failures, sites[-1].typed

    yield start
    for site in sites:
        site.server.shutdown()


def test_a_good_site_passes(run):
    failures, typed = run([ACME, Search("the roof guy", NO_COMPANY)],
                          {"acme roofing": [(200, listing("L9", ACME.document_number))], "the roof guy": [(200, "Add its name")]})
    assert failures == []
    assert typed == ["acme roofing", "the roof guy"]      # nothing is typed twice when nothing failed


@pytest.mark.parametrize("answer, says", [
    ((200, listing("L1", "L2")), "not among the 2 shown"),
    ((200, listing("L1", "L2", "L3", "L4", "L5", "P00000000001")), "at place 6"),
    ((200, "The search found nobody"), "not among the 0 shown"),
    ((503, listing("P00000000001")), "answered 503"),     # an error page fails whatever it shows
    ((429, "Too many searches"), "answered 429"),
])
def test_a_wrong_answer_fails(run, answer, says):
    failures, _ = run([ACME], {"acme roofing": [answer]})
    assert len(failures) == 1 and says in failures[0] and "acme roofing" in failures[0]


@pytest.mark.parametrize("answer", [(200, listing("L1")), (503, "The search is unavailable right now")])
def test_a_note_that_names_nobody_must_get_a_question(run, answer):
    failures, _ = run([Search("the roof guy", NO_COMPANY)], {"the roof guy": [answer]})
    assert len(failures) == 1


def test_a_company_can_be_held_to_a_higher_place(run):
    failures, _ = run([Search("acme roofing", "P00000000001", within=1)], {"acme roofing": [(200, listing("L1", "P00000000001"))]})
    assert "at place 2" in failures[0]


def test_one_bad_reading_is_forgiven_and_two_are_not(run):
    bad, good = (200, listing("L1")), (200, listing("P00000000001"))
    assert run([ACME], {"acme roofing": [bad, good]})[0] == []
    failures, typed = run([ACME], {"acme roofing": [bad, bad, good]})
    assert len(failures) == 1 and len(typed) == 2


def test_when_everything_is_down_only_two_searches_are_typed_again(run):
    searches = [Search(f"note {n}", "P1") for n in range(5)]
    failures, typed = run(searches, {s.typed: [(503, "")] for s in searches})
    assert len(failures) == 5
    assert len(typed) == 5 + live_check.SECOND_TRIES


@pytest.mark.parametrize("page, says", [((500, ""), "answered 500"), ((200, "a page about something else"), "no longer says")])
def test_a_broken_page_fails(run, page, says):
    failures, _ = run([], {}, {"/terms": page})
    assert len(failures) == 1 and "/terms" in failures[0] and says in failures[0]


def test_a_site_that_does_not_answer_fails():
    with socket.socket() as taken:          # a port that nothing listens on: it is held, and never opened for a connection
        taken.bind(("127.0.0.1", 0))
        status, _ = live_check.ask(f"http://127.0.0.1:{taken.getsockname()[1]}/healthz", timeout=2)
    assert status == 0


def test_the_exit_status_and_the_report_follow_the_result(monkeypatch, tmp_path):
    monkeypatch.setenv("GITHUB_SHA", "abc123")
    monkeypatch.setenv("GITHUB_REPOSITORY", "someone/datum")
    report = tmp_path / "live-check.md"
    monkeypatch.setattr(live_check, "check", lambda base, searches: (["The page / answered 500 and not 200."], 9))
    assert live_check.main(["--base", "http://127.0.0.1:1/", "--report", str(report)]) == 1
    text = report.read_text()
    assert "1 of 9 checks failed on http://127.0.0.1:1." in text and "The page / answered 500" in text
    assert "https://github.com/someone/datum/commit/abc123" in text and "press Revert" in text
    monkeypatch.setattr(live_check, "check", lambda base, searches: ([], 9))
    assert live_check.main([]) == 0


def test_the_check_stays_under_the_apps_own_limit():
    # Past the limit the app answers 429, and the check would fail on a healthy release.
    assert len(live_check.load_searches()) + live_check.SECOND_TRIES <= limits.DEFAULT_SEARCHES_PER_VISITOR


def test_the_searches_are_the_checked_cases_and_the_ones_that_failed_once():
    searches = live_check.load_searches()
    assert Search("ferguson ac boynton beach", "P98000033661") in searches                   # pipeline/seeds/test_set.csv
    assert Search("the pool guy off race track rd", NO_COMPANY) in searches
    assert Search("barnes and noble", "F06000001039") in searches                            # scripts/live_searches.csv
    assert len({search.typed for search in searches}) == len(searches)
    assert all(1 <= search.within <= 5 for search in searches)


def test_the_words_it_looks_for_are_on_the_pages_this_code_renders():
    html = {state.name: state.html for state in preview_pages.page_states()}
    words = dict(live_check.PAGES)
    for path, name in (("/", "01_home"), ("/terms", "19_terms"), ("/privacy", "20_privacy")):
        assert [word for word in words[path] if word not in html[name]] == []
    # The links it reads companies from are the ones a real list has: five companies, each counted once.
    assert len(live_check.companies_on(html["04_shortlist_mixed"])) == 5
    assert live_check.companies_on(html["01_home"]) == []


def test_the_workflow_runs_after_a_release_and_cannot_hide_a_failure():
    code = "\n".join(line.split("  #")[0].rstrip() for line in WORKFLOW.splitlines() if not line.startswith("#"))
    assert re.search(r"^on:\n  deployment_status:\n  workflow_dispatch:\n\npermissions:\n  contents: read\n  issues: write\n\njobs:", code, re.MULTILINE)
    assert "github.event.deployment_status.state == 'success'" in code
    assert "\n        run: python3 scripts/live_check.py --report live-check.md\n" in code
    assert "persist-credentials: false" in code
    assert "continue-on-error" not in code and "||" not in code.split("steps:")[1]
