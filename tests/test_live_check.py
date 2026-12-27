"""Offline tests for scripts/live_check.py and the workflow that runs it after every release.

The site is a stand-in server on this machine, so nothing here reaches the network (CLAUDE.md
rule 4). What the script looks for on a page is compared with the pages this repo's own code
renders, so a change of wording cannot turn the live check red after it has been merged.
"""
import http.server
import inspect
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
from datum import descriptions, wording      # noqa: E402
from datum.web import limits                # noqa: E402
from live_check import NO_COMPANY, Search   # noqa: E402

WORKFLOW = (ROOT / ".github" / "workflows" / "live-check.yml").read_text()
ACME = Search("acme roofing", "P00000000001")


def listing(*numbers: str) -> str:
    return "".join(f'<a href="/company/{number}?pick=x">x</a>' for number in numbers)


class Site:
    """A stand-in for the live site. `answers` and `pages` hold, for each note or path, the answers it gives in turn; the last one repeats."""

    def __init__(self, answers: dict, pages: dict | None = None):
        self.answers = {note: list(turns) for note, turns in answers.items()}
        self.pages = {path: [(200, " ".join(words))] for path, words in live_check.PAGES} | (pages or {})
        self.typed = []
        site = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def reply(self, status, text):
                self.send_response(status)
                self.end_headers()
                self.wfile.write(text.encode())

            def take(self, turns):
                self.reply(*(turns.pop(0) if len(turns) > 1 else turns[0]))

            def do_GET(self):
                self.take(site.pages.get(self.path, [(404, "")]))

            def do_POST(self):
                assert self.path == "/search"
                body = self.rfile.read(int(self.headers["Content-Length"])).decode()
                note = urllib.parse.parse_qs(body)["note"][0]
                site.typed.append(note)
                self.take(site.answers[note])

            def log_message(self, *args):   # keep the test output quiet
                pass

        self.server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"


@pytest.fixture
def run():
    """Start a stand-in site, run the check on it without its pauses, and stop the site afterward."""
    sites = []

    def start(searches, answers, pages=None, **settings):
        sites.append(Site(answers, pages))
        failures, checked = live_check.check(sites[-1].base, searches, pause=0, wait=0, **settings)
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


@pytest.mark.parametrize("answer", [(200, listing("L1")), (503, "The search is unavailable right now"), (200, ""),
                                    (200, "No company matches."), (200, "Add its name" + listing("L1"))])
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
    failures, _ = run([], {}, {"/terms": [page]})
    assert len(failures) == 1 and "/terms" in failures[0] and says in failures[0]


def test_a_page_that_fails_once_is_opened_again(run):
    assert run([], {}, {"/healthz": [(502, ""), (200, "ok")]})[0] == []


def test_a_site_that_hangs_still_gives_a_report(run):
    failures, typed = run([ACME, Search("beta tile", "P2")], {}, stop_after=-1)
    assert typed == [] and len(failures) == 2
    assert all("was not typed" in failure for failure in failures)


def test_a_site_that_does_not_answer_fails():
    with socket.socket() as taken:          # a port that nothing listens on: it is held, and never opened for a connection
        taken.bind(("127.0.0.1", 0))
        status, _ = live_check.ask(f"http://127.0.0.1:{taken.getsockname()[1]}/healthz", timeout=2)
    assert status == 0


def test_an_answer_that_is_cut_off_counts_as_no_answer():
    with socket.create_server(("127.0.0.1", 0)) as server:
        def answer():
            connection, _ = server.accept()
            with connection:
                connection.recv(4096)
                connection.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 5000\r\n\r\nfour")
        threading.Thread(target=answer, daemon=True).start()
        status, _ = live_check.ask(f"http://127.0.0.1:{server.getsockname()[1]}/", timeout=5)
    assert status == 0


def test_the_exit_status_and_the_report_follow_the_result(monkeypatch, tmp_path):
    monkeypatch.setenv("GITHUB_SHA", "abc123")
    monkeypatch.setenv("GITHUB_REPOSITORY", "someone/datum")
    monkeypatch.setenv("RELEASE_STATE", "success")
    report = tmp_path / "live-check.md"
    monkeypatch.setattr(live_check, "check", lambda base, searches: (["The page / answered 500 and not 200."], 9))
    assert live_check.main(["--base", "http://127.0.0.1:1/", "--report", str(report)]) == 1
    text = report.read_text()
    assert "1 of 9 checks failed on http://127.0.0.1:1." in text and "The page / answered 500" in text
    assert "https://github.com/someone/datum/commit/abc123" in text and "press Revert" in text
    monkeypatch.delenv("RELEASE_STATE")     # started by hand: the branch it runs on may not be live, so no commit is blamed
    assert live_check.main(["--report", str(report)]) == 1 and "Revert" not in report.read_text()
    monkeypatch.setattr(live_check, "check", lambda base, searches: ([], 9))
    assert live_check.main([]) == 0


@pytest.mark.parametrize("state", ["failure", "error"])
def test_a_release_that_railway_calls_failed_is_a_failure_even_when_the_site_answers(monkeypatch, tmp_path, state):
    monkeypatch.setattr(live_check, "check", lambda base, searches: ([], 9))
    monkeypatch.setenv("RELEASE_STATE", state)
    assert live_check.main(["--report", str(tmp_path / "r.md")]) == 1
    report = (tmp_path / "r.md").read_text()
    assert "1 of 10 checks failed" in report and "did not go live" in report and "Revert" not in report


def test_the_slowest_run_still_ends_before_the_workflow_stops_it():
    # One search can start just before the script stops typing: two tries of 45 seconds and the wait of 15 between them.
    step_limit = 60 * int(re.search(r"^        timeout-minutes: (\d+)", WORKFLOW, re.MULTILINE).group(1))
    slowest_try = 2 * inspect.signature(live_check.ask).parameters["timeout"].default + 15
    assert max(live_check.STOP_AFTER, len(live_check.PAGES) * slowest_try) + slowest_try < step_limit


def test_the_check_stays_under_the_apps_own_limit():
    # Past the limit the app answers 429, and the check would fail on a healthy release.
    assert len(live_check.load_searches()) + live_check.SECOND_TRIES <= limits.DEFAULT_SEARCHES_PER_VISITOR


def test_the_searches_are_the_checked_cases_and_the_ones_that_failed_once():
    searches = live_check.load_searches()
    assert Search("ferguson ac boynton beach", "P98000033661") in searches                   # pipeline/seeds/test_set.csv
    assert Search("the pool guy off race track rd", NO_COMPANY) in searches
    assert Search("sinsations jacksonville", "P94000000900", within=1) in searches           # it came fourth once, so the first five is too loose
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
    # The page that asks for a name passes, and the page that found nobody does not.
    asks = Search("the roof guy", NO_COMPANY)
    assert live_check.problem_with(asks, 200, html["09_ask_for_more"]) == ""
    assert live_check.problem_with(asks, 200, html["08_address_not_found"]) != ""


def test_the_words_it_looks_for_on_a_report_are_the_ones_the_app_writes():
    # The page of a real company can't be rendered here, so the words are compared with the ones a report is made of.
    sentence, locations, _ = dict(live_check.PAGES)["/company/F08000004915"]
    grocery = descriptions.kinds()["445110"]
    assert sentence == wording.about_text(grocery.one, grocery.many, several=True)
    assert locations in wording.SITES_MANY


def test_the_check_passes_against_this_repos_own_app(monkeypatch):
    # The app's real addresses, its real form field and a real report, with the fixtures' companies in place of the register.
    app = preview_pages.client()

    def ask(url, note=None, timeout=45):
        path = url.removeprefix("http://app")
        answer = app.get(path) if note is None else app.post(path, data={"note": note})
        return answer.status_code, answer.text

    lien = preview_pages.fx.LIEN_COMPANY
    pages = [(path, words) for path, words in live_check.PAGES if not path.startswith("/company/")]
    pages.append((f"/company/{lien}", ("INVENTED AIR CONDITIONING, LLC", "https://search.sunbiz.org/")))
    monkeypatch.setattr(live_check, "ask", ask)
    monkeypatch.setattr(live_check, "PAGES", tuple(pages))
    assert live_check.check("http://app", [Search("invented air conditioning", lien)], pause=0, wait=0)[0] == []


def test_the_workflow_runs_after_a_release_and_cannot_hide_a_failure():
    # Whole lines, because a test that finds only a part of a line still passes when the rest has been changed to do nothing.
    code = "\n".join(line.split("  #")[0].rstrip() for line in WORKFLOW.splitlines() if not line.startswith("#"))
    assert code == """name: live check

on:
  deployment_status:
  workflow_dispatch:

permissions:
  contents: read
  issues: write

jobs:
  live-check:
    if: github.event_name == 'workflow_dispatch' || (contains(fromJSON('["success", "failure", "error"]'), github.event.deployment_status.state) && endsWith(github.event.deployment.environment, 'production'))
    runs-on: ubuntu-latest
    timeout-minutes: 15
    concurrency:
      group: live-check-${{ github.event_name }}
      cancel-in-progress: true
    steps:
      - uses: actions/checkout@v4
        with:
          persist-credentials: false
      - name: Type the known searches into the live site
        id: check
        continue-on-error: true
        timeout-minutes: 12
        env:
          RELEASE_STATE: ${{ github.event.deployment_status.state }}
        run: python3 scripts/live_check.py --report live-check.md
      - name: Open an issue when something failed
        if: steps.check.outcome == 'failure'
        env:
          GH_TOKEN: ${{ github.token }}
        run: |
          test -s live-check.md || echo "The check stopped before it could write its report. Read the run in the Actions tab." > live-check.md
          gh issue create --repo "$GITHUB_REPOSITORY" --assignee "$GITHUB_REPOSITORY_OWNER" --title "Live check failed at ${GITHUB_SHA::7}" --body-file live-check.md"""
