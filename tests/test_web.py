"""test_web.py: offline tests for src/datum/web/app.py, the web app.

Every test drives the app through FastAPI's test client, which calls the app in the same
process: no server is started, no port is opened and nothing leaves the machine. The three
things the app depends on are stand-ins that are passed in: the extraction step is a
function that returns fixed fields, the search holds the invented companies of
tests/fixtures/report/, and the report data comes from the same fixtures.

Several tests are about what must NOT happen: a page without the access code, the typed
note in a log or on a page, a company on the page for a vague note, markup from a company
name reaching the browser. Each says which input makes it fail.

Run from ~/datum:  pytest
"""

import ast                                  # parses source code into its structure, without running it
import html as markup                        # turns &amp; back into &, under a name no test uses for a page
import hashlib                              # the checksums of the two font files
import inspect                              # reads the source of the module under test
import logging                              # the level at which the logs are captured
import re                                   # patterns for links, widths and banned words
import time                                 # makes a step slow on purpose
from contextlib import contextmanager       # turns a function with one `yield` into something to open with `with`
from dataclasses import replace             # a copy of a frozen dataclass with one field changed
from datetime import date, datetime, timedelta, timezone   # a fetch time in UTC, and an expiration date
from html.parser import HTMLParser          # reads a page the way a browser would, to get the text a person sees
from pathlib import Path                    # the app's templates and static files
from urllib.robotparser import RobotFileParser   # reads a robots file the way a crawler does

import pytest                               # the test runner
from fastapi.testclient import TestClient   # calls the app without a server
from starlette.datastructures import Headers   # request headers as the app receives them, with a header named twice

import report_fixtures as fx                # tests/report_fixtures.py: the fixture rows as objects
import datum.web.app as web
from datum import wording
from datum.places import NEAR_MILES, FakePlaces
from datum.report_builder import FakeReportBackend, LicenseRow, TradeNameRow
from datum.search import FakeBackend, TradeName, name_key
from datum.web import limits, site_text
from datum.web.app import Picks, code_given, create_app, florida_today, other_machines_allowed

CODE = "a-throwaway-code-for-tests"         # not a secret: it exists only inside this file
NOTE = "invented air conditioning boynton beach, ask for the owner Jane Q Doe, cell 904-555-0100"
PRIVATE = ("Jane", "Doe", "904-555-0100", "ask for the owner", "cell")   # words of the note that the extraction step leaves out
FIELDS = {"business_name": "Invented Air Conditioning", "city": "Boynton Beach", "street": "", "is_specific": True}
W4_WORDS = ("clean", "safe", "risky", "trustworthy", "reliable", "credit", "score", "recommend")   # typed out, not read from wording.py
BANNED = re.compile(r"\b(" + "|".join(W4_WORDS) + ")", re.IGNORECASE)
W4_SENTENCE = ("Datum links a lien or a license to a company by its name and ZIP code, or by the name alone when the record has no ZIP code. "
               "The street can differ, and so can an ending such as LLC or INC. A lien or a license with another name or ZIP code, or with more than one possible match, is not shown, so this report can miss one."
              " A federal tax lien whose status the state's files leave unclear is not shown either.")
WEB = Path(web.__file__).resolve().parent   # src/datum/web/


CUE_CLASSES = {"new-tab", "unseen"}       # the new-tab cue after a record link: test_every_link_to_an_official_record_opens_in_a_new_tab checks it on its own
SUNBIZ = "https://search.sunbiz.org/Inquiry/CorporationSearch/ByDocumentNumber"   # typed out, not read from the app
CUE = '<span class="new-tab" aria-hidden="true">↗</span><span class="unseen"> (opens in a new tab)</span>'
MAPS = "https://www.google.com/maps/search/?api=1&amp;query="   # typed out, not read from the app, and as a page writes it: the & of the address escaped
MAP_CUE = '<span class="unseen"> (opens in Google Maps)</span>'   # read aloud at the end of an address that links to a map (question Q147)
MAP_ARROW = '<svg class="out" viewBox="0 0 12 12" aria-hidden="true" focusable="false"><path d="M3 9l6-6M4.25 3H9v4.75"/></svg>'


def trade_source_line(number: str, fetched: str = "Fetched Dec 3, 2026") -> str:
    """The source line a card gives for its trade name when the link opens the state's search page, typed out here and never read from wording.py."""
    return (f'<p class="source"><span class="which-record">Trade name registration {number}</span> '
            + '<a href="https://dos.fl.gov/sunbiz/search/" target="_blank" rel="noopener noreferrer">the state&#39;s search page' + CUE + f'</a><span class="fetched">{fetched}</span></p>')


def why_of(page: str) -> dict[str, str]:
    """What the page's one fold says of each company, by its name. Two companies with one name keep the first."""
    said: dict[str, str] = {}
    for name, why in re.findall(r'<p class="matched-name">([^<]+)</p>\n<p class="why">(.*?)</p>', page_fold(page), flags=re.DOTALL):
        said.setdefault(markup.unescape(name), " ".join(seen(why).split()))
    return said


def map_link(query: str) -> str:
    """The opening tag of an address that links to a map (Dec 18, 2026), typed out. `query` is the address already URL-encoded."""
    return f'<a class="map-link" href="{MAPS}{query}" target="_blank" rel="noopener noreferrer">'


def map_street(shown: str) -> str:
    """The street line inside that link, typed out: the street, which is underlined, and the small arrow after it."""
    return f'<span class="street as-recorded"><span class="road">{shown}</span>{MAP_ARROW}</span>'


def record_link(url: str, text: str, document_number: str = "") -> str:
    """A link to an official record as a page writes it since Dec 17, 2026, typed out: the button of a company's own Sunbiz record, or a link that opens in a new tab."""
    if document_number and url == SUNBIZ:
        return f'<button type="submit" class="as-link" form="sunbiz-{document_number}">{text}{CUE}</button>'
    return f'<a href="{url}" target="_blank" rel="noopener noreferrer">{text}{CUE}</a>'


class Text(HTMLParser):
    """Collects the text a person would read on a page: everything between the tags, the new-tab cue after a record link set aside."""

    def __init__(self):
        super().__init__()
        self.parts = []
        self.spans = []                     # for each open <span>, whether it is part of the cue

    def handle_starttag(self, tag, attrs):
        if tag == "span":
            self.spans.append(dict(attrs).get("class") in CUE_CLASSES)

    def handle_endtag(self, tag):
        if tag == "span" and self.spans:
            self.spans.pop()

    def handle_data(self, data):
        if not any(self.spans):
            self.parts.append(data)


def seen(html: str) -> str:
    """The visible text of a page, with runs of white space made one space."""
    reader = Text()
    reader.feed(html)
    return " ".join(" ".join(reader.parts).split())


def page_fold(html: str) -> str:
    """The shortlist page's own fold, "How we matched these". Each card has a fold too since Dec 18, 2026, with a class of its own, so this one is found by its exact tag."""
    start = html.index('<details class="fold">')
    return html[start:html.index("</details>", start)]


def shown(html: str) -> str:
    """The text of a page as a browser lays it out: what stands between two tags is joined with nothing added, so "<a>X</a>: y" reads "X: y"."""
    reader = Text()
    reader.feed(html)
    return " ".join("".join(reader.parts).split())


class Folds(HTMLParser):
    """Splits a page's text into what stands inside each <details class="fold"> and what stands outside every one of them."""

    def __init__(self):
        super().__init__()
        self.folds = []                     # one dict per fold: whether it is open, its summary's text and the text it holds
        self.outside = []                   # the text outside every fold
        self.links_outside = []             # the address of every link outside every fold
        self.articles_inside = 0            # company cards inside a fold, which must be none
        self.depth = 0
        self.in_summary = False
        self.spans = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "span":
            self.spans.append(attrs.get("class") in CUE_CLASSES)
        if tag == "details" and attrs.get("class") == "fold":
            self.depth += 1
            self.folds.append({"open": "open" in attrs, "summary": "", "text": ""})
        elif tag == "summary" and self.depth:
            self.in_summary = True
        elif tag == "a" and not self.depth:
            self.links_outside.append(attrs.get("href"))
        elif tag == "article" and self.depth:
            self.articles_inside += 1

    def handle_endtag(self, tag):
        if tag == "span" and self.spans:
            self.spans.pop()
        if tag == "details" and self.depth:
            self.depth -= 1
        elif tag == "summary":
            self.in_summary = False

    def handle_data(self, data):
        if any(self.spans):
            return                          # the new-tab cue
        if not self.depth:
            self.outside.append(data)
        elif self.in_summary:
            self.folds[-1]["summary"] += data
        else:
            self.folds[-1]["text"] += data


def folds_of(html: str) -> Folds:
    reader = Folds()
    reader.feed(html)
    for fold in reader.folds:
        fold["summary"], fold["text"] = " ".join(fold["summary"].split()), " ".join(fold["text"].split())
    reader.outside = " ".join("".join(reader.outside).split())
    return reader


def make(extract=None, companies=None, flags=None, sources=None, failing_database=False, trade_names=None, by_name=None, report_trade_names=None, places=None, **settings):
    """An app built from stand-ins, and a list that records every note the extraction step was handed."""
    companies = fx.load_companies() if companies is None else companies
    places = places or FakePlaces()
    handed = []

    def default_extract(note):
        handed.append(note)
        return dict(FIELDS)

    def wrapped(note):
        handed.append(note)
        return extract(note)

    search_backend = FakeBackend(companies if by_name is None else by_name, trade_names)   # one for the app's whole life, so a test can read what it was asked.
                                                                          # `by_name` is what the registered-name step brings back, when a test wants that to be fewer than every company

    @contextmanager
    def open_backends():
        if failing_database:
            raise ConnectionError("could not connect to the database")
        yield search_backend, FakeReportBackend(companies, fx.load_flags() if flags is None else flags, fx.load_sources() if sources is None else sources,
                                                **(report_trade_names or {})), places   # leg J1: the trade names a report reads, each with its expiration date

    app = create_app(CODE, wrapped if extract else default_extract, open_backends, **{"today": lambda: fx.BUILT_ON, **settings})
    app.state.search_backend = search_backend
    return app, handed


def as_user(app, name, code, address="127.0.0.1"):
    """A browser stand-in that sends this name and code with every request, as a browser does after its sign-in box."""
    browser = TestClient(app, client=(address, 50000))
    browser.auth = (name, code)
    return browser


def client_for(app, signed_in=True, address="127.0.0.1"):
    """A browser stand-in from this machine, with the right access code or with none."""
    return as_user(app, "anyone", CODE, address) if signed_in else TestClient(app, client=(address, 50000))


@pytest.fixture
def browser():
    app, _ = make()
    return client_for(app)


# --- Rule W8: private, and closed when a setting is forgotten ---------------------------------

def test_the_app_will_not_be_built_without_an_access_code():
    for missing in ("", None, " ", "   ", "\t"):                         # missing, empty, or only spaces: a slip of the keyboard is not a code
        with pytest.raises(RuntimeError, match="APP_ACCESS_CODE is not set"):
            create_app(missing, lambda note: dict(FIELDS), lambda: None)


def test_uvicorns_name_for_the_app_is_built_on_first_use_and_only_once(monkeypatch):
    # `uvicorn datum.web.app:app` asks the module for `app`. It is built then, once, and kept.
    built = []
    monkeypatch.setattr(web, "_app", None)
    monkeypatch.setattr(web, "create_app_from_environment", lambda: built.append("built") or "the app")
    assert web.app == "the app" and web.app == "the app" and built == ["built"]
    with pytest.raises(AttributeError):
        web.no_such_name


def test_importing_the_module_builds_no_app():
    # Read from the code's structure: at the top level of app.py nothing may CALL create_app or create_app_from_environment, inside
    # a try or not. If importing built the app, a test run on a machine that has a code set would start a real app without anyone asking.
    tree = ast.parse(inspect.getsource(web))
    top_level_calls = [getattr(call.func, "id", getattr(call.func, "attr", "")) for statement in tree.body
                       if not isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                       for call in ast.walk(statement) if isinstance(call, ast.Call)]
    assert "create_app" not in top_level_calls and "create_app_from_environment" not in top_level_calls
    assert "getLogger" in top_level_calls                                 # the check does see top-level calls: this one is there


def test_a_start_with_no_access_code_in_the_environment_fails(monkeypatch):
    # The real start reads APP_ACCESS_CODE from the environment. With none, building the app must raise, so that uvicorn stops.
    def from_an_empty_environment():
        return create_app("", lambda note: dict(FIELDS), lambda: None)

    monkeypatch.setattr(web, "_app", None)
    monkeypatch.setattr(web, "create_app_from_environment", from_an_empty_environment)
    with pytest.raises(RuntimeError, match="will not start"):
        web.app


EVERY_ADDRESS = [("GET", "/"), ("GET", "/terms"), ("GET", "/privacy"), ("GET", "/matching"), ("POST", "/search"), ("GET", "/search"), ("GET", "/company/T26000000001"), ("GET", "/company/nonsense"), ("GET", "/results/a-code"), ("GET", "/location"),
                 ("GET", "/robots.txt"), ("GET", "/static/pico.min.css"), ("GET", "/static/datum.css"), ("GET", "/static/README.md"),
                 ("GET", "/no-such-page"), ("GET", "/docs"), ("GET", "/openapi.json"), ("GET", "/healthz/extra"),
                 ("POST", "/healthz"), ("PUT", "/healthz"), ("OPTIONS", "/healthz"), ("DELETE", "/healthz"), ("HEAD", "/healthz"),   # only a plain GET of /healthz is open
                 ("GET", "/heal%0Athz"), ("GET", "/heal%09thz"), ("GET", "/healthz/"), ("GET", "//healthz"), ("GET", "/HEALTHZ")]
# The two with %0A and %09 hold a line break and a tab. Read one way they spell /healthz, and the router does not read them that way.


@pytest.mark.parametrize("method, path", EVERY_ADDRESS)
def test_every_address_but_healthz_answers_401_without_the_access_code(method, path):
    app, handed = make()
    for attempt in (client_for(app, signed_in=False), as_user(app, "anyone", "a wrong code"),
                    as_user(app, CODE, "")):     # no code, a wrong code, and the code typed as the NAME
        answer = attempt.request(method, path, data={"note": NOTE} if method == "POST" else None)
        assert answer.status_code == 401 and answer.text == "", (method, path)
        assert answer.headers["www-authenticate"].startswith("Basic ")   # this header is what makes a browser show its sign-in box
        assert answer.headers["x-robots-tag"] == "noindex, nofollow"     # even the refusal tells a crawler not to index
    assert handed == []                                                   # and the note of the refused POST never reached the extraction step


def test_a_hosted_app_lets_a_crawler_read_the_robots_file_without_the_code():
    # Question Q43, answered by Andres: /robots.txt is readable without the access code once the app is hosted. The app's only
    # switch for that is local_only=False, the setting a tunnel or a container needs, so the word is used loosely (question Q103).
    # The file still tells every crawler to stay out.
    hosted, _ = make(local_only=False)
    for address in ("203.0.113.9", "127.0.0.1"):                          # a crawler's address, and this machine's
        answer = client_for(hosted, signed_in=False, address=address).get("/robots.txt")
        assert (answer.status_code, answer.text) == (200, "User-agent: *\nDisallow: /\n"), address
        assert answer.headers["x-robots-tag"] == "noindex, nofollow"      # and the header still says it too
        assert "www-authenticate" not in answer.headers                   # no sign-in box is asked for
    local, _ = make()                                                     # on this Mac alone the file stays behind the code
    assert client_for(local, signed_in=False).get("/robots.txt").status_code == 401
    assert client_for(local).get("/robots.txt").status_code == 200


@pytest.mark.parametrize("method, path", [(method, path) for method, path in EVERY_ADDRESS if (method, path) != ("GET", "/robots.txt")]
                         + [("POST", "/robots.txt"), ("PUT", "/robots.txt"), ("HEAD", "/robots.txt"), ("OPTIONS", "/robots.txt"), ("DELETE", "/robots.txt"),
                            ("GET", "/robots.txt/"), ("GET", "//robots.txt"), ("GET", "/ROBOTS.TXT"), ("GET", "/robots.txt/extra"),
                            ("GET", "/robots%0A.txt"), ("GET", "/robots.txt%09"), ("GET", "/robots.txt%3F"), ("GET", "/robots.txt;x")])
def test_a_hosted_app_opens_nothing_but_a_plain_get_of_the_robots_file(method, path):
    # Every other address, and every other way of asking for the robots file, still answers 401 without the code, from a crawler's address.
    hosted, handed = make(local_only=False)
    answer = client_for(hosted, signed_in=False, address="203.0.113.9").request(method, path, data={"note": NOTE} if method == "POST" else None)
    assert answer.status_code == 401 and answer.text == "", (method, path)
    assert answer.headers["www-authenticate"].startswith("Basic ") and answer.headers["x-robots-tag"] == "noindex, nofollow"
    assert handed == []


def test_the_routes_the_app_really_has_are_all_in_the_list_above():
    # If a route is added and not listed, the test above would not cover it. This fails until the list is extended.
    app, _ = make()
    listed = {path for _, path in EVERY_ADDRESS}
    for route in app.routes:
        path = getattr(route, "path", "")
        example = path.replace("{document_number}", "T26000000001").replace("{code}", "a-code")
        assert path == "/healthz" or example in listed or any(known.startswith(path + "/") for known in listed), path


def test_healthz_says_ok_without_the_code_and_nothing_else(browser):
    app, _ = make()
    answer = client_for(app, signed_in=False).get("/healthz")
    assert (answer.status_code, answer.text) == (200, "ok") and answer.headers["content-type"].startswith("text/plain")
    assert answer.headers["x-robots-tag"] == "noindex, nofollow"


def test_the_access_code_is_compared_with_compare_digest(monkeypatch):
    # The brief asks for secrets.compare_digest, which takes the same time for a wrong first character as for a wrong last one.
    # A plain == would let the same requests in and keep the same ones out, so only watching the call can tell the two apart.
    calls = []
    real = web.secrets.compare_digest
    monkeypatch.setattr(web.secrets, "compare_digest", lambda given, expected: calls.append((given, expected)) or real(given, expected))
    app, _ = make()
    assert client_for(app).get("/").status_code == 200 and as_user(app, "anyone", "a wrong code").get("/").status_code == 401
    assert calls == [(CODE.encode(), CODE.encode()), (b"a wrong code", CODE.encode())]   # once per request, as bytes, the given code first


def test_the_framework_describes_itself_at_no_address():
    app, _ = make()
    assert (app.docs_url, app.redoc_url, app.openapi_url) == (None, None, None)
    browser = client_for(app)
    for address in ("/docs", "/redoc", "/openapi.json"):
        assert browser.get(address).status_code == 404                    # with the code too: there is no such page


def test_a_page_that_fails_in_a_way_nobody_foresaw_answers_an_empty_500_and_logs_only_the_kind(caplog, capfd):
    # A company whose source address is not a web address cannot become a Fact, so building the shortlist raises. The error's own
    # message quotes the value. Uvicorn would print that message and the code around it. The app has to stop it first.
    broken = replace(next(c for c in fx.load_companies() if c.document_number == fx.LIEN_COMPANY), source_url="ftp://see-the-secretary/file")
    app, _ = make(companies=[broken])
    with caplog.at_level(logging.DEBUG):
        answer = client_for(app).post("/search", data={"note": NOTE})
    assert (answer.status_code, answer.text) == (500, "") and answer.headers["x-robots-tag"] == "noindex, nofollow"
    printed = "".join(capfd.readouterr())
    for text in (caplog.text, printed):
        assert "see-the-secretary" not in text and "Traceback" not in text and "Invented Air Conditioning" not in text
    assert "a page failed: ValueError" in caplog.text or "a page failed: ValidationError" in caplog.text


def test_a_form_the_search_box_did_not_send_gets_a_plain_page_that_describes_nothing(browser):
    answer = browser.post("/search", files={"note": ("jane-doe-contract.pdf", b"the contents of a file", "application/pdf")})   # a file where the note should be
    assert answer.status_code == 400 and "That could not be read as a search. Type the business's name in the box." in seen(answer.text)
    assert "jane-doe" not in answer.text and "contents of a file" not in answer.text and "detail" not in answer.text


def test_any_user_name_is_accepted_and_only_the_code_counts(browser):
    app, _ = make()
    for name in ("", "andres", "x" * 200):
        assert as_user(app, name, CODE).get("/").status_code == 200


def test_a_malformed_sign_in_header_is_refused_and_does_not_crash():
    assert code_given("Basic " + "YW55b25lOmEtY29kZQ==") == "a-code"         # "anyone:a-code"
    for header in (None, "", "Bearer abc", "Basic", "Basic !!!not-base64!!!", "Basic " + "bm9jb2xvbg==", "Basic /w=="):   # the last two: no colon, and bytes that are not text
        assert code_given(header) is None, header
    app, _ = make()
    for header in ("Bearer abc", "Basic !!!", "Basic /w=="):
        assert TestClient(app, client=("127.0.0.1", 50000), headers={"Authorization": header}).get("/").status_code == 401


def test_a_request_from_another_machine_is_refused_even_with_the_code():
    # During this phase the app is for this Mac only. uvicorn is told to listen on 127.0.0.1, and the app checks again.
    app, handed = make()
    for address in ("192.168.1.20", "10.0.0.5", "8.8.8.8", "testclient", ""):
        answer = client_for(app, address=address).post("/search", data={"note": NOTE})
        assert answer.status_code == 403 and answer.text == "" and answer.headers["x-robots-tag"] == "noindex, nofollow", address
        assert client_for(app, address=address).get("/healthz").status_code == 403
    assert handed == []
    assert client_for(app, address="::1").get("/").status_code == 200    # the other address that means "this machine"
    opened, _ = make(local_only=False)                                   # the switch a later phase will use, behind a real host
    assert client_for(opened, address="192.168.1.20").get("/").status_code == 200


def test_only_the_exact_word_yes_lets_another_machine_in():
    # APP_ALLOW_OTHER_MACHINES is for testing on a phone. Unset, misspelled or set to anything else, the app stays with this Mac.
    assert other_machines_allowed("yes") is True
    for setting in (None, "", "Yes", "YES", "y", "1", "true", "yes ", " yes", "no"):
        assert other_machines_allowed(setting) is False, setting


# --- Rule W8: search engines are told not to index, in three places ------------------------------

def test_the_three_no_index_signals_are_present(browser):
    pages = [browser.get("/"), browser.post("/search", data={"note": NOTE}), browser.get("/company/" + fx.LIEN_COMPANY),
             browser.get("/company/nonsense"), browser.get("/no-such-page"), browser.post("/search", data={"note": ""})]
    for answer in pages:
        assert '<meta name="robots" content="noindex, nofollow">' in answer.text      # 1. the meta tag, on every page
        assert answer.headers["x-robots-tag"] == "noindex, nofollow"                  # 2. the header, on every answer
    robots = browser.get("/robots.txt")
    assert (robots.status_code, robots.text) == (200, "User-agent: *\nDisallow: /\n")   # 3. the robots file: every crawler, every address


def test_every_answer_carries_the_headers_that_keep_a_page_out_of_caches_and_other_sites(browser):
    for answer in (browser.get("/"), browser.post("/search", data={"note": NOTE}), browser.get("/company/" + fx.LIEN_COMPANY), browser.get("/static/datum.css")):
        assert answer.headers["cache-control"] == "no-store" and answer.headers["referrer-policy"] == "no-referrer"
        assert answer.headers["x-content-type-options"] == "nosniff"
        assert answer.headers["content-security-policy"] == ("default-src 'none'; style-src 'self'; script-src 'self'; font-src 'self'; img-src 'self'; "
                                                             "form-action 'self' https://search.sunbiz.org; base-uri 'none'; frame-ancestors 'none'")   # the whole policy, word for word.
        # Dec 17, 2026: a form may be sent to this app and to the state's corporate search, by its exact host and scheme, and nowhere else
        # Leg E1 added the app's own fonts (font-src) and its script files (script-src 'self'), one then and two since leg H1, and took away pictures written into a file
        # (data:), which only Pico CSS needed. A script written into a page is still refused, because the text pinned above has no 'unsafe-inline'.


# --- The search ---------------------------------------------------------------------------------

def test_a_note_that_names_a_business_gives_a_shortlist_with_the_right_company_first(browser):
    answer = browser.post("/search", data={"note": NOTE})
    assert answer.status_code == 200
    names = re.findall(r'<h2><a href="/company/(T\d{11})\?from=([A-Za-z0-9_-]{16,})">([^<]+)</a></h2>', answer.text)
    assert names[0][0] == fx.LIEN_COMPANY and names[0][2] == "INVENTED AIR CONDITIONING, LLC" and len(names) == 5
    assert len({token for _, token, _ in names}) == 1                     # one random token for the whole shortlist
    text = seen(answer.text)
    assert "Is this the company you mean?" in text and "No, show 4 other companies" in text   # the name and the city fit this company alone (decision d42)
    assert "Read as: Invented Air Conditioning, Boynton Beach Edit" in text and 'You typed the business name "Invented Air Conditioning" and the city "Boynton Beach".' in text   # once, in the closed fold under the list
    # The card as redesigned on Dec 18, 2026: the address beside a pin, the street in title case over the city and state, then the two tags. Since Dec 24 the source stands on the card with the day it was fetched, and no reason does.
    assert "INVENTED AIR CONDITIONING, LLC 1 Invented Way Boynton Beach, FL Active with the state · Name and place match Open the report Source Florida Division of Corporations (Sunbiz) record, document number T26000000001 Fetched about Oct 22, 2026" in text
    assert (map_street("1 Invented Way") + '<span class="unseen">, </span><span class="place as-recorded">Boynton Beach, FL</span>' + MAP_CUE + '</span></a></p>') in answer.text
    assert answer.text.count('<span class="street as-recorded">') == 4    # four of the five cards: the fifth company's record has no address, and its card says nothing of one
    assert answer.text.count('<p class="where">') == 4 and answer.text.count('<svg class="pin"') == 4   # no pin without an address beside it
    assert "ACTIVE" not in re.sub(r"INVENTED [A-Z ,]+", "", text)        # the status is a tag now, and no reason says it in capitals
    # Rule W1: each company on the list is followed by where to check it and when it was fetched.
    assert text.count("Source Florida Division of Corporations (Sunbiz) record, document number T") == 5 and text.count("Fetched about Oct 22, 2026") == 5


def test_the_typed_note_is_never_shown_back_and_never_part_of_an_address(browser):
    answer = browser.post("/search", data={"note": NOTE})
    for word in PRIVATE + (NOTE,):
        assert word not in answer.text, word                              # not in the page, visible or hidden
    links = re.findall(r'href="([^"]+)"', answer.text)
    maps = [link for link in links if link.startswith(MAPS)]
    assert links and not [link for link in links if link not in maps and ("invented" in link.lower() or "boynton" in link.lower())]   # no address carries even the extracted fields
    # A link to a map (Dec 18, 2026) does carry an address, and it is the company's own, from the state's record: each one is a fixture
    # company's street, city and state and nothing more. It fails if a map link is built from anything that was typed.
    on_record = {MAPS + f"{c.principal_address_1}, {c.principal_city}, {c.principal_state}".replace(",", "%2C").replace(" ", "+") for c in fx.load_companies() if c.principal_address_1}
    assert len(maps) == 4 and set(maps) <= on_record
    # The same with a street typed: the note's street is on no link, a map's included, in either letter case.
    typed = client_for(make(extract=lambda note: {**FIELDS, "street": "9 Typed Lane"})[0]).post("/search", data={"note": NOTE}).text
    hrefs = re.findall(r'href="([^"]+)"', typed)
    assert [link for link in hrefs if link.startswith(MAPS)] and not [link for link in hrefs if "typed" in link.lower()]
    assert re.fullmatch(r"http://testserver/results/[A-Za-z0-9_-]{22}", str(answer.url))   # the note travelled in the body of the POST, and the list's address is a random code (decision d44)
    assert 'autocomplete="off"' in answer.text                            # the browser is told not to keep what is typed in the box


def test_the_note_reaches_the_extraction_step_and_nothing_else():
    app, handed = make()
    client_for(app).post("/search", data={"note": "  " + NOTE + "  "})
    assert handed == [NOTE]                                               # one call, with the note trimmed of the spaces around it


def test_nothing_about_a_search_is_written_to_a_log(caplog):
    # Rule W6. Every logger is captured at its most talkative level while a search, a failed search and a report run.
    def broken(note):
        raise ValueError(f"No fields returned for: {note!r}")            # the worst case: an error that quotes the note

    with caplog.at_level(logging.DEBUG):
        app, _ = make()
        browser = client_for(app)
        page = browser.post("/search", data={"note": NOTE})
        browser.get(re.search(r'href="(/company/[^"]+)"', page.text).group(1))
        failing, _ = make(extract=broken)
        assert client_for(failing).post("/search", data={"note": NOTE}).status_code == 503
    logged = caplog.text
    for word in PRIVATE + (NOTE, "invented air conditioning", "Invented Air Conditioning", "No fields returned"):
        assert word not in logged, word                                   # not the note, not the extracted name, not the error's own words
    assert "the extraction step failed: ValueError" in logged             # only the kind of error is logged


def box(html):
    """What stands in the search box."""
    found = re.search(r'<input id="note"[^>]* value="([^"]*)"', html)
    return found and found.group(1)


@pytest.mark.parametrize("fields, companies, words, heading", [
    ({"business_name": "Invented Air Conditioning", "city": "Boynton Beach", "street": "1 Invented Way", "zip_code": "33426"}, None, "Invented Air Conditioning, 1 Invented Way, Boynton Beach, 33426", "Is this the company you mean?"),
    ({"business_name": "", "city": "", "street": "8586 palm pwwy", "is_specific": False}, "one", "8586 palm pwwy", "Companies by principal address"),
    ({"business_name": "Zzqx", "city": "Tampa", "street": ""}, None, "Zzqx, Tampa", None),                               # nobody by that name
    ({"business_name": "a man", "city": "Tampa", "street": "8586 palm pwwy", "is_specific": False}, None, "8586 palm pwwy, Tampa", None),   # nobody at that address, and the name that was no business is not shown
])
def test_the_search_comes_back_as_it_was_read_in_the_box_and_above_the_results(fields, companies, words, heading):
    note = {"is_specific": True, "zip_code": "", **fields}
    app, _ = make(extract=lambda typed: dict(note), companies=at_palm_pkwy() if companies else None, by_name=[] if fields["business_name"] == "Zzqx" else None)
    answer = client_for(app).post("/search", data={"note": "a secret NOTE-MARK"})
    assert box(answer.text) == words and "NOTE-MARK" not in answer.text and "a man" not in answer.text
    assert answer.text.count('<a href="#note">Edit<span class="unseen"> your search</span></a>') == (1 if heading else 0)
    if heading:
        assert heading in answer.text and f"Read as: {words}" in seen(answer.text)
        cards = re.findall(r"<article>.*?</article>", answer.text, flags=re.DOTALL)
        for card in cards:                  # the button opens what the name opens, and a screen reader hears whose report it is
            name = re.search(r'<h\d><a href="([^"]+)">([^<]+)</a>', card)
            assert f'<p class="open-report"><a href="{name[1]}">Open the report<span class="unseen"> for {name[2]}</span></a></p>' in card


def test_the_box_holds_the_words_after_every_other_answer_to_a_search():
    by_address = {"business_name": "", "city": "", "street": "8586 palm pwwy", "is_specific": False}
    crowded = client_for(make(extract=lambda note: dict(by_address), companies=at_palm_pkwy(active=40, inactive=11))[0]).post("/search", data={"note": "x"})
    failed = client_for(make(extract=lambda note: dict(by_address), failing_database=True)[0]).post("/search", data={"note": "x"})
    assert wording.ADDRESS_TOO_MANY in seen(crowded.text) and failed.status_code == 503
    assert box(crowded.text) == box(failed.text) == "8586 palm pwwy"


def test_the_box_is_empty_when_nothing_was_read_and_filled_when_the_search_failed_after_that():
    assert box(client_for(make()[0]).get("/").text) is None
    def broken(note):
        raise ValueError
    assert box(client_for(make(extract=broken)[0]).post("/search", data={"note": "NOTE-MARK"}).text) is None
    failed = client_for(make(failing_database=True)[0]).post("/search", data={"note": "NOTE-MARK"})
    assert failed.status_code == 503 and box(failed.text) == "Invented Air Conditioning, Boynton Beach"
    quoted = {"business_name": 'A" onfocus="x', "city": "", "street": "", "is_specific": True}
    assert ' onfocus="x' not in client_for(make(extract=lambda note: quoted)[0]).post("/search", data={"note": "x"}).text


def test_a_vague_note_asks_for_a_business_and_shows_no_company():
    # Acceptance test A2: "the pool guy off race track rd" names no business. Working rule S7: its street has no house number, so it
    # still asks for more. The app holds a company whose street IS Race Track Rd, and a search by address would list it.
    on_that_road = replace(next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY), principal_address_1="12 RACE TRACK RD")
    app, _ = make(companies=fx.load_companies() + [replace(on_that_road, document_number="T26000000099")],
                  extract=lambda note: {"business_name": "pool service", "city": "", "street": "Race Track Rd", "is_specific": False})
    answer = client_for(app).post("/search", data={"note": "the pool guy off race track rd"})
    text = seen(answer.text)
    assert answer.status_code == 200 and "That describes a business but doesn't name one. Add its name, or its street address beginning with the house number." in text
    assert app.state.search_backend.address_calls == [] and app.state.search_backend.calls == []   # neither search ran: a street alone matches thousands of companies
    assert "INVENTED" not in answer.text and "/company/" not in answer.text and "Document number" not in text   # no company at all
    assert "race track" not in answer.text.lower() and "pool" not in answer.text.lower()   # and nothing of the note or of what was read from it
    assert '<form method="post" action="/search">' in answer.text and box(answer.text) is None   # the box is there to try again, and empty


def test_a_description_that_is_a_registered_name_keeps_the_question_and_lists_who_goes_by_it():
    # Decision d50. THE PAINTER is a registered name and a description, so the page asks and lists. It fails if the question goes,
    # if a company with a longer name or an inactive one is listed, or if a street, or no name at all, still starts the lookup.
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    def company(number, name, **changed):
        return replace(base, document_number=f"T2600000040{number}", entity_name=name, name_key=name_key(name), **changed)
    people = [company(1, "THE ZENTRIQ PAINTER LLC"), company(2, "ZENTRIQ PAINTER, INC."), company(3, "ZENTRIQ PAINTER SUPPLY LLC"), company(4, "ZENTRIQ PAINTER CORP", status_code="I")]
    def answer(people=people, **fields):
        read = {"business_name": "Zentriq painter", "city": "", "street": "", "is_specific": False, **fields}
        return client_for(make(extract=lambda note: read, companies=people, by_name=people)[0]).post("/search", data={"note": "a note"})
    page = answer()
    assert set(re.findall(r'href="/company/(T\d+)', page.text)) == {"T26000000401", "T26000000402"}
    text = seen(page.text)
    assert f"{wording.MAYBE_ITS_NAME_HEADING} " in text and wording.MAYBE_ITS_NAME_MANY in text and page.text.index("add its name or its street address") < page.text.index("<article>")
    assert "Read as: Zentriq painter" in text and "match the name you typed" not in text and wording.PLACE_HINT not in text   # the question stands in for the line about a tie and for the one about a place
    assert wording.MAYBE_ITS_NAME_ONE in seen(answer(people[:1]).text)
    for asked in (answer(street="Race Track Rd"), answer(business_name=""), answer(business_name="Pool guy"), answer(business_name="<UNKNOWN>", people=[company(5, "UNKNOWN LLC")])):
        assert wording.ASK_FOR_A_BUSINESS_ON_A_PAGE in seen(asked.text) and "/company/" not in asked.text


def test_a_list_under_the_question_says_that_more_active_companies_go_by_the_name_and_counts_nobody():
    # Seven active and three inactive companies of one name. The first version said "2 more companies have the name you typed", and there were five.
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    people = [replace(base, document_number=f"T2600000070{n}", entity_name="ZENTRIQ PAINTER LLC", name_key="ZENTRIQ PAINTER LLC", status_code="I" if n > 6 else "A") for n in range(10)]
    def answer(people, **fields):
        read = {"business_name": "Zentriq painter", "city": "", "street": "", "is_specific": False, **fields}
        return seen(client_for(make(extract=lambda note: read, companies=people, by_name=people)[0]).post("/search", data={"note": "a note"}).text)
    more = "At least 1 more active company has that name, or one very close to it, and is not on this list."
    assert f"{more} {wording.PLACE_HINT}" in answer(people) and "more companies" not in answer(people)
    assert more in answer(people, city="Miami") and wording.PLACE_HINT not in answer(people, city="Miami")   # a place was typed, so none is asked for
    assert more not in answer(people[:5]) and more not in answer(people[:5] + people[7:])                    # five active ones: nobody is left out


def test_a_description_is_still_asked_about_when_the_database_is_down():
    app, _ = make(extract=lambda note: {"business_name": "Painter", "city": "", "street": "", "is_specific": False}, failing_database=True)
    answer = client_for(app).post("/search", data={"note": "the painter"})
    assert answer.status_code == 200 and wording.ASK_FOR_A_BUSINESS_ON_A_PAGE in seen(answer.text)


def test_the_note_is_on_no_page_whatever_goes_wrong(caplog, capfd):
    # Rule W6, for every way a search can end. Each page is searched for the note, in the text a person sees and in the page's source.
    def broken(note):
        raise RuntimeError(f"the model said nothing about {note!r}")

    endings = {
        "a shortlist": make(),
        "extraction failed": make(extract=broken),
        "the reply has no name": make(extract=lambda note: {**FIELDS, "business_name": None}),
        "the database is down": make(failing_database=True),
        "no company is close": make(companies=[]),
        "the note names no business": make(extract=lambda note: {**FIELDS, "is_specific": False}),
        "the companies at an address": make(extract=lambda note: dict(BY_ADDRESS), companies=at_palm_pkwy()),
        "no company at the address": make(extract=lambda note: dict(BY_ADDRESS)),
        "too many companies at the address": make(extract=lambda note: dict(BY_ADDRESS), companies=at_palm_pkwy(active=51, inactive=0)),
        "the database is down for an address": make(extract=lambda note: dict(BY_ADDRESS), failing_database=True),
    }
    with caplog.at_level(logging.DEBUG):
        for ending, (app, _) in endings.items():
            answer = client_for(app).post("/search", data={"note": NOTE})
            for word in PRIVATE + (NOTE,):
                assert word not in answer.text, (ending, word)
    printed = "".join(capfd.readouterr())                                 # what the app printed, which under Uvicorn is the server's log too
    for word in PRIVATE + (NOTE, "the model said nothing"):
        assert word not in caplog.text and word not in printed, word


def test_a_reply_with_no_business_name_is_an_extraction_failure_and_is_logged_as_one(caplog):
    with caplog.at_level(logging.DEBUG):
        for name in (None, 7, ["Acme"]):
            app, _ = make(extract=lambda note, name=name: {**FIELDS, "business_name": name})
            assert client_for(app).post("/search", data={"note": NOTE}).status_code == 503
    assert caplog.text.count("the extraction step failed: ") == 3 and "the search failed" not in caplog.text   # the fault is the reply's, not the database's
    empty, _ = make(extract=lambda note: {**FIELDS, "business_name": "   "})
    answer = client_for(empty).post("/search", data={"note": NOTE})       # a reply that calls the note specific and gives no name names no business
    assert answer.status_code == 200 and "That describes a business but doesn't name one." in seen(answer.text) and "/company/" not in answer.text


def test_a_failed_extraction_says_the_search_is_unavailable_and_shows_no_company():
    for error in (ValueError("x"), RuntimeError("x"), KeyError("city"), ConnectionError("x")):
        def broken(note, error=error):
            raise error

        app, _ = make(extract=broken)
        answer = client_for(app).post("/search", data={"note": NOTE})
        assert answer.status_code == 503 and "The search is unavailable right now, so no company is shown." in seen(answer.text)
        assert "Try again" not in answer.text                             # a wrong key does not pass in a few minutes, so the page does not say it will
        assert "INVENTED" not in answer.text and "/company/" not in answer.text
    for missing in FIELDS:                                                # a reply with any one field missing is a failed extraction too
        app, _ = make(extract=lambda note, missing=missing: {name: value for name, value in FIELDS.items() if name != missing})
        answer = client_for(app).post("/search", data={"note": NOTE})
        assert answer.status_code == 503 and "INVENTED" not in answer.text, missing


def test_a_database_that_cannot_be_reached_says_unavailable_and_never_shows_an_error(caplog):
    app, _ = make(failing_database=True)
    browser = client_for(app)
    with caplog.at_level(logging.DEBUG):
        search = browser.post("/search", data={"note": NOTE})
        report = browser.get("/company/" + fx.LIEN_COMPANY)
    assert search.status_code == 503 and "The search is unavailable right now" in seen(search.text)
    assert report.status_code == 503 and "The report is unavailable right now." in seen(report.text) and "Try again" not in report.text
    for answer in (search, report):
        assert "could not connect" not in answer.text and "ConnectionError" not in answer.text and "Traceback" not in answer.text
    assert "the search failed: ConnectionError" in caplog.text and "the report failed: ConnectionError" in caplog.text
    assert "could not connect" not in caplog.text                         # the kind of error is logged, and never what the error said


def test_an_empty_or_far_too_long_note_is_never_sent_to_the_extraction_step():
    app, handed = make()
    browser = client_for(app)
    for note, sentence in (("", "Nothing was typed. Type the business's name with its city or ZIP code, or a street address that begins with its house number."),
                           ("   ", "Nothing was typed. Type the business's name with its city or ZIP code, or a street address that begins with its house number."),
                           ("x" * 501, "That is too long to search for. Type the business's name with its city or ZIP code, or a street address that begins with its house number.")):
        answer = browser.post("/search", data={"note": note})
        assert answer.status_code == 200 and sentence in seen(answer.text) and "x" * 40 not in answer.text
    assert browser.post("/search").status_code == 200                     # a POST with no field at all is an empty note, not an error page
    assert handed == []
    browser.post("/search", data={"note": "x" * 500})
    assert handed == ["x" * 500]                                          # exactly at the limit is still searched


def test_a_name_no_company_is_close_to_says_so():
    app, _ = make(companies=[], extract=lambda note: {**FIELDS, "street": "Race Track Rd"})
    text = seen(client_for(app).post("/search", data={"note": NOTE}).text)
    assert "No company with a name close to that was found. Check the spelling of the business's name." in text and "Which company" not in text
    # The page says what the extraction step read, the street included, so the contractor can see WHAT was searched for.
    assert 'I read that as: the business name "Invented Air Conditioning", the city "Boynton Beach", the street "Race Track Rd"' in text


def test_a_possible_match_carries_a_caution_on_the_shortlist_and_on_its_report():
    # The terminal asks "Make the report anyway?" before it reports on a Possible match. A page cannot ask, so the card's label says what
    # did not match, and the report says it in a sentence at its top (decision d42).
    caution = "The name is only similar to the one you typed, and you gave no house number, city or ZIP code to compare. Check that this is the company you mean."
    app, _ = make(extract=lambda note: {"business_name": "Invented Air Cooling", "city": "", "street": "", "is_specific": True})
    browser = client_for(app)
    shortlist = browser.post("/search", data={"note": "invented air cooling"})
    cards = shortlist.text.split("<article>")[1:]
    assert len(cards) == 5 and all('<span class="tag">Similar name</span>' in card and "Check that" not in card for card in cards)
    report = browser.get(re.search(r'href="(/company/[^"]+)"', shortlist.text).group(1))
    text = seen(report.text)
    assert "· similar name (" in text and "match level" not in text and text.count(caution) == 1 and text.index(caution) < text.index("found in")   # at the top, before the summary line
    strong, _ = make()
    browser = client_for(strong)
    shortlist = browser.post("/search", data={"note": NOTE})
    first_card = shortlist.text.split("<article>")[1]
    assert '<span class="tag">Name and place match</span>' in first_card
    assert "Check that this is" not in browser.get(re.search(r'href="(/company/T26000000001[^"]+)"', shortlist.text).group(1)).text   # both agree: no caution
    assert "Check that this is" not in browser.get("/company/" + fx.LIEN_COMPANY).text             # and a report opened by its number claims no match at all
    # The same name in another city, and another name in the typed one: each label says which half agreed, and so does each report.
    mixed, _ = make(extract=lambda note: {**FIELDS, "city": "Tampa"})   # the air-conditioning company has the name and another city. The roofing company is in Tampa
    browser = client_for(mixed)
    page = browser.post("/search", data={"note": NOTE}).text
    labels = {re.search(r"T\d{11}", card).group(0): re.search(r'<span class="tag">([^<]*(?:name|match)[^<]*)</span>', card).group(1) for card in page.split("<article>")[1:]}
    assert labels[fx.LIEN_COMPANY] == "Only the name matches" and labels[fx.INACTIVE_COMPANY] == "Similar name, place matches" and list(labels.values()).count("Similar name only") == 3
    said = {fx.INACTIVE_COMPANY: "The place matches, and the name is only similar to the one you typed."}
    for number in labels:
        report = seen(browser.get(re.search(rf'href="(/company/{number}[^"]+)"', page).group(1)).text)
        if number == fx.LIEN_COMPANY:       # the line with both cities says what the caution would, so it stands alone (decision d47)
            assert "The city may be different. You typed Tampa. The state has Boynton Beach, FL." in report and "Check that this is" not in report
            continue
        assert said.get(number, "The name is only similar to the one you typed, and nothing Datum compared puts this company in the place you typed.") + " Check that this is the company you mean." in report, number
    # The very name, typed with no place: nothing was left out of what could be compared, so the report has no caution, as before.
    bare = client_for(make(extract=lambda note: {**FIELDS, "city": ""})[0])
    page = bare.post("/search", data={"note": NOTE}).text
    assert '<span class="tag">Name matches</span>' in page.split("<article>")[1] and "Which company do you mean?" in page   # and with no place typed, no company stands alone
    assert "Check that this is" not in bare.get(re.search(rf'href="(/company/{fx.LIEN_COMPANY}[^"]+)"', page).group(1)).text


def test_a_company_found_through_a_trade_name_says_so_on_its_card_with_the_registration_and_its_own_source():
    # Leg F2 (question Q66). The company's registered name is not what was typed, and one of its active trade names is.
    companies = fx.load_companies()
    owner = next(c for c in companies if c.document_number == fx.NO_FLAG_COMPANY)
    registered = TradeName(
        document_number=owner.document_number, trade_name="SUNNY SUBS BARTRAM PARK", registration_number="X26000900001", status="active",
        filed_date=fx.BUILT_ON, expiration_date=fx.BUILT_ON.replace(year=fx.BUILT_ON.year + 5), source_url="https://dos.fl.gov/sunbiz/search/",
        fetched_at=datetime(2026, 12, 3, 20, 41, 49, tzinfo=timezone.utc), fetched_at_is_approximate=False,   # another day than the company record's, and measured
    )
    assert owner.fetched_at.date() != registered.fetched_at.date()        # so the two fetch dates on the card can be told apart
    fields = {"business_name": "Sunny Subs Bartram Park", "city": "", "street": "", "is_specific": True}
    others = [c for c in companies if c is not owner]                     # the registered-name step does not bring the owner back: its own name is nothing like what was typed
    app, _ = make(extract=lambda note: dict(fields), trade_names=[(owner, registered)], by_name=others)
    browser = client_for(app)
    shortlist = browser.post("/search", data={"note": "sunny subs bartram park"})
    first_card = shortlist.text.split("<article>")[1].split("</article>")[0]
    assert fx.NO_FLAG_COMPANY in first_card                               # the company registered under the typed name comes first ...
    assert '<span class="tag">Name matches</span>' in first_card          # ... and a trade name of it is what was typed
    assert map_street(wording.title_case(owner.principal_address_1)) in first_card   # a card that can be picked: it carries its street (Dec 18, 2026)
    # The redesign of Dec 18, 2026: the matched trade name stands under the company's name in a pill, as the registration writes it, and no other trade name does.
    assert '<p class="trades-as"><span class="trade-name"><span class="trade-label">Trades as</span> <span class="as-recorded">SUNNY SUBS BARTRAM PARK</span></span></p>' in first_card
    assert first_card.index("</h2>") < first_card.index('<p class="trades-as">') < first_card.index('<p class="where">') < first_card.index('<p class="tags">')
    assert why_of(shortlist.text)[owner.entity_name] == "Its trade name is the name you typed."   # said once, in the page's one fold
    assert "<details" not in first_card and '<p class="reason' not in first_card   # the pill explains the label, so the card has no sentence, and its sources are in view
    assert "https://" not in seen(first_card)                             # no address stands as text anywhere on the card
    assert trade_source_line("X26000900001") in first_card                # the registration's number, its OWN fetch date, and a link that says what it opens
    assert first_card.count('href="https://dos.fl.gov/sunbiz/search/"') == 1   # the state's search page is linked once
    assert seen(first_card).count("Fetched") == 2 and seen(first_card).count("Fetched Dec 3, 2026") == 1   # and the company record's, another date, on the line above it
    assert "is similar" not in seen(first_card) and "not found by its registered name" not in seen(first_card)   # only the trade name brought it back, so its own name is not called similar,
    assert "out of 100" not in seen(shortlist.text)                       # and no page gives a number for how alike two names are
    other_cards = [card.split("</article>")[0] for card in shortlist.text.split("<article>")[2:]]
    assert other_cards and all("rade name" not in card and "trades-as" not in card for card in other_cards)   # no other company gets the pill or the sentence
    assert app.state.search_backend.trade_name_calls == [("SUNNY SUBS BARTRAM PARK", 200), ("SUNNY SUB S BARTRAM PARK", 200)]   # the second question looks for a registered SUB'S
    report = seen(browser.get(re.search(r'href="(/company/' + fx.NO_FLAG_COMPANY + r'[^"]+)"', shortlist.text).group(1)).text)
    assert "· name matches (" in report and "not found by its registered name" in report
    assert "The name matches, and you gave no house number, city or ZIP code to compare. Check that this is the company you mean." in report
    assert "trade under" not in report and "X26000900001" not in report   # the report's line about how its company was identified stands under the COMPANY's source,
                                                                          # so the registration, which has a source and a date of its own, is not stated there
    banned = re.compile(r"\b(" + "|".join(wording.BANNED_WORDS) + r")\b", re.IGNORECASE)
    assert not banned.search(seen(shortlist.text)) and not banned.search(wording.EVIDENCE_TRADE_NAME)   # rule W4 holds for the new line
    assert not banned.search(seen(shortlist.text.replace("<details", "<details open")))   # and for what the closed folds hold


def test_an_inactive_company_is_marked_beside_its_name_on_the_shortlist_and_the_words_are_said_once():
    # Working rule S10 (leg D2). On Nov 24 the first company on Andres's shortlist was inactive, and the only sign of it was the
    # last line of its reasons. The fixture's roofing company is inactive and the other four on this list are active.
    answer = client_for(make()[0]).post("/search", data={"note": NOTE})
    cards = {re.search(r"document number (T\d{11})", card).group(1): card for card in answer.text.split("<article>")[1:]}
    assert len(cards) == 5
    inactive = cards[fx.INACTIVE_COMPANY]
    assert re.search(r'<h2><a href="/company/T26000000003\?from=[^"]+">INVENTED ROOFING CORP</a></h2>', inactive)
    assert '<p class="tags"><span class="tag">Inactive with the state</span> <span class="dot">·</span> <span class="tag">' in inactive   # the first tag of the row, a plain outlined one (Dec 18, 2026)
    assert inactive.count("Inactive with the state") == 1 and "INACTIVE" not in inactive   # said once: the words are no longer among the reasons
    assert not re.findall(r"<li[^>]*>[^<]*nactive[^<]*</li>", inactive, flags=re.IGNORECASE)
    # The report of that company keeps every fact it had (the brief: "Keep every other fact the report shows today, in the same
    # words"). The line that says how it was identified still gives its status. Round 1 of the review found my first version dropped it.
    browser = client_for(make()[0])
    link = re.search(r'href="(/company/T26000000003\?from=[^"]+)"', browser.post("/search", data={"note": NOTE}).text).group(1)
    identified = re.search(r"How this company was identified:</strong>([^<]+)</p>", browser.get(link).text).group(1)
    assert "INACTIVE with the state) · chosen by the user from a shortlist." in identified
    for number, card in cards.items():
        if number != fx.INACTIVE_COMPANY:
            assert "Inactive with the state" not in card and '<p class="tags"><span class="tag soft">Active with the state</span> <span class="dot">·</span> <span class="tag">' in card, number   # an active company's tag, on the soft teal
            assert card.count("Active with the state") == 1 and not re.findall(r"<li[^>]*>[^<]*ACTIVE[^<]*</li>", card), number   # and the status is no longer a reason
    # A company with no status on record is not marked: no status is not "inactive" (CLAUDE.md rule 3).
    no_status = [replace(c, status_code=None) if c.document_number == fx.INACTIVE_COMPANY else c for c in fx.load_companies()]
    unknown = client_for(make(companies=no_status)[0]).post("/search", data={"note": NOTE}).text
    assert "Inactive with the state" not in unknown and '<span class="tag">Status not on record</span>' in unknown and unknown.count("Active with the state") == 4
    # A Strong company that did not fit on the list is shown under it with no link. It is marked the same way.
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    seven = [replace(base, document_number=f"T2600000010{n}", entity_name=f"INVENTED AIR {suffix}", name_key=f"INVENTED AIR {suffix}", status_code="I" if suffix == "LTD" else "A")
             for n, suffix in enumerate(("LLC", "INC", "CORP", "CO", "LTD", "LP", "PA"), start=1)]
    under = client_for(make(companies=seven, extract=lambda note: {"business_name": "Invented Air", "city": "", "street": "", "is_specific": True})[0]).post("/search", data={"note": "invented air"})
    marked = next(card for card in under.text.split("<article>")[1:] if "<h2>INVENTED AIR LTD</h2>" in card)
    assert '<span class="tag">Inactive with the state</span>' in marked and under.text.count("Inactive with the state") == 1


def test_a_value_is_shown_with_the_spaces_the_record_holds():
    # Thousands of companies have a city such as FORT  LAUDERDALE, with two spaces, and a browser shows one. The page keeps the record's
    # own spacing wherever it shows a value. Since question Q41 the comparison reads a city as words, so "Fort Lauderdale" now agrees
    # with that record, and this test types another city to get the line that quotes the record.
    base = next(c for c in fx.load_companies() if c.document_number == fx.LIEN_COMPANY)
    app, _ = make(companies=[replace(base, principal_city="FORT  LAUDERDALE")], extract=lambda note: {**FIELDS, "city": "Lauderdale"})
    answer = client_for(app).post("/search", data={"note": NOTE})
    assert '<span class="place as-recorded">Fort  Lauderdale, FL</span>' in answer.text   # in title case since Dec 18, 2026, and still with the record's two spaces
    assert '<p class="why">The name you typed. Its principal address is in Fort  Lauderdale.</p>' in answer.text
    assert re.search(r"\.as-recorded\s*\{\s*white-space:\s*pre-wrap;", (WEB / "static" / "datum.css").read_text())
    # The report repeats that reason in the line that says how the company was identified, so that line keeps the spacing too.
    report = client_for(app).get(re.search(r'href="(/company/[^"]+)"', client_for(app).post("/search", data={"note": NOTE}).text).group(1))
    line = re.search(r'<p class="as-recorded"><strong>How this company was identified:</strong>([^<]+)</p>', report.text)
    assert line and "principal city on record is FORT  LAUDERDALE, and that spelling" in line.group(1)
    assert '<td class="as-recorded">1 INVENTED WAY, FORT  LAUDERDALE, FL 33426</td>' in report.text
    blank_city, _ = make(extract=lambda note: {**FIELDS, "city": "   "})  # a city of only spaces is no city, so no place is said to differ
    assert '<span class="tag">Name matches</span>' in client_for(blank_city).post("/search", data={"note": NOTE}).text.split("<article>")[1]


def test_what_a_page_says_beside_a_city_that_agrees_only_since_question_q41():
    # The cases question Q41 changed, read off the pages: the level, and the sentence beside the city. The record's own spelling is
    # still shown next to it. The sentence is the one that was there before, and whether it should say more is Andres's (the pull
    # request's second decision).
    base = next(c for c in fx.load_companies() if c.document_number == fx.LIEN_COMPANY)
    for typed, on_record in (("Fort Lauderdale", "FORT  LAUDERDALE"), ("Saint Augustine", "ST. AUGUSTINE"), ("St. Augustine", "SAINT AUGUSTINE")):
        app, _ = make(companies=[replace(base, principal_city=on_record)], extract=lambda note, typed=typed: {**FIELDS, "city": typed})
        answer = client_for(app).post("/search", data={"note": NOTE})
        card = answer.text.split("<article>")[1]
        assert '<span class="tag">Name and place match</span>' in card, (typed, on_record)
        assert f'<span class="place as-recorded">{wording.title_case(on_record)}, FL</span>' in card   # the record's spelling, in title case, every space and full stop kept
        assert why_of(answer.text)[base.entity_name] == " ".join(f"The name you typed, and its principal address is in {wording.place_title_case(on_record)}.".split())
    # The search by address filters by the same comparison and says so in one sentence, on the list and in the report.
    by_address, _ = make(companies=[replace(base, principal_address_1="12 INVENTED WAY", principal_city="ST. AUGUSTINE")],
                         extract=lambda note: {"business_name": "", "city": "Saint Augustine", "street": "12 invented way", "is_specific": False})
    listed = client_for(by_address).post("/search", data={"note": NOTE})
    text = seen(listed.text)
    assert listed.status_code == 200 and "INVENTED AIR CONDITIONING, LLC" in text and "1 active company matches." in text
    assert "Its principal city on record also begins with the city you gave." in text
    other_city, _ = make(companies=[replace(base, principal_address_1="12 INVENTED WAY", principal_city="ST. AUGUSTINE")],
                         extract=lambda note: {"business_name": "", "city": "Saint Johns", "street": "12 invented way", "is_specific": False})
    assert "INVENTED AIR CONDITIONING, LLC" not in seen(client_for(other_city).post("/search", data={"note": NOTE}).text)   # another Saint city still finds nothing


def test_two_companies_with_one_name_are_called_a_tie_on_the_shortlist_and_on_the_report():
    # Rule W7, through the web app this time.
    first = next(c for c in fx.load_companies() if c.document_number == fx.LIEN_COMPANY)
    twin = replace(next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY),
                   entity_name="INVENTED AIR CONDITIONING INC", name_key="INVENTED AIR CONDITIONING INC", principal_city="BOYNTON BEACH")
    app, _ = make(companies=[first, twin])
    browser = client_for(app)
    shortlist = browser.post("/search", data={"note": NOTE})
    text = seen(shortlist.text)
    tie = "2 companies on this list match the name and the place you typed. Check which one you mean before you open a report."
    assert tie in text and text.index(tie) < text.index("INVENTED AIR CONDITIONING, LLC")   # above the list, naming the count and what agrees
    link = re.findall(r'href="(/company/T26000000005\?from=[^"]+)"', shortlist.text)[0]
    report = seen(browser.get(link).text)
    assert "· name and place match (" in report and "1 other company on the shortlist had the same label." in report
    alone, _ = make(companies=[first])
    assert "Check which one" not in client_for(alone).post("/search", data={"note": NOTE}).text


def test_strong_companies_that_did_not_fit_on_the_list_are_shown_under_it_with_their_source_and_without_a_link():
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    seven = [replace(base, document_number=f"T2600000010{n}", entity_name=f"INVENTED AIR {suffix}", name_key=f"INVENTED AIR {suffix}")
             for n, suffix in enumerate(("LLC", "INC", "CORP", "CO", "LTD", "LP", "PA"), start=1)]
    app, _ = make(extract=lambda note: {"business_name": "Invented Air", "city": "", "street": "", "is_specific": True}, companies=seven)
    browser = client_for(app)
    answer = browser.post("/search", data={"note": "invented air"})
    text = seen(answer.text)
    assert "2 more companies have the name you typed and are not on this list." in text
    assert len(re.findall(r'<h2><a href="/company/T\d{11}\?from=', answer.text)) == answer.text.count('<p class="open-report">') == 5      # five can be picked
    assert "<h2>INVENTED AIR LTD</h2>" in answer.text and "<h2>INVENTED AIR CORP</h2>" in answer.text   # the two others are named, with no link
    assert text.count("Source Florida Division of Corporations (Sunbiz) record, document number T") == 7   # and all seven cite their source
    # The street (Dec 18, 2026) is on the five cards that can be picked and on neither of the two that cannot (question Q140):
    # a search can list up to 200 such companies under its shortlist, and a street is there to help pick one.
    cards = re.findall(r"<article>.*?</article>", answer.text, flags=re.DOTALL)
    street = map_street(wording.title_case(base.principal_address_1))
    with_a_link, without = [c for c in cards if 'href="/company/' in c], [c for c in cards if 'href="/company/' not in c]
    assert len(with_a_link) == 5 and len(without) == 2
    assert all(street in card for card in with_a_link)
    assert all(card.count('<a class="map-link"') == 1 for card in with_a_link) and all("map-link" not in card and "google." not in card for card in without)   # no street shown, no link to a map
    assert all('class="street' not in card and wording.title_case(base.principal_address_1) not in card and '<span class="place as-recorded">Miami, FL</span>' in card for card in without)
    # The rule reads neither what was typed nor how many stand under the list: the same with the city typed, and with one under it.
    typed_city, _ = make(extract=lambda note: {"business_name": "Invented Air", "city": "Miami", "street": "", "is_specific": True}, companies=seven)
    under = [c for c in re.findall(r"<article>.*?</article>", client_for(typed_city).post("/search", data={"note": "invented air"}).text, flags=re.DOTALL) if 'href="/company/' not in c]
    assert len(under) == 2 and all('class="street' not in card for card in under)
    six, _ = make(extract=lambda note: {"business_name": "Invented Air", "city": "", "street": "", "is_specific": True}, companies=seven[:6])
    one_under = [c for c in re.findall(r"<article>.*?</article>", client_for(six).post("/search", data={"note": "invented air"}).text, flags=re.DOTALL) if 'href="/company/' not in c]
    assert len(one_under) == 1 and 'class="street' not in one_under[0]
    report = seen(browser.get(re.search(r'href="(/company/[^"]+)"', answer.text).group(1)).text)
    assert "4 other companies on the shortlist had the same label." in report


S12_SENTENCE = "The list is in search order. The label beside each company says what of the name and place you typed agrees with its records."   # typed out, not read from wording.py


def label_of(card):
    """What a card says matched: its last tag."""
    return re.findall(r'<span class="tag[^"]*">([^<]+)</span>', card)[-1]


def five_out_of_level_order():
    """Five invented companies whose levels come out Possible, Possible, Likely, Possible, Likely, and whose labels are out of order too, in rank order for "Acme Roofing" in Jacksonville.

    They do so under search version 1's order and under rule S2 alike, with a different company on top (tests/test_search.py has
    five like them and says why), so this fixture does not depend on which order the app uses.
    """
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    rows = (("ACME ROOFING AND SIDING INC", "TAMPA"), ("ACME ROOFERS INC", "JACKSONVILLE"), ("ACME RAFTERS INC", "JACKSONVILLE"),
            ("ACME ROOFINGS JACKSONVILLE", "TAMPA"), ("ACME ROOFING OF TAMPA INC", "TAMPA"))
    return [replace(base, document_number=f"T2600000020{n}", entity_name=name, name_key=name, principal_city=city) for n, (name, city) in enumerate(rows, start=1)]


def test_a_list_with_a_lower_level_above_a_higher_one_is_in_rank_order_and_says_so_once_under_the_list():
    # Phase D rule S12 (leg D3). Until then the page put the two Likely companies on top, and this test fails on that order.
    acme = {"business_name": "Acme Roofing", "city": "Jacksonville", "street": "", "is_specific": True}
    answer = client_for(make(companies=five_out_of_level_order(), extract=lambda note: dict(acme))[0]).post("/search", data={"note": "acme roofing jacksonville"})
    cards = answer.text.split("<article>")[1:]
    assert [label_of(card) for card in cards] == ["Only the name matches", "Only the name matches", "Similar name, place matches", "Similar name only", "Similar name, place matches"]
    text = seen(answer.text)
    tie = "2 companies on this list match the name you typed."
    assert tie in text            # rule W7 reads the BEST label on the list, not the first card's
    assert text.count(S12_SENTENCE) == 1
    assert text.rindex("Source Florida Division of Corporations") < text.index(S12_SENTENCE) < text.index("Search again")   # under the whole list
    # The report of a company counts the others with its label, and only those.
    browser = client_for(make(companies=five_out_of_level_order(), extract=lambda note: dict(acme))[0])
    link = re.search(r'href="(/company/T26000000202\?from=[^"]+)"', browser.post("/search", data={"note": "acme roofing jacksonville"}).text).group(1)
    assert "· similar name, place matches (" in seen(browser.get(link).text) and "1 other company on the shortlist had the same label." in seen(browser.get(link).text)
    # A list whose labels already go from the most that agrees to the least says nothing about its order.
    all_possible = client_for(make(extract=lambda note: {"business_name": "Invented Air Cooling", "city": "", "street": "", "is_specific": True})[0])
    assert S12_SENTENCE not in all_possible.post("/search", data={"note": "invented air cooling"}).text
    in_order = [replace(c, entity_name=name, name_key=name) for c, name in zip(five_out_of_level_order()[1:3], ("ACME ROOFING LLC", "ACME ROOFERS INC"))]
    page = client_for(make(companies=in_order, extract=lambda note: dict(acme))[0]).post("/search", data={"note": "acme roofing jacksonville"}).text
    assert [label_of(card) for card in page.split("<article>")[1:]] == ["Name and place match", "Similar name, place matches"]
    assert S12_SENTENCE not in page
    # The first card can have the best label and the list still be out of order below it. The sentence shows then too.
    below = [replace(c, entity_name=name, name_key=name, principal_city=city) for c, (name, city) in zip(five_out_of_level_order()[:3], (
        ("ACME ROOFING OF JACKSONVILLE INC", "JACKSONVILLE"), ("ACME ROOFINGS JACKSONVILLE", "TAMPA"), ("ACME RAFTERS INC", "JACKSONVILLE")))]
    page = client_for(make(companies=below, extract=lambda note: dict(acme))[0]).post("/search", data={"note": "acme roofing jacksonville"}).text
    assert [label_of(card) for card in page.split("<article>")[1:]] == ["Name and place match", "Similar name only", "Similar name, place matches"]
    assert seen(page).count(S12_SENTENCE) == 1


def test_a_place_that_is_in_a_companys_name_puts_it_first_and_the_card_and_the_report_say_why():
    # Phase D rule S14 (leg D3), through the web app, on the shape of checked case 12 with invented companies. The extraction step
    # read the place as the city, and the company's principal city is Orlando. Before rule S14 the shorter namesake came first.
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    rows = (("Q PIZZA WP LLC", "WINTER PARK"), ("Q PIZZA DURBIN, LLC", "SAINT JOHNS"), ("Q PIZZA LAKE BUENA VISTA LLC", "ORLANDO"))
    pizzas = [replace(base, document_number=f"T2600000030{n}", entity_name=name, name_key=name.replace(",", ""), principal_city=city) for n, (name, city) in enumerate(rows, start=1)]
    browser = client_for(make(companies=pizzas, extract=lambda note: {"business_name": "Q Pizza", "city": "Lake Buena Vista", "street": "", "is_specific": True})[0])
    answer = browser.post("/search", data={"note": "q pizza lake buena vista"})
    cards = [seen(card.split("</article>")[0]) for card in answer.text.split("<article>")[1:]]
    assert [re.search(r"T\d{11}", card).group(0) for card in cards] == ["T26000000303", "T26000000301", "T26000000302"]   # the company with the place in its name is first
    assert why_of(answer.text) == {                                       # the principal city is still said, beside the place in the name
        "Q PIZZA LAKE BUENA VISTA LLC": "Its name holds every word you typed. Its principal address is in Orlando. Its name holds every word of the city you typed.",
        "Q PIZZA WP LLC": "Its name holds every word you typed. Its principal address is in Winter Park.",
        "Q PIZZA DURBIN, LLC": "Its name holds every word you typed. Its principal address is in Saint Johns."}
    assert cards[0].startswith("Q PIZZA LAKE BUENA VISTA LLC 5 Invented Way Orlando, FL Active with the state · Only the name matches")   # the place is in its name, and no address of it is there
    report = seen(browser.get(re.search(r'href="(/company/T26000000303\?from=[^"]+)"', answer.text).group(1)).text)
    assert "· only the name matches (" in report and "; every word of the city you gave is in the company's name; ACTIVE) · chosen by the user from a shortlist." in report   # the report's line keeps its own words


# --- The search by address (Phase D, leg D1; working rules S5 to S8) -----------------------------------

S16_SENTENCE = "Type the business's name to look for it with the name search, which lists inactive companies too."   # typed out, not read from wording.py

BY_ADDRESS = {"business_name": "<UNKNOWN>", "city": "", "street": "8586 palm pwwy", "is_specific": False}
# What the extraction step returned for the note "8586 palm pwwy" on Nov 25, 2026: no business, and the street exactly as typed.
S8_SENTENCE = "A company's principal address is the address it gave the state, which is not always where it does business."   # typed out, not read from wording.py


def address_fold(street: str, house_number: str, city: str = "") -> str:
    """The first four groups of an address search's fold as a page reads them since Dec 17, 2026, typed out: what was typed, then every
    clause of the one description of the comparison, word for word. "Why this company matched" follows, company by company."""
    return " ".join([
        "You typed", f'the street "{street}"', *([f'the city "{city}"'] if city else []),
        "A company matches when", f"its principal address on record begins with the house number {house_number}",
        "every word of its street name is among the words you typed once three things are left out of both",
        "Its principal city on record also begins with the city you gave." if city else "You gave no city, so a match can be in any city.",
        "Words that stand side by side may be written as one, so RACE TRACK and RACETRACK are the same. That never joins a number, a word that is left out, or an APT, UNIT or LOT, and a single letter at the end only to other single letters, as in P G A.",
        "Ignored when comparing street names", "the kind of street, such as ST or PKWY", "a direction (N, S, E, W, NORTH, SOUTH, EAST, WEST, NE, NW, SE or SW)",
        "an office unit word (STE, SUITE, BLDG, FL, FLOOR, RM or ROOM) with the one word after it, unless that word is a unit word too",
        "A street name with no word left after that matches nothing.",
        "Still compared, so type them if you have them",
        "Punctuation counts as a space, so in STE 400-B the B is still compared, and so is a unit written as one word, such as STE200.",
        "An apartment, unit or lot on the record is compared, the word and its number, so both have to be typed too.",
    ])


def at_palm_pkwy(active=1, inactive=2, city="ORLANDO"):
    """Invented companies whose principal address is 8586 Palm Pkwy, written the three ways the state's records write such a street."""
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    spellings = ("8586 PALM PKWY", "8586 PALM PARKWAY", "8586 Palm Pkwy.")
    companies = [replace(base, document_number=f"T260000002{n:02d}", entity_name=f"INVENTED PIZZA {n} LLC", name_key=f"INVENTED PIZZA {n} LLC",
                         status_code="A", principal_address_1=spellings[n % 3], principal_city=city, principal_zip="32836") for n in range(active)]
    companies += [replace(base, document_number=f"T260000003{n:02d}", entity_name=f"INVENTED TILE {n} INC", name_key=f"INVENTED TILE {n} INC",
                          status_code="I", principal_address_1=spellings[(n + 1) % 3], principal_city=city, principal_zip="32836") for n in range(inactive)]
    return fx.load_companies() + companies


def test_an_address_alone_lists_the_one_active_company_there_and_says_two_inactive_ones_are_not_listed():
    # Working rules S5, S6 and S8, on the shape of the search that failed Andres on Nov 24. Before leg D1 this note got
    # "That describes a business but doesn't name one", because the app never read the street.
    app, handed = make(extract=lambda note: dict(BY_ADDRESS), companies=at_palm_pkwy())
    browser = client_for(app)
    answer = browser.post("/search", data={"note": "8586 palm pwwy"})
    text = seen(answer.text)
    assert answer.status_code == 200 and handed == ["8586 palm pwwy"] and "doesn't name one" not in text
    assert "Companies by principal address" in text and 'You typed the street "8586 palm pwwy"' in text and "I read that as" not in text
    assert "UNKNOWN" not in answer.text and 'the business name "' not in text   # what the reply holds as a name, when it names no business, is never shown
    links = re.findall(r'<h2><a href="/company/(T\d{11})\?from=([A-Za-z0-9_-]{16,})">([^<]+)</a></h2>', answer.text)
    assert [(number, name) for number, _, name in links] == [("T26000000200", "INVENTED PIZZA 0 LLC")]   # the ACTIVE company, and it alone
    assert "TILE" not in answer.text and "T260000003" not in answer.text   # rule S6: the two inactive companies are counted and never listed
    assert "1 active company matches." in text
    assert ("2 inactive companies also match and are not listed. "
            "Source: Florida Division of Corporations (Sunbiz) company records · fetched about 2026-10-22") in text   # the count cites the records it was made from
    assert "Document number T26000000200 · Principal address 8586 PALM PKWY, ORLANDO, FL 32836" in text   # the address as the state has it, to compare with what was typed
    # The sentence that says what was compared, typed out. Since rule S15 (leg D4) it names all twelve directions and the office
    # units, which are not compared, and says that an apartment, unit or lot number still is.
    # Since Dec 17, 2026 the page shows it as bulleted groups inside the fold, each clause word for word.
    assert ('How we matched these You typed the street "8586 palm pwwy" '
            'A company matches when its principal address on record begins with the house number 8586 '
            'every word of its street name is among the words you typed once three things are left out of both '
            'You gave no city, so a match can be in any city. '
            'Words that stand side by side may be written as one, so RACE TRACK and RACETRACK are the same. That never joins a number, a word that is left out, or an APT, UNIT or LOT, and a single letter at the end only to other single letters, as in P G A. '
            'Ignored when comparing street names the kind of street, such as ST or PKWY a direction (N, S, E, W, NORTH, SOUTH, EAST, WEST, NE, NW, SE or SW) '
            'an office unit word (STE, SUITE, BLDG, FL, FLOOR, RM or ROOM) with the one word after it, unless that word is a unit word too '
            'A street name with no word left after that matches nothing. '
            'Still compared, so type them if you have them Punctuation counts as a space, so in STE 400-B the B is still compared, and so is a unit written as one word, such as STE200. '
            'An apartment, unit or lot on the record is compared, the word and its number, so both have to be typed too. '
            'Why this company matched INVENTED PIZZA 0 LLC ✓ house number 8586 ✓ street name PALM') in text
    assert "also begins with the city you gave" not in text               # no city was given, and the page says that none was compared
    assert "this principal address" not in text and "at this address" not in text   # the page says "matches", which is all the comparison shows (round 1 of the review)
    assert text.count(S8_SENTENCE) == 1                                   # rule S8: once ...
    assert text.index("INVENTED PIZZA 0 LLC") < text.index("2 inactive companies") < text.index(S8_SENTENCE) < text.index("Search again")   # ... and under the results
    assert BANNED.findall(text) == [] and "Strong" not in text and "Likely" not in text and "Possible" not in text   # rule W4, and no match level: rule S4 keeps those for names
    assert '<meta name="robots" content="noindex, nofollow">' in answer.text and '<meta name="viewport" content="width=device-width, initial-scale=1">' in answer.text
    assert app.state.search_backend.address_calls and app.state.search_backend.calls == []   # the address search ran, and the name search did not
    for word in ("8586", "palm", "pwwy"):
        assert not [link for link in re.findall(r'href="([^"]+)"', answer.text) if word in link.lower()]   # no address carries what was read from the note

    report = browser.get(f"/company/{links[0][0]}?from={links[0][1]}")
    page = seen(report.text)
    assert ('How this company was identified: from the street "8586 palm pwwy" · found by its principal address on record · chosen by the user from '
            "the active companies listed. How we matched these " + address_fold("8586 palm pwwy", "8586")
            + " Why this company matched ✓ house number 8586 ✓ street name PALM") in page   # the rule's groups are folded after the line
    assert "made only of words" not in page                               # the one description of the comparison, and no shorter one
    assert "match level" not in page and "POSSIBLE" not in page and "other active compan" not in page   # no level, no caution, and nobody else was listed
    # An inactive company was counted and never listed, so the page's token says nothing about it: its report claims no address search.
    unlisted = seen(browser.get(f"/company/T26000000300?from={links[0][1]}").text)
    assert "opened by its document number, so no match level applies." in unlisted and "found by its principal address" not in unlisted


def test_several_active_companies_at_an_address_are_listed_by_document_number_and_the_report_says_how_many_others():
    app, _ = make(extract=lambda note: dict(BY_ADDRESS), companies=list(reversed(at_palm_pkwy(active=3, inactive=1))))
    browser = client_for(app)
    answer = browser.post("/search", data={"note": "8586 palm pwwy"})
    text = seen(answer.text)
    assert re.findall(r'<h2><a href="/company/(T\d{11})\?from=', answer.text) == ["T26000000200", "T26000000201", "T26000000202"]   # document-number order
    assert ("3 active companies match. They are in document-number order, which says nothing about which one you mean.") in text
    assert "1 inactive company also matches and is not listed." in text
    assert text.count("Source Florida Division of Corporations (Sunbiz) record, document number T") == 3   # each listed company cites its own record
    assert text.count("Fetched about Oct 22, 2026") == 3 and "more-sources" not in answer.text   # in view, with its day, as on the card of a name search
    second = seen(browser.get(re.findall(r'href="(/company/T26000000201\?from=[^"]+)"', answer.text)[0]).text)
    assert "2 other active companies were listed with it." in second     # rule W7: a tie is said on the report of whichever one was picked


def test_a_city_given_with_an_address_keeps_only_the_companies_in_that_city_and_the_page_says_so():
    companies = at_palm_pkwy()
    elsewhere = replace(next(c for c in at_palm_pkwy() if c.document_number == "T26000000200"), document_number="T26000000250",
                        entity_name="INVENTED GLASS OF MIAMI LLC", name_key="INVENTED GLASS OF MIAMI LLC", principal_address_1="8586 PALM AVE", principal_city="MIAMI")
    with_city, _ = make(extract=lambda note: {**BY_ADDRESS, "city": "Orlando"}, companies=companies + [elsewhere])
    text = seen(client_for(with_city).post("/search", data={"note": "8586 palm pwwy orlando"}).text)
    assert 'You typed the street "8586 palm pwwy" the city "Orlando"' in text
    assert "INVENTED PIZZA 0 LLC" in text and "MIAMI" not in text and "1 active company matches." in text
    assert address_fold("8586 palm pwwy", "8586", "Orlando") + " Why this company matched INVENTED PIZZA 0 LLC ✓ house number 8586 ✓ street name PALM ✓ city ORLANDO" in text
    no_city, _ = make(extract=lambda note: dict(BY_ADDRESS), companies=companies + [elsewhere])
    both = seen(client_for(no_city).post("/search", data={"note": "8586 palm pwwy"}).text)
    assert "2 active companies match." in both      # with no city, 8586 PALM AVE in Miami matches too ...
    assert "You gave no city, so a match can be in any city." in both               # ... and the page says why
    assert "Principal address 8586 PALM AVE, MIAMI, FL 32836" in both               # ... and its own address is shown, so the reader can tell the two apart


def test_an_address_search_that_lists_nobody_says_why_and_shows_no_company():
    nobody, _ = make(extract=lambda note: dict(BY_ADDRESS))               # no company has that address
    answer = client_for(nobody).post("/search", data={"note": "8586 palm pwwy"})
    text = seen(answer.text)
    assert answer.status_code == 200 and "/company/" not in answer.text and 'I read that as: the street "8586 palm pwwy"' in text
    assert "No company matches. A company matches when its principal address on record begins with the house number 8586, and every word of its street name is among the words you typed once three things are left out of both: the kind of street, such as ST or PKWY; a direction (N, S, E, W, NORTH, SOUTH, EAST, WEST, NE, NW, SE or SW); and an office unit word (STE, SUITE, BLDG, FL, FLOOR, RM or ROOM) with the one word after it, unless that word is a unit word too. A street name with no word left after that matches nothing. Words that stand side by side may be written as one, so RACE TRACK and RACETRACK are the same. That never joins a number, a word that is left out, or an APT, UNIT or LOT, and a single letter at the end only to other single letters, as in P G A. Punctuation counts as a space, so in STE 400-B the B is still compared, and so is a unit written as one word, such as STE200. An apartment, unit or lot on the record is compared, the word and its number, so both have to be typed too. You gave no city, so a match can be in any city. Check the house number and the spelling of the street's name, and add the apartment, unit or lot number if the address has one." in text   # the one description of the comparison, and what to check
    assert "add the suite" not in text.lower()                            # a suite is not compared since rule S15, so the page no longer advises adding one
    assert S8_SENTENCE not in text                                        # there are no results for it to stand under
    # With a city given, the city is one of the things compared. Companies DO have that house number and street, in Orlando, so the
    # page may not say that none has: it has to say that the city was part of the comparison (round 2 of the review).
    elsewhere, _ = make(extract=lambda note: {**BY_ADDRESS, "city": "Tampa"}, companies=at_palm_pkwy())
    answer = client_for(elsewhere).post("/search", data={"note": "8586 palm pwwy tampa"})
    text = seen(answer.text)
    assert "/company/" not in answer.text and 'I read that as: the street "8586 palm pwwy", the city "Tampa"' in text
    assert "No company matches. A company matches when its principal address on record begins with the house number 8586, and every word of its street name is among the words you typed once three things are left out of both: the kind of street, such as ST or PKWY; a direction (N, S, E, W, NORTH, SOUTH, EAST, WEST, NE, NW, SE or SW); and an office unit word (STE, SUITE, BLDG, FL, FLOOR, RM or ROOM) with the one word after it, unless that word is a unit word too. A street name with no word left after that matches nothing. Words that stand side by side may be written as one, so RACE TRACK and RACETRACK are the same. That never joins a number, a word that is left out, or an APT, UNIT or LOT, and a single letter at the end only to other single letters, as in P G A. Punctuation counts as a space, so in STE 400-B the B is still compared, and so is a unit written as one word, such as STE200. An apartment, unit or lot on the record is compared, the word and its number, so both have to be typed too. Its principal city on record also begins with the city you gave. Check the house number, the spelling of the street's name and the city, and add the apartment, unit or lot number if the address has one." in text
    assert "You gave no city" not in text                                 # the city was part of the comparison, and the page says so

    only_inactive, _ = make(extract=lambda note: dict(BY_ADDRESS), companies=at_palm_pkwy(active=0, inactive=2))
    answer = client_for(only_inactive).post("/search", data={"note": "8586 palm pwwy"})
    text = seen(answer.text)
    assert "/company/" not in answer.text and "TILE" not in answer.text       # nobody is listed, and nobody can be opened
    assert "No active company matches." in text and "2 inactive companies also match and are not listed." in text
    assert text.count(S8_SENTENCE) == 1

    crowded, _ = make(extract=lambda note: dict(BY_ADDRESS), companies=at_palm_pkwy(active=40, inactive=11))   # 51 companies at one address
    answer = client_for(crowded).post("/search", data={"note": "8586 palm pwwy"})
    text = seen(answer.text)
    assert "/company/" not in answer.text and "INVENTED PIZZA" not in answer.text
    assert "That house number and street name are on the records of too many companies to list them. Add the business's name." in text
    fifty, _ = make(extract=lambda note: dict(BY_ADDRESS), companies=at_palm_pkwy(active=40, inactive=10))    # exactly 50 is still listed
    assert len(re.findall(r'<h2><a href="/company/T', client_for(fifty).post("/search", data={"note": "8586 palm pwwy"}).text)) == 40

    down, _ = make(extract=lambda note: dict(BY_ADDRESS), failing_database=True)
    answer = client_for(down).post("/search", data={"note": "8586 palm pwwy"})
    assert answer.status_code == 503 and "The search is unavailable right now, so no company is shown." in seen(answer.text) and "/company/" not in answer.text


def test_an_address_with_only_inactive_companies_asks_for_the_business_name_after_the_count_and_lists_none():
    # Phase D rule S16 (leg D4). Until then the page stopped at "No active company matches." and the count, with no next step, and
    # this test fails on that page. The sentence comes once, after the count, repeats no number and names no company.
    answer = client_for(make(extract=lambda note: dict(BY_ADDRESS), companies=at_palm_pkwy(active=0, inactive=2))[0]).post("/search", data={"note": "8586 palm pwwy"})
    text = seen(answer.text)
    count = "2 inactive companies also match and are not listed."
    assert text.count(S16_SENTENCE) == 1 and text.count(count) == 1 and text.count("No active company matches.") == 1
    assert text.index("No active company matches.") < text.index(count) < text.index(S16_SENTENCE) < text.index(S8_SENTENCE) < text.index("Search again")
    assert "/company/" not in answer.text and "TILE" not in answer.text and "T260000003" not in answer.text   # still none of them is listed or can be opened
    assert not re.search(r"\d", S16_SENTENCE)                                # the sentence says no number: the count is said once, above it
    # It is shown only when no active company and at least one inactive one match. Not beside an active company, not with nothing
    # inactive, and not for companies with no status on record, which are never called inactive (CLAUDE.md rule 3).
    with_active = seen(client_for(make(extract=lambda note: dict(BY_ADDRESS), companies=at_palm_pkwy(active=1, inactive=2))[0]).post("/search", data={"note": "8586 palm pwwy"}).text)
    assert "1 active company matches." in with_active and S16_SENTENCE not in with_active
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    no_status = [replace(base, document_number="T26000000401", entity_name="INVENTED GLASS LLC", name_key="INVENTED GLASS LLC", status_code=None,
                         principal_address_1="8586 PALM PKWY", principal_city="ORLANDO")]
    unknown = seen(client_for(make(extract=lambda note: dict(BY_ADDRESS), companies=fx.load_companies() + no_status)[0]).post("/search", data={"note": "8586 palm pwwy"}).text)
    assert "1 company with no status on record also matches and is not listed." in unknown and S16_SENTENCE not in unknown
    nobody = seen(client_for(make(extract=lambda note: dict(BY_ADDRESS))[0]).post("/search", data={"note": "8586 palm pwwy"}).text)
    assert S16_SENTENCE not in nobody                                     # no company matched at all: there is no inactive company to look for


BY_NAME_AND_ADDRESS = {"business_name": "Claire Plaza Center", "city": "", "street": "8586 palm pwwy", "is_specific": True}
# The shape of the note that failed Andres on Dec 23, 2026, with an invented center: the name of a shopping center, which no company has, and a store's address.


def nobody_by_name(**settings):
    """An app whose name search finds nobody, whatever is typed, and whose address search works."""
    app, _ = make(**settings)
    app.state.search_backend.nearest = lambda search_key, limit: []        # the stand-in for the database, which the app asks through this one object
    return app


def test_a_name_that_finds_nobody_goes_on_to_the_address_in_the_note_and_the_page_says_so():
    # Question Q153, answered by Andres on Dec 24, 2026. Until then the page stopped at "No company with a name close to that was found".
    browser = client_for(nobody_by_name(extract=lambda note: dict(BY_NAME_AND_ADDRESS), companies=at_palm_pkwy()))
    answer = browser.post("/search", data={"note": "claire plaza center 8586 palm pwwy"})
    text = seen(answer.text)
    assert answer.status_code == 200 and "Companies by principal address" in text
    assert "Read as: Claire Plaza Center, 8586 palm pwwy Edit" in text
    lead = "No company with a name close to that was found, so Datum looked for the street address you gave."
    assert text.count(lead) == 1 and text.index(lead) < text.index("1 active company matches.") < text.index("Document number T26000000200")
    links = re.findall(r'<h2><a href="(/company/(T\d{11})\?from=[^"]+)">', answer.text)
    assert [number for _, number in links] == ["T26000000200"]             # the active company, and it alone
    assert "2 inactive companies also match and are not listed." in text and "TILE" not in answer.text and "T260000003" not in answer.text
    assert "Strong" not in text and "Likely" not in text and "Possible" not in text and BANNED.findall(text) == []   # no match level: the name matched nobody
    assert text.count(S8_SENTENCE) == 1 and S16_SENTENCE not in text
    report = seen(browser.get(links[0][0]).text)
    assert ('How this company was identified: from the street "8586 palm pwwy" · found by its principal address on record') in report
    assert "match level" not in report                                     # the report says how it was found, and that was not by the name
    assert report.count("Claire Plaza") == 1 and 'No company with a name close to "Claire Plaza Center" was found. This company is here by its address alone.' in report   # (review of Dec 26, 2026)


ZIP_NOT_COMPARED = "This search doesn't compare the ZIP code you typed with a company's principal address, so check the one in each address below."


def test_the_fallback_compares_the_city_and_says_that_it_did_not_compare_the_zip_code():
    # The page prints the typed ZIP code among the things it read, so a list from another ZIP code would otherwise look like its answer.
    fields = {**BY_NAME_AND_ADDRESS, "city": "Orlando", "zip_code": "33109"}
    browser = client_for(nobody_by_name(extract=lambda note: dict(fields), companies=at_palm_pkwy()))
    answer = browser.post("/search", data={"note": "claire plaza center 8586 palm pwwy orlando 33109"})
    text = seen(answer.text)
    assert 'the city "Orlando"' in text and 'the ZIP code "33109"' in text and "1 active company matches." in text
    assert f"so Datum looked for the street address you gave. {ZIP_NOT_COMPARED}" in text
    assert 'You typed the business name "Claire Plaza Center" the city "Orlando" the ZIP code "33109" the street "8586 palm pwwy" A company matches when' in text   # the fold lists all that was typed
    assert "Its principal city on record also begins with the city you gave." in text and "You gave no city" not in text
    report = seen(browser.get(re.search(r'<h2><a href="(/company/[^"]+)">', answer.text)[1]).text)
    assert 'How this company was identified: from the street "8586 palm pwwy", the city "Orlando" · found by its principal address on record' in report
    fields["zip_code"] = ""
    without = seen(browser.post("/search", data={"note": "claire plaza center 8586 palm pwwy orlando"}).text)
    assert "so Datum looked for the street address you gave." in without and "ZIP code" not in without.replace(wording.SEARCH_HINT, "")


def test_an_address_search_with_no_name_does_not_say_that_a_name_was_searched():
    text = seen(client_for(make(extract=lambda note: dict(BY_ADDRESS), companies=at_palm_pkwy())[0]).post("/search", data={"note": "8586 palm pwwy"}).text)
    assert "1 active company matches." in text and "so Datum looked for" not in text


@pytest.mark.parametrize("fields,companies,sentence", [
    ({}, "only inactive", "No active company matches the street address you gave either."),
    ({"street": "12 made up rd"}, "only inactive", "No active company matches the street address you gave either."),
    ({"city": "Tampa"}, "active", "No active company matches the street address and the city you gave either."),   # a company is at that address in another city, so the sentence names the city too
    ({}, "crowded", "The street address you gave is on the records of too many companies to list them."),
    ({"street": ""}, "active", ""),                                        # no address to look for: the sentence of before, and no other
    ({"street": "Palm Pkwy"}, "active", ""),                               # nor with no house number
    ({"street": "8586 pkwy"}, "active", ""),                               # nor with nothing to compare after it
])
def test_a_name_and_an_address_that_both_list_nobody_say_so_and_count_nobody(fields, companies, sentence):
    companies = {"active": at_palm_pkwy(), "only inactive": at_palm_pkwy(active=0, inactive=2), "crowded": at_palm_pkwy(active=40, inactive=11)}[companies]
    answer = client_for(nobody_by_name(extract=lambda note: {**BY_NAME_AND_ADDRESS, **fields}, companies=companies)).post("/search", data={"note": "a note"})
    text = seen(answer.text)
    assert " ".join(["No company with a name close to that was found. Check the spelling of the business's name.", sentence]).strip() in text
    assert ("No active company" in text or "too many companies" in text) is bool(sentence)
    assert "/company/" not in answer.text and "inactive compan" not in text and "INVENTED" not in answer.text   # nobody is listed or counted, and a home stays unremarked


def test_a_name_that_finds_somebody_never_asks_for_the_address():
    app, _ = make(extract=lambda note: {**BY_NAME_AND_ADDRESS, "business_name": "Invented Air Conditioning"}, companies=at_palm_pkwy())
    text = seen(client_for(app).post("/search", data={"note": "a note"}).text)
    assert "Which company do you mean?" in text and "Companies by principal address" not in text
    assert app.state.search_backend.address_calls == []


def test_a_street_with_nothing_left_to_compare_matches_nothing_and_the_page_says_so_without_denying_it():
    # Round 2 of leg D4's review. Since rule S15, SOUTH is a direction, so a stored 12 SOUTH ST (an invented record) keeps no word to
    # compare, and it matches nothing. A note with a mistyped street type, "12 south stt", keeps STT and gets the address search. The
    # page's sentence for "no match" must not deny that record: it states the rule, which says a street must keep at least one word.
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    south = [replace(base, document_number="T26000000501", entity_name="INVENTED SOUTH LLC", name_key="INVENTED SOUTH LLC", status_code="A",
                     principal_address_1="12 SOUTH ST", principal_city="ORLANDO")]
    answer = client_for(make(extract=lambda note: {**BY_ADDRESS, "street": "12 south stt"}, companies=fx.load_companies() + south)[0]).post("/search", data={"note": "12 south stt"})
    text = seen(answer.text)
    assert "/company/" not in answer.text and "INVENTED SOUTH" not in answer.text   # nothing to compare: the record is not listed
    assert "No company matches. A company matches when its principal address on record begins with the house number 12," in text
    assert "A street name with no word left after that matches nothing." in text and "none has a principal address" not in text


@pytest.mark.parametrize("record,note,clause", [
    ("12 MADE UP RD STE 400-B", "12 made up rd", "Punctuation counts as a space, so in STE 400-B the B is still compared"),
    ("12 MADE UP RD STE 400-C", "12 made up rd ste 400-b", "Punctuation counts as a space, so in STE 400-B the B is still compared"),
    ("12 MADE UP RD BLDG APT 305", "12 made up rd #305", "with the one word after it, unless that word is a unit word too"),
    ("12 MADE UP RD BLDG APT 305", "12 made up rd #305", "the word and its number, so both have to be typed too"),
    ("STE 200 12 MADE UP RD", "12 made up rd", "begins with the house number 12,"),
    ("12 MADE UP RD #200", "12 made up rd suite 200", "every word of its street name is among the words you typed once three things are left out of both"),
    ("12 SOUTH ST", "12 south stt", "A street name with no word left after that matches nothing."),
])
def test_a_record_the_search_leaves_out_is_explained_by_the_page_and_never_denied(record, note, clause):
    # Three review rounds of leg D4 each found a record that a "no match" sentence described wrongly. These are all seven of them, as
    # invented records. For each, the page lists nobody, and the one description of the comparison it shows holds the clause that
    # leaves that record out. The page makes no claim of its own about what no record has.
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    there = [replace(base, document_number="T26000000601", entity_name="INVENTED CO LLC", name_key="INVENTED CO LLC", status_code="A",
                     principal_address_1=record, principal_city="ORLANDO")]
    answer = client_for(make(extract=lambda typed: {**BY_ADDRESS, "street": note}, companies=fx.load_companies() + there)[0]).post("/search", data={"note": note})
    text = seen(answer.text)
    assert "/company/" not in answer.text and "INVENTED CO LLC" not in answer.text   # the search leaves the record out
    assert text.count("No company matches. A company matches when") == 1 and clause in text
    assert "none has" not in text


def test_a_company_with_no_status_on_record_is_counted_apart_and_never_called_inactive():
    # CLAUDE.md rule 3: a gap is said and never filled in. Every company has a status today, so this is a guard, and round 1 of the
    # review found that nothing tested it.
    base = next(c for c in at_palm_pkwy() if c.document_number == "T26000000200")
    no_status = replace(base, document_number="T26000000400", entity_name="INVENTED GAP LLC", name_key="INVENTED GAP LLC", status_code=None)
    app, _ = make(extract=lambda note: dict(BY_ADDRESS), companies=at_palm_pkwy(inactive=0) + [no_status])
    answer = client_for(app).post("/search", data={"note": "8586 palm pwwy"})
    text = seen(answer.text)
    assert ("1 company with no status on record also matches and is not listed. "
            "Source: Florida Division of Corporations (Sunbiz) company records · fetched about 2026-10-22") in text
    assert "inactive" not in text and "INVENTED GAP" not in answer.text and "T26000000400" not in answer.text and "1 active company matches." in text
    alone, _ = make(extract=lambda note: dict(BY_ADDRESS), companies=[no_status])
    text = seen(client_for(alone).post("/search", data={"note": "8586 palm pwwy"}).text)
    assert "No company matches" not in text and "No active company matches." in text   # a company does match, so the page may not say that none does
    assert "1 company with no status on record also matches and is not listed." in text and text.count(S8_SENTENCE) == 1


@pytest.mark.parametrize("street", ["4th st south", "1st ave", "12 parkway", "12"])
def test_a_street_that_gives_nothing_to_look_up_asks_and_claims_no_result(street):
    # Rule S7, and round 1 of the review: "4th st south" has no house number, because 4TH is the street. "12 parkway" has a house number
    # and no street name, so nothing could be compared, and a page that said "no company matches" would report a search that never ran.
    on_fourth = replace(next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY), principal_address_1="4TH ST SOUTH")
    at_twelve = replace(on_fourth, document_number="T26000000098", principal_address_1="12 PARKWAY")
    app, _ = make(extract=lambda note: {**BY_ADDRESS, "street": street}, companies=fx.load_companies() + [replace(on_fourth, document_number="T26000000099"), at_twelve])
    answer = client_for(app).post("/search", data={"note": street})
    text = seen(answer.text)
    assert "That describes a business but doesn't name one. Add its name, or its street address beginning with the house number." in text
    assert "No company matches" not in text and "/company/" not in answer.text and app.state.search_backend.address_calls == []


def test_a_note_that_names_a_business_gets_the_name_search_even_when_its_street_has_a_house_number():
    # Working rule S5: the address search runs only when the note names no business.
    app, _ = make(extract=lambda note: {**FIELDS, "street": "8586 palm pwwy"}, companies=at_palm_pkwy())
    answer = client_for(app).post("/search", data={"note": NOTE})
    text = seen(answer.text)
    assert "Is this the company you mean?" in text and "Companies by principal address" not in text
    assert app.state.search_backend.address_calls == [] and len(app.state.search_backend.calls) == 1
    assert re.findall(r'<h2><a href="/company/(T\d{11})', answer.text)[0] == fx.LIEN_COMPANY


def test_markup_in_an_address_or_in_the_street_that_was_read_is_shown_as_text_on_the_address_page():
    mark = "<i>x</i>"
    base = next(c for c in at_palm_pkwy() if c.document_number == "T26000000200")
    hostile = replace(base, entity_name="INVENTED PIZZA " + mark, principal_address_1="8586 PALM PKWY " + mark)   # its street's words are PALM, PKWY, I, X and I
    app, _ = make(extract=lambda note: {**BY_ADDRESS, "street": "8586 palm pwwy " + mark}, companies=[hostile])
    answer = client_for(app).post("/search", data={"note": "8586 palm pwwy"})
    assert "T26000000200" in answer.text and "<i>" not in answer.text and answer.text.count("&lt;i&gt;x&lt;/i&gt;") == 7   # the name, its link read aloud, the address, what was read above the list and in the box, and in the fold what was typed and the name again


# --- The report page -----------------------------------------------------------------------------

def test_a_report_reached_from_the_shortlist_says_how_the_company_was_identified(browser):
    shortlist = browser.post("/search", data={"note": NOTE})
    link = re.search(r'href="(/company/T26000000001\?from=[^"]+)"', shortlist.text).group(1)
    answer = browser.get(link)
    text = seen(answer.text)
    assert answer.status_code == 200 and '<h1 class="company">INVENTED AIR CONDITIONING, LLC</h1>' in answer.text and "Datum company check" not in text
    assert ('How this company was identified: from the business name "Invented Air Conditioning", the city "Boynton Beach" · name and place match (' in text
            and "· chosen by the user from a shortlist." in text)
    assert "1 flag found in 3 sources checked. 1 closed lien is shown below." in text   # the open lien is counted and the closed one is named (questions Q36 and Q101)
    for word in PRIVATE + (NOTE,):
        assert word not in answer.text


def test_a_report_opened_by_its_number_alone_claims_no_match_level(browser):
    for address in ("/company/" + fx.LIEN_COMPANY, "/company/" + fx.LIEN_COMPANY + "?from=", "/company/" + fx.LIEN_COMPANY + "?from=not-a-real-token"):
        text = seen(browser.get(address).text)
        assert "How this company was identified: opened by its document number, so no match level applies." in text and "match level Strong" not in text


# --- The head of a report carries the card's pill (Dec 18, 2026), and under it stand the four facts (decision d46) ---

PILL = '<p class="trades-as"><span class="trade-name"><span class="trade-label">Trades as</span> <span class="as-recorded">{name}</span></span></p>'


def report_head(html: str) -> str:
    return html[html.index("<h1 class="):html.index('<section class="summary">')]


def glance_of(html: str) -> list[tuple[str, ...]]:
    """The rows of the panel that opens a report: the label, the source's day when the row has one, the answer, and the smaller line under it when it has one."""
    panel = html[html.index('<section class="summary">'):html.index("</section>", html.index('<section class="summary">'))]
    return [tuple(" ".join(part.split()) for part in re.findall(r">([^<>]+)<", row) if part.strip()) for row in re.findall(r"<div>(.*?)</div>", panel, flags=re.DOTALL)]


def test_the_status_stands_in_the_first_row_of_a_report_and_a_gap_in_it_is_said(browser):
    # Decision d46: the panel's first row states the status, so the head no longer repeats it as a tag, and what matched stands in the line on how the company was identified.
    active, inactive = browser.get("/company/" + fx.LIEN_COMPANY).text, browser.get("/company/" + fx.INACTIVE_COMPANY).text
    assert glance_of(active)[0] == ("Florida registration", "as of Oct 7, 2026", "Active, on record since 2019")
    assert glance_of(inactive)[0][2].startswith("Inactive, on record since ") and 'class="tag' not in active + inactive
    assert "trades-as" not in report_head(active) + report_head(inactive)  # no pill without a matched trade name
    base = next(c for c in fx.load_companies() if c.document_number == fx.LIEN_COMPANY)
    for code in (None, "", "X"):                                          # it fails if the row says Active or Inactive for a record with no status
        unknown = client_for(make(companies=[replace(base, status_code=code)])[0]).get("/company/" + fx.LIEN_COMPANY).text
        assert glance_of(unknown)[0][2] == "No status given, on record since 2019", code


def test_the_head_of_a_report_shows_the_trade_name_pill_of_its_card_and_only_a_name_the_report_itself_lists():
    # The company was found through a trade name, so its card has the pill. Its report has the same pill when the report's own list of
    # trade names holds that registration, which is where the pill's source stands. It fails if the pill shows a name the page does
    # not list, another of the company's trade names, or anything on a report opened without the card.
    companies = fx.load_companies()
    owner = next(c for c in companies if c.document_number == fx.NO_FLAG_COMPANY)
    fetched = datetime(2026, 12, 3, 20, 41, 49, tzinfo=timezone.utc)
    matched = TradeName(document_number=owner.document_number, trade_name="SUNNY  SUBS <BARTRAM> PARK", registration_number="X26000900001", status="active",
                        filed_date=fx.BUILT_ON, expiration_date=fx.BUILT_ON.replace(year=fx.BUILT_ON.year + 5), source_url="https://dos.fl.gov/sunbiz/search/",
                        fetched_at=fetched, fetched_at_is_approximate=False)
    listed = [TradeNameRow("X26000900001", "SUNNY  SUBS <BARTRAM> PARK", "https://dos.fl.gov/sunbiz/search/", fetched, False, date(2029, 12, 31)),
              TradeNameRow("X26000900002", "INVENTED OTHER NAME", "https://dos.fl.gov/sunbiz/search/", fetched, False, date(2029, 12, 31))]
    fields = {"business_name": "Sunny Subs Bartram Park", "city": "", "street": "", "is_specific": True}
    others = [c for c in companies if c is not owner]
    pill = PILL.format(name="SUNNY  SUBS &lt;BARTRAM&gt; PARK")           # as the registration writes it: its two spaces kept, its marks escaped

    def opened(report_names):
        browser = client_for(make(extract=lambda note: dict(fields), trade_names=[(owner, matched)], by_name=others,
                                  report_trade_names={"trade_names": {owner.document_number: report_names}})[0])
        card = browser.post("/search", data={"note": "sunny subs bartram park"}).text.split("<article>")[1].split("</article>")[0]
        assert pill in card
        link = re.search(r'href="(/company/T\d{11}\?from=[^"]+)"', card).group(1)
        return browser, browser.get(link).text

    browser, page = opened(listed)
    head = report_head(page)
    assert head.count(pill) == 1 and "INVENTED OTHER NAME" not in head    # the matched name, and not the company's other one
    assert head.index("</h1>") < head.index('<p class="trades-as">') < head.index('<p class="where">')   # the card's order
    assert "X26000900001" in page[page.index('<section class="trade-names">'):]   # and the registration it is on, with its link, is on the page
    assert "trades-as" not in report_head(browser.get("/company/" + owner.document_number).text)   # the same report opened by its number: no search matched a name
    # The registration is not among the report's names: another one is, it expired before the report was built, or the report lists none (as for a
    # registration linked to the company by name and ZIP code, which a report leaves out). No pill, and nothing in its place.
    for report_names in ([listed[1]], [replace(listed[0], expiration_date=fx.BUILT_ON - timedelta(days=1)), listed[1]], []):
        head = report_head(opened(report_names)[1])
        assert "trades-as" not in head and "SUNNY" not in head and '<p class="where">' in head


@pytest.mark.parametrize("document_number", [fx.LIEN_COMPANY, fx.LICENSE_COMPANY, fx.INACTIVE_COMPANY, fx.NEW_COMPANY, fx.NO_FLAG_COMPANY, fx.GAPS_COMPANY])
def test_no_report_page_holds_a_word_that_reassures_or_judges(browser, document_number):
    # Rule W4, on the page a contractor reads. It fails on any of the eight words, on a missing sentence, and on the no-flags line beside a flag.
    answer = browser.get("/company/" + document_number)
    text = seen(answer.text)
    assert answer.status_code == 200 and BANNED.findall(text) == []
    assert text.count(W4_SENTENCE) == 1
    assert "Sourced public-record facts, not advice. Verify on the official record before relying on them." in text
    has_flags = "<h2>Flags</h2>" in answer.text
    assert ("No flags found in the sources checked." in text) == (not has_flags)
    assert "None" not in text.replace("None shown for this company", "")                                             # a gap in the record is said in words, never printed as None
    assert "Sources checked" in text and "Not checked" in text and "Court cases" in text


def test_a_report_page_whose_only_flag_is_a_closed_lien_says_so_above_its_card():
    # Question Q36, on the page a contractor reads: the summary counts open flags only, the closed lien keeps its card, and the
    # summary is Andres's sentence, never the no-flags line above a card (rule W2).
    closed = next(row for row in fx.load_flags() if row.document_number == fx.LIEN_COMPANY and row.status == "closed")
    app, _ = make(flags=[replace(closed, document_number=fx.NO_FLAG_COMPANY)])
    answer = client_for(app).get("/company/" + fx.NO_FLAG_COMPANY)
    text = seen(answer.text)
    assert answer.status_code == 200 and "No open flags found in the sources checked. 1 closed lien is shown below." in text
    assert "No flags found in the sources checked." not in text and not re.search(r"\d+ flags? found", text)   # neither the all-clear nor a count
    assert answer.text.count("<article>") == 1 and '<span class="label">Status:</span> closed. Certificate of release filed 2026-11-16.' in answer.text
    assert answer.text.index("1 closed lien is shown below.") < answer.text.index("<article>")   # "below": the card comes after the line
    assert BANNED.findall(text) == [] and text.count(W4_SENTENCE) == 1    # rule W4: none of the eight words, and its sentence once


@pytest.mark.parametrize("document_number", [fx.LIEN_COMPANY, fx.LICENSE_COMPANY, fx.INACTIVE_COMPANY, fx.NEW_COMPANY, fx.NO_FLAG_COMPANY])
def test_the_report_page_opens_with_four_facts_that_agree_with_the_records_under_them(browser, document_number):
    # Decision d46, in place of working rule S9's paragraph. Everything is read off the page a contractor sees: the rows at the top, and the records below.
    answer = browser.get("/company/" + document_number)
    rows = {row[0]: row[1:] for row in glance_of(answer.text)}

    def row(label):
        return re.search(rf'<tr><th scope="row">{label}</th><td class="as-recorded">([^<]*)</td></tr>', answer.text).group(1)

    as_of, registration = rows["Florida registration"]
    status, since = re.fullmatch(r"(Active|Inactive), on record since (.+)", registration).groups()
    on_record = date.fromisoformat(row("Date on record")[:10])
    assert status == row("Status with the state") and as_of == "as of Oct 7, 2026" and f"data published 2026-10-07{CUE}</button>" in answer.text
    assert since == ("Jun 15, 2026" if document_number == fx.NEW_COMPANY else str(on_record.year))   # a company under a year old shows the whole date
    cards = re.findall(r"<article>.*?</article>", answer.text, flags=re.DOTALL)
    liens = [card for card in cards if "federal lien filing" in card]
    closed = sum('<span class="label">Status:</span> closed' in card for card in liens)
    expected = {(0, 0): ("None shown for this company",), (1, 1): ("1 open, 1 closed", "Open one filed Nov 16, 2026"), (1, 0): ("1 open", "Filed May 1, 2019")}
    assert rows["Federal tax liens"] == ("as of Nov 16, 2026",) + expected[len(liens) - closed, closed]   # counted off the cards on the page
    assert rows.get("Contractor licenses") == (("as of Nov 10, 2026", "1 license, inactive") if document_number == fx.LICENSE_COMPANY else None)   # and no row for a company with none
    assert rows["Not checked"] == ("County liens, court cases and payment history",)
    assert list(rows) == [label for label in ("Florida registration", "Federal tax liens", "Contractor licenses", "Not checked") if label in rows]
    count = re.search(r"(\d+) flags? found in 3 sources checked\.", seen(answer.text))
    assert int(count.group(1)) == len(cards) - closed if cards else "No flags found in the sources checked." in seen(answer.text)   # question Q36
    text = seen(answer.text)
    order = [text.index(part) for part in ("Not checked", "Open the state's own record", "What this report can miss", W4_SENTENCE, "The records behind this summary",
                                           "Legal name", "Sources checked", "How this company was identified", "Report built 2026-11-24")]
    assert order == sorted(order) and BANNED.findall(text) == []
    if cards:
        assert text.index(W4_SENTENCE) < text.index("Flags") < text.index("The records behind this summary")
    assert f'<p class="open-record">{record_link(SUNBIZ, "Open the state&#39;s own record", document_number)}</p>' in answer.text   # it sends this company's document number


def test_a_report_offers_the_way_back_to_the_results_only_when_a_search_led_to_it(browser):
    line = '<p class="back" hidden><button type="button" class="as-link">Not the right company? Go back</button></p>\n<script src="/static/back.js" defer></script>'
    link = re.search(r'href="(/company/T26000000001\?from=[^"]+)"', browser.post("/search", data={"note": NOTE}).text).group(1)
    page = browser.get(link).text
    assert page.count(line) == 1 and "/results/" not in page               # decision d44: the page people send each other says nothing about where the list is
    for address in ("/company/" + fx.LIEN_COMPANY, "/company/" + fx.LIEN_COMPANY + "?from=not-a-real-token"):
        assert "Not the right company?" not in browser.get(address).text and "back.js" not in browser.get(address).text


def test_the_report_page_states_every_company_fact_and_cites_the_company_record(browser):
    # Rule W1 on the page itself: the facts, and for the record as a whole its address to check it on and its fetch date.
    answer = browser.get("/company/" + fx.LIEN_COMPANY)
    for label, value in (("Legal name", "INVENTED AIR CONDITIONING, LLC"), ("Document number", "T26000000001"), ("Status with the state", "Active"),
                         ("Entity type", "Florida limited liability company (LLC)"),
                         ("Date on record", "2019-05-06 (may be an effective date; confirm on the official record)"),
                         ("Principal address", "1 INVENTED WAY, BOYNTON BEACH, FL 33426")):
        assert f'<tr><th scope="row">{label}</th><td class="as-recorded">{value}</td></tr>' in answer.text, label
    assert ('<tr><th scope="row">Official record</th><td>'
            + record_link(SUNBIZ, "Florida Division of Corporations (Sunbiz) record, document number T26000000001, data published 2026-10-07", "T26000000001")
            + " · fetched about 2026-10-22</td></tr>") in answer.text
    assert "Report built 2026-11-24" in seen(answer.text)                 # the day the app was told is today, not the day the test runs
    opener = r'(?:<a href="(https://[^"]+)" target="_blank" rel="noopener noreferrer">|<button type="submit" class="as-link" form="(sunbiz-T26000000001)">)'
    checked = re.findall(r'<li>' + opener + r'[^<]+<span class="new-tab"[^>]*>↗</span><span class="unseen"> \(opens in a new tab\)</span></(?:a|button)>: data through \d{4}-\d{2}-\d{2}\.\n'
                         r'<details class="fold"><summary>More about this source</summary>\n<p>[^<]* Source: ' + opener + r'[^<]+<span[^>]*>↗</span><span[^>]*>[^<]*</span></(?:a|button)> · '
                         r'(fetched (?:about )?\d{4}-\d{2}-\d{2})</p>\n</details></li>', answer.text)
    assert checked == [("", "sunbiz-T26000000001", "", "sunbiz-T26000000001", "fetched about 2026-10-22"),   # the company's own record: its button, which sends the form
                       ("https://dos.fl.gov/sunbiz/search/", "", "https://dos.fl.gov/sunbiz/search/", "", "fetched 2026-11-18"),
                       ("https://www.myfloridalicense.com/portalsearches/VerifyLicensee", "", "https://www.myfloridalicense.com/portalsearches/VerifyLicensee", "",
                        "fetched about 2026-11-12")]   # each checked source: its link and its fetch date
    shortlist = browser.post("/search", data={"note": NOTE})
    assert len(re.findall(r'<button type="submit" class="as-link" form="sunbiz-T\d{11}">Florida Division', shortlist.text)) == 5   # each card's own record


def test_every_flag_on_the_page_carries_its_caveat_word_for_word(browser):
    lien = seen(browser.get("/company/" + fx.LIEN_COMPANY).text)
    assert lien.count("Open or closed is read from the state's federal lien files published through 2026-11-16. A release filed after that date "
                      "is not reflected. The state's files carry no dollar amount.") == 2      # once per lien
    inactive = browser.get("/company/" + fx.INACTIVE_COMPANY).text.replace("&#39;", "'")
    assert "<li>Data as of the snapshot date; changes since then aren't covered until the events file is loaded</li>" in inactive
    assert "<li>May be an effective date</li>" in browser.get("/company/" + fx.NEW_COMPANY).text
    license_page = seen(browser.get("/company/" + fx.LICENSE_COMPANY).text)
    assert "A license is held by a person who qualifies the business; this line is about the license, not the person." in license_page


def test_the_lien_report_shows_each_lien_with_its_own_source_and_fetch_date(browser):
    answer = browser.get("/company/" + fx.LIEN_COMPANY)
    text = seen(answer.text)
    assert "<h3>Florida Department of State federal lien filing 26FLR9900001</h3>" in answer.text
    assert "Date on the record: 2026-11-16" in text and "Status: closed. Certificate of release filed 2026-11-16." in text
    assert ("Source: " + record_link("https://dos.fl.gov/sunbiz/search/", "Florida Department of State federal lien filing 26FLR9900001") + " · fetched 2026-11-18"
            in answer.text)                                               # the state's search page, in a new tab, with the filing number on the link
    assert "Florida Department of State federal lien filing 19FLR9900002 · fetched about 2026-11-18" in text   # an estimated fetch time says "about" (rule W1)
    inactive = browser.get("/company/" + fx.INACTIVE_COMPANY)
    assert "<h3>Inactive with the state</h3>" in inactive.text and "1 flag found in 3 sources checked." in seen(inactive.text)
    assert "<li>Inactive with the Florida Division of Corporations</li>" in inactive.text
    assert "On record since 2026-06-15" in seen(browser.get("/company/" + fx.NEW_COMPANY).text)


def test_every_checked_source_and_every_unchecked_one_is_on_the_page(browser):
    answer = browser.get("/company/" + fx.NO_FLAG_COMPANY)
    text = shown(answer.text)
    for label in ("Florida Division of Corporations company record (Sunbiz): data through 2026-10-07.",
                  "Federal tax liens filed with the Florida Department of State: data through 2026-11-16.",
                  "Florida DBPR construction contractor licenses: data through 2026-11-10."):
        assert label in text
    for item in ("Florida DBPR discipline records against construction license holders", "Duval County recorded liens, tax warrants and judgments (coming soon)") + wording.NOT_CHECKED_ALWAYS:
        assert f"<li>{item}</li>" in answer.text.replace("&#39;", "'")
    assert text.index("Sources checked") < text.rindex("Not checked") < text.index("How this company was identified")


HOW = "How we matched these"                # the two summaries of a fold, typed out, not read from wording.py
MORE = "More about this source"
CAN_MISS = "What this report can miss"


def test_a_report_folds_its_rule_sentences_and_source_notes_closed_and_keeps_every_link_and_line_in_view():
    # Dec 17, 2026: Andres asked for the long text to fold. Each assertion fails if a paragraph that explains a rule is left in view,
    # if a fold opens by itself, if a fold takes a line he named as one to keep in view, or if a source's link is only inside a fold.
    browser = client_for(make()[0])
    link = re.search(r'href="(/company/' + fx.LIEN_COMPANY + r'\?from=[^"]+)"', browser.post("/search", data={"note": NOTE}).text).group(1)
    answer = browser.get(link)
    page = folds_of(answer.text)
    report = fx.builder().build(fx.LIEN_COMPANY, None)
    assert [fold["summary"] for fold in page.folds] == [CAN_MISS, MORE, MORE, MORE]   # rule W4's sentence, and one note per checked source
    assert not any(fold["open"] for fold in page.folds)                    # closed until opened
    assert page.folds[0]["text"] == W4_SENTENCE and W4_SENTENCE not in page.outside   # decision d46 answers question Q127: one tap away, right under the four facts
    for fold, (fact, note) in zip(page.folds[1:], zip(report.sources_checked, report.sources_checked_more)):
        assert note and fold["text"].startswith(note) and note not in page.outside   # the source's note is folded ...
        assert (f"<li>{record_link(fact.source_url, fact.citation, fx.LIEN_COMPANY)}: data through "
                in answer.text.replace("&#39;", "'"))                   # ... and its link stays in view, on its name, at the start of its own line
        assert f"{fact.citation}: data through " in page.outside
    assert "How this company was identified: from the business name" in page.outside   # a name search has no rule sentence, so nothing there folds
    for line in ("Active, on record since 2019", "1 flag found in 3 sources checked.", "Sourced public-record facts, not advice.",
                 "Court cases (coming soon)", "Fictitious names (the names a business trades under) that are not listed here, such as ones registered together with a person", "Not checked"):
        assert line in page.outside, line
    assert answer.text.count("<article>") >= 1 and page.articles_inside == 0   # every flag card stays in view
    quiet = folds_of(browser.get("/company/" + fx.NO_FLAG_COMPANY).text)   # with no flag
    assert "No flags found in the sources checked." in quiet.outside and quiet.folds[0]["summary"] == CAN_MISS
    assert "None shown for this company" in quiet.outside and "County liens, court cases and payment history" in quiet.outside   # and what keeps the first screen from reading as an all-clear


def test_the_report_of_a_company_found_by_its_address_folds_the_rule_and_keeps_what_was_typed_in_view():
    app, _ = make(extract=lambda note: dict(BY_ADDRESS), companies=at_palm_pkwy(active=2, inactive=0))
    browser = client_for(app)
    link = re.search(r'href="(/company/T26000000200\?from=[^"]+)"', browser.post("/search", data={"note": "8586 palm pwwy"}).text).group(1)
    page = folds_of(browser.get(link).text)
    assert ('How this company was identified: from the street "8586 palm pwwy" · found by its principal address on record · '
            "chosen by the user from the active companies listed. 1 other active company was listed with it.") in page.outside   # the short line, with its count
    folded = address_fold("8586 palm pwwy", "8586") + " Why this company matched ✓ house number 8586 ✓ street name PALM"
    assert "A company matches when" not in page.outside and {"open": False, "summary": HOW, "text": folded} in page.folds


def test_a_shortlist_and_an_address_page_fold_each_rule_paragraph_and_keep_the_cards_and_counts_in_view():
    acme = {"business_name": "Acme Roofing", "city": "Jacksonville", "street": "", "is_specific": True}
    answer = client_for(make(companies=five_out_of_level_order(), extract=lambda note: dict(acme))[0]).post("/search", data={"note": "acme roofing jacksonville"})
    page = folds_of(answer.text)
    assert len(page.folds) == 1 and page.folds[0]["summary"] == HOW and not page.folds[0]["open"]   # one fold, under the list, closed
    assert page.folds[0]["text"].startswith(f'You typed the business name "Acme Roofing" and the city "Jacksonville". {S12_SENTENCE} ')   # then why each company is listed
    assert "I read that as" not in answer.text                             # the fold above says it
    assert "2 companies on this list match the name you typed." in page.outside and page.articles_inside == 0
    assert all(f"/company/T2600000020{n}" in " ".join(page.links_outside) for n in range(1, 6))   # all five cards, with their links

    app, _ = make(extract=lambda note: dict(BY_ADDRESS), companies=at_palm_pkwy(active=1, inactive=2))
    page = folds_of(client_for(app).post("/search", data={"note": "8586 palm pwwy"}).text)
    folded = address_fold("8586 palm pwwy", "8586") + " Why this company matched INVENTED PIZZA 0 LLC ✓ house number 8586 ✓ street name PALM"
    assert page.folds == [{"open": False, "summary": HOW, "text": folded}, {"open": False, "summary": HOW, "text": S8_SENTENCE}]   # each where it stood
    for line in ("1 active company matches.", "2 inactive companies also match and are not listed."):
        assert line in page.outside, line
    assert page.articles_inside == 0 and "/company/T26000000200" in " ".join(page.links_outside)


def test_a_shortlist_keeps_its_line_about_the_strong_companies_it_left_out_in_view():
    many = [replace(c, document_number=f"T2600000040{n}", entity_name="INVENTED AIR CONDITIONING LLC", name_key="INVENTED AIR CONDITIONING LLC", principal_city="BOYNTON BEACH")
            for n, c in enumerate([next(c for c in fx.load_companies() if c.document_number == fx.LIEN_COMPANY)] * 7)]
    page = folds_of(client_for(make(companies=many)[0]).post("/search", data={"note": NOTE}).text)
    left_out = "2 more companies have the name and city you typed and are not on this list."
    assert left_out and left_out in page.outside and not any(left_out in fold["text"] for fold in page.folds)


def test_folding_moves_text_and_changes_no_word_of_a_report():
    # With each fold's summary taken out, the page reads word for word as the report's own lines, which are what the terminal prints.
    # It fails if a word is added, dropped or moved out of its sentence when a paragraph goes into a fold.
    for document_number in (fx.LIEN_COMPANY, fx.NO_FLAG_COMPANY):
        answer = client_for(make()[0]).get("/company/" + document_number)
        unfolded = shown(re.sub(r"<summary>[^<]*</summary>", "", answer.text)).replace("&#39;", "'")
        report = fx.builder().build(document_number, None)
        for fact in report.sources_checked:
            assert f"{' '.join(fact.text.split())} Source: {fact.citation} · {fact.fetched_text}" in unfolded, fact.citation
        assert report.summary in unfolded and W4_SENTENCE in unfolded
        assert f"How this company was identified: {report.identification.text}" in unfolded


def test_a_company_name_that_holds_markup_is_shown_as_text_and_never_as_markup():
    hostile = '<script>alert("x")</script> & <b>INVENTED</b> CO LLC'
    company = replace(next(c for c in fx.load_companies() if c.document_number == fx.LIEN_COMPANY), entity_name=hostile)
    app, _ = make(companies=[company])
    browser = client_for(app)
    for answer in (browser.post("/search", data={"note": NOTE}), browser.get("/company/" + fx.LIEN_COMPANY)):
        assert "<script>" not in answer.text and "<b>INVENTED</b>" not in answer.text
        assert "&lt;script&gt;alert(&#34;x&#34;)&lt;/script&gt; &amp; &lt;b&gt;INVENTED&lt;/b&gt; CO LLC" in answer.text
        assert hostile in seen(answer.text)                               # a person still reads the name exactly as the state has it


def test_markup_in_any_value_a_page_shows_is_escaped_and_no_template_can_switch_that_off():
    # Every place a page prints data, not only the company's name: what the extraction step read, a city, a citation, a status note.
    mark = "<i>x</i>"
    base = next(c for c in fx.load_companies() if c.document_number == fx.LIEN_COMPANY)
    company = replace(base, principal_city="BOYNTON" + mark, principal_address_1="1 INVENTED WAY" + mark)
    flags = [replace(row, citation=row.citation + mark, status_note="Note" + mark, caveat=row.caveat + mark)
             for row in fx.load_flags() if row.document_number == fx.LIEN_COMPANY]
    seven = [replace(base, document_number=f"T2600000010{n}", entity_name=f"INVENTED AIR{mark} {suffix}", name_key=f"INVENTED AIR {suffix}")
             for n, suffix in enumerate(("LLC", "INC", "CORP", "CO", "LTD", "LP", "PA"), start=1)]   # two of these land UNDER the list
    app, _ = make(companies=[company], flags=flags, extract=lambda note: {**FIELDS, "business_name": "Invented" + mark + " Air Conditioning", "street": "Bay" + mark})
    browser = client_for(app)
    shortlist = browser.post("/search", data={"note": NOTE})
    report = browser.get(re.search(r'href="(/company/[^"]+)"', shortlist.text).group(1))
    under, _ = make(companies=seven, extract=lambda note: {"business_name": "Invented Air", "city": "", "street": "", "is_specific": True})
    under_the_list = client_for(under).post("/search", data={"note": "invented air"})
    for answer, times in ((shortlist, 2), (report, 9), (under_the_list, 7)):
        assert "<i>" not in answer.text and answer.text.count("&lt;i&gt;x&lt;/i&gt;") >= times, (answer.url, answer.text.count("&lt;i&gt;x&lt;/i&gt;"))
    for path in sorted((WEB / "templates").glob("*.html")):               # and no template may opt out of escaping, for any value
        text = path.read_text()
        assert "|safe" not in text.replace(" ", "") and "autoescape" not in text and "Markup" not in text, path.name


@pytest.mark.parametrize("address", ["/company/nonsense", "/company/T26000000099", "/company/t26000000001", "/company/T26000000001%27%20or%201=1",
                                     "/company/%3Cscript%3Ealert(1)%3C%2Fscript%3E", "/company/..%2F..%2Fetc", "/no-such-page", "/company/"])
def test_an_address_that_names_no_company_gets_a_plain_404_that_repeats_nothing(browser, address):
    answer = browser.get(address)
    # Since leg E1 every page has the header (the link past it, the name, the link to a new search) and the footer (the disclaimer). Between them the 404 says what it did.
    # Since leg H1 the footer also holds the year, the place and Datum's own contact address, and since Dec 17, 2026 it ends with the links to the terms and the privacy page.
    assert answer.status_code == 404 and seen(answer.text) == ("Not found | Datum Skip to content Datum Beta New search Not found Nothing was found at this address. Search again "
                                                                "Sourced public-record facts, not advice. Verify on the official record before relying on them. "
                                                                "© 2026 Datum Jacksonville, Florida hello@datumriskservices.com Terms Privacy")
    assert "script" not in answer.text.lower().replace('<meta name="robots"', "") and "nonsense" not in answer.text and "T26000000099" not in answer.text


def test_the_searchs_own_address_leads_to_the_search_box_and_searches_nothing():
    # Until Dec 24, 2026 somebody who opened /search from the address bar got an error page. A note in an address would land in a history and a log, so it is dropped.
    app, handed = make()
    answer = client_for(app).get("/search?note=jane+doe", follow_redirects=False)
    assert (answer.status_code, answer.headers["location"], answer.text) == (303, "/", "")
    assert 'name="note"' in client_for(app).get("/search").text and handed == []
    assert client_for(app).put("/search").status_code == 405


# --- The token that links a shortlist to a report ---------------------------------------------------

def test_a_shortlists_token_is_forgotten_after_an_hour_and_the_oldest_goes_first():
    now = [1000.0]
    picks = Picks(keep=2, seconds=3600, clock=lambda: now[0])
    how = fx.builder and __import__("datum.models", fromlist=["Identification"]).Identification(business_name="Acme", level="Strong", evidence=("ACTIVE",))
    first = picks.put({"T1": how})
    assert picks.get(first, "T1") == how and picks.get(first, "T2") is None and picks.get(None, "T1") is None and picks.get("unknown", "T1") is None
    now[0] += 3600
    assert picks.get(first, "T1") == how                                  # exactly an hour old: still there
    now[0] += 1
    assert picks.get(first, "T1") is None and first not in picks.entries  # an hour and a second later it is gone
    second, third, fourth = picks.put({"T1": how}), picks.put({"T1": how}), picks.put({"T1": how})
    assert picks.get(second, "T1") is None and picks.get(third, "T1") == how and picks.get(fourth, "T1") == how   # only the newest two are kept
    assert len({first, second, third, fourth}) == 4 and all(len(token) >= 16 for token in (first, second, third, fourth))


def test_the_back_button_finds_a_list_again_at_an_address_of_its_own():
    # Decision d44. A browser can't show the answer to a POST again without sending the search a second time, and Chrome shows an error
    # page in its place. So a search that lists companies sends the browser to an address, and that address gives the same page each time.
    by_address = {"business_name": "", "city": "", "street": "1 Invented Way", "is_specific": False}
    for fields, heading in ((FIELDS, "Is this the company you mean?"), (by_address, wording.address_heading(False))):
        app, handed = make(extract=lambda note, fields=fields: dict(fields))
        browser = client_for(app)
        sent = browser.post("/search", data={"note": NOTE}, follow_redirects=False)
        assert sent.status_code == 303 and sent.text == ""                # 303 is what makes the browser ask with a GET, whose page Back can show
        assert re.fullmatch(r"/results/[A-Za-z0-9_-]{22}", sent.headers["location"])
        page = browser.get(sent.headers["location"])
        assert page.status_code == 200 and page.headers["content-type"] == "text/html; charset=utf-8" and f"<h1>{heading}</h1>" in page.text
        report = browser.get(re.search(r'href="(/company/[^"]+)"', page.text).group(1))
        assert report.status_code == 200 and wording.IDENTIFIED_BY_NUMBER not in report.text   # the list's links know how the company was found
        assert browser.get(sent.headers["location"]).content == page.content   # Back
        token = re.search(r"\?from=([A-Za-z0-9_-]{22})", page.text).group(1)
        assert browser.get("/results/" + token).status_code == 404 and sent.headers["location"].rsplit("/")[-1] not in page.text   # a report's link, sent to someone, doesn't open the list
        assert handed == [NOTE]                                           # and the model was asked once


def test_the_answer_to_a_search_says_how_long_each_step_took_and_nothing_else():
    steps = lambda answer: re.sub(r"\d+", "N", answer.headers.get("server-timing", ""))   # noqa: E731
    post = lambda **given: client_for(make(**given)[0]).post("/search", data={"note": NOTE}, follow_redirects=False)   # noqa: E731
    by_address = {"business_name": "", "city": "", "street": "1 Invented Way", "is_specific": False}

    def unreachable(note):
        raise RuntimeError(note)
    assert steps(post()) == steps(post(extract=lambda note: by_address)) == "model;dur=N, companies;dur=N"
    assert steps(post(extract=unreachable)) == "model;dur=N"               # a step that failed took time too
    assert steps(client_for(make()[0]).get("/")) == ""

    def slow(note):
        time.sleep(0.05)
        return by_address
    assert 50 <= int(re.match(r"model;dur=(\d+)", post(extract=slow).headers["server-timing"]).group(1)) < 5000   # milliseconds


def test_a_list_is_shown_again_without_the_database_and_without_spending_a_search():
    app, _ = make(caps=limits.caps_from(limits.Settings(searches_per_visitor=1)))
    browser = client_for(app)
    address = browser.post("/search", data={"note": NOTE}, follow_redirects=False).headers["location"]
    asked = len(app.state.search_backend.calls)
    assert asked and all(browser.get(address).status_code == 200 for _ in range(3)) and len(app.state.search_backend.calls) == asked
    assert browser.post("/search", data={"note": NOTE}).status_code == 429   # the allowance of one was spent by the search, and not by the visits


def test_a_list_that_is_no_longer_kept_says_so_and_offers_the_search_box(browser):
    answer = browser.get("/results/a-code-that-nobody-was-given")
    assert answer.status_code == 404 and "This list of companies is no longer kept. Search again to see it." in answer.text
    assert '<form method="post" action="/search">' in answer.text and "a-code-that-nobody" not in answer.text


def test_the_page_of_a_list_is_forgotten_with_the_list():
    now = [1000.0]
    picks = Picks(keep=2, seconds=3600, clock=lambda: now[0])
    first = picks.put({})
    assert picks.page(first) == picks.page("") == b""                     # nothing is there before the page is made
    now[0] += 1800
    code = picks.keep_page(first, b"<p>a list</p>")                       # the page doesn't start the hour again
    now[0] += 1800
    assert picks.page(code) == b"<p>a list</p>" and picks.page(first) == picks.page("unknown") == b""
    now[0] += 1
    assert picks.page(code) == b"" and picks.entries == {}
    oldest = picks.put({})
    codes = [picks.keep_page(oldest, b"<p>old</p>")]
    picks.put({}), picks.put({})
    codes.append(picks.keep_page(oldest, b"<p>old</p>"))                  # two newer lists pushed it out, and it doesn't come back
    assert [picks.page(code) for code in codes] == [b"", b""] and len(picks.entries) == 2


def test_an_old_shortlist_is_forgotten_even_when_nobody_asks_for_it_again():
    # The review found that an entry was only removed when its own token was looked up. One that nobody reopened stayed for as long as
    # the app ran, while the docstring and question Q44 said "at most an hour".
    now = [1000.0]
    picks = Picks(clock=lambda: now[0])
    how = __import__("datum.models", fromlist=["Identification"]).Identification(business_name="Acme", level="Strong", evidence=("ACTIVE",))
    old = picks.put({"T1": how})
    now[0] += 3601
    newer = picks.put({"T2": how})                                        # somebody else searches. Nobody has asked for the old token
    assert old not in picks.entries and list(picks.entries) == [newer]
    now[0] += 3601
    assert picks.get("some-other-token", "T9") is None and picks.entries == {}   # a lookup of any token forgets the old ones too


def test_a_token_from_one_shortlist_says_nothing_about_a_company_that_was_not_on_it(browser):
    shortlist = browser.post("/search", data={"note": NOTE})
    token = re.search(r"\?from=([A-Za-z0-9_-]+)", shortlist.text).group(1)
    off_the_list = [c.document_number for c in fx.load_companies() if c.document_number not in shortlist.text]
    assert len(off_the_list) == 1                                         # six invented companies, five on the list
    other = seen(browser.get(f"/company/{off_the_list[0]}?from={token}").text)
    assert "opened by its document number, so no match level applies." in other and "match level" not in other.replace("no match level applies", "")


# --- A phone, and the files the pages load ----------------------------------------------------------

def test_every_page_has_a_viewport_tag_and_loads_only_the_apps_own_style_sheets(browser):
    pages = [browser.get("/"), browser.post("/search", data={"note": NOTE}), browser.get("/company/" + fx.LIEN_COMPANY), browser.get("/company/nonsense")]
    for answer in pages:
        assert '<meta name="viewport" content="width=device-width, initial-scale=1">' in answer.text
        assert re.findall(r'<link rel="stylesheet" href="([^"]+)">', answer.text) == ["/static/datum.css"]   # one style sheet, Datum's own, since leg E1
        # Until leg E1 no page held a script at all. A page with the search box now loads the search form's script file, and nothing is written into
        # the page itself: every <script> tag is exactly this one, with no code between its tags, and no tag carries an on... handler.
        scripts = re.findall(r"<script[^>]*>.*?</script>", answer.text, flags=re.DOTALL)
        expected = ['<script src="/static/datum.js" defer></script>'] if '<form method="post" action="/search">' in answer.text else []   # a record link's form loads nothing
        if answer is pages[0]:              # the home page also loads the file that moves it as it scrolls (leg H1), and no other page does
            expected.append('<script src="/static/motion.js" defer></script>')
        assert scripts == expected and answer.text.count("<script") == len(scripts)
        assert not re.findall(r"\son[a-z]+\s*=", answer.text) and "javascript:" not in answer.text.lower()
        assert "http://" not in answer.text.replace("http://www.w3.org", "")   # nothing loaded from elsewhere
        outside = [link for link in re.findall(r'(?:src|href)="(https?://[^"]+)"', answer.text)]
        if answer is pages[0]:              # the home page links to the survey of decision d35, once, and to nothing else outside the app (leg H1)
            assert outside == ["https://docs.google.com/forms/d/e/1FAIpQLSd7qHP60lcCptoag9YjJGJrNO9ff2u0FhBUi7Dl5fROVkF51A/viewform"]
            assert 'target="_blank" rel="noopener noreferrer"' in answer.text and not re.findall(r'src="https?://', answer.text)   # a link, which loads nothing
            outside = []
        assert all(link.startswith(("https://search.sunbiz.org/", "https://dos.fl.gov/", "https://www.myfloridalicense.com/", MAPS)) for link in outside)   # only links to the sources, and to a map of a principal address
        assert answer.text.count(MAPS) == answer.text.count('<a class="map-link" href="' + MAPS) and not re.findall(r'src="https?://', answer.text)   # a map is a link a reader taps; nothing of Google's is loaded


def test_nothing_of_datums_own_sets_a_width_wider_than_a_phone():
    # Acceptance test A11: usable at 390 pixels. tests/test_web_design.py reads the same files for a width hidden behind a variable.
    own = [WEB / "static" / "datum.css"] + sorted((WEB / "templates").glob("*.html"))
    assert len(own) == 19                                                 # the style sheet and eighteen templates, one for the page of a location (decision d70), two for the boxes above the list (decisions d67 and d69), three for the locations on record (leg N2), two of them for the address results (leg D1), one for record links and one for the terms and privacy pages (Dec 17, 2026)
    for path in own:
        text = path.read_text()
        widths = [int(number) for number in re.findall(r"width\s*[:=]\s*[\"']?(\d+)\s*px", text)]
        assert all(width <= 390 for width in widths), (path.name, widths)
        other_units = re.findall(r"width\s*:\s*[\d.]+\s*(?:rem|em|vw|ch|pt|cm|in)\b", text)   # 40rem is about 640 pixels: a width in any unit but % is refused
        assert other_units == [] and "min-width" not in text, (path.name, other_units)
        assert "style=" not in text and "<style" not in text              # no inline style: the page's rules live in the two files, as the policy header requires


def test_the_templates_hold_no_sentence_of_their_own():
    # Every sentence on a page comes from wording.py or from the data. What is left of a template once its tags are removed must be marks only.
    for path in sorted((WEB / "templates").glob("*.html")):
        text = path.read_text()
        text = re.sub(r"\{%.*?%\}|\{\{.*?\}\}|\{#.*?#\}", " ", text, flags=re.DOTALL)   # Jinja's own tags, and its comments, which never reach a page
        text = re.sub(r"<[^>]+>", " ", text)                                # HTML tags
        words = re.findall(r"[A-Za-z]{2,}", text)
        assert words == [], (path.name, words)
        # A sentence can also hide inside a tag, in an attribute a person reads or hears. None of the templates may have one.
        hidden = re.sub(r'<input type="hidden" name="\w+" value="[^"]*">', " ", path.read_text())   # a hidden field's value is sent and never shown or read aloud
        spoken = re.findall(r"\b(placeholder|title|alt|aria-label|aria-description|value|label)\s*=", hidden)
        assert spoken == (["value"] if path.name == "_form.html" else []), (path.name, spoken)
    form = (WEB / "templates" / "_form.html").read_text()
    assert ' value="{{ words_read }}"' in form                             # the one value: what the extraction step read, in the search box again (decision d48)


def test_the_style_sheet_and_the_fonts_are_served_and_each_font_is_the_file_the_readme_describes(browser):
    # Until leg E1 this test read Pico CSS's checksum. Pico is gone, and the two font files are now the files that came from somewhere else.
    # Leg H1 replaced Archivo and Public Sans with the two typefaces of the approved mockup's calm look, and the old files are gone.
    sheet = browser.get("/static/datum.css")
    assert sheet.status_code == 200 and sheet.headers["content-type"].startswith("text/css")
    readme = (WEB / "static" / "README.md").read_text()
    fonts = sorted((WEB / "static" / "fonts").glob("*.woff2"))
    assert [font.name for font in fonts] == ["instrument-sans-latin.woff2", "jetbrains-mono-latin.woff2"]
    for font in fonts:
        assert hashlib.sha256(font.read_bytes()).hexdigest() in readme, font.name       # a replaced file fails here until the README says so
        served = browser.get(f"/static/fonts/{font.name}")
        assert served.status_code == 200 and served.content[:4] == b"wOF2", font.name   # the first four bytes of a WOFF2 font file
        assert f"/static/fonts/{font.name}" in sheet.text                               # and the style sheet loads it from the app itself
    for license_file in ("INSTRUMENT_SANS_OFL.txt", "JETBRAINS_MONO_OFL.txt"):
        assert "SIL Open Font License, Version 1.1" in (WEB / "static" / "fonts" / license_file).read_text()
    assert sorted(path.name for path in (WEB / "static" / "fonts").iterdir()) == ["INSTRUMENT_SANS_OFL.txt", "JETBRAINS_MONO_OFL.txt", "instrument-sans-latin.woff2", "jetbrains-mono-latin.woff2"]   # and nothing else is served from the folder
    assert not (WEB / "static" / "pico.min.css").exists() and browser.get("/static/pico.min.css").status_code == 404


def test_a_card_says_when_a_registrations_county_is_the_place_typed_and_the_report_says_it_with_the_registration_as_its_source():
    # Leg F3, rules P6 and P10. Two companies trade under the typed name. The one whose registration names the county typed
    # comes first, and its card says so under the trade-name line, with the registration's own source. Without the place
    # the OTHER company would come first, because its registered name is a little more like what was typed (the first
    # review round found this test passing with rule P6 switched off, when the two were the other way round).
    companies = fx.load_companies()
    owner = next(c for c in companies if c.document_number == fx.LIEN_COMPANY)
    other = next(c for c in companies if c.document_number == fx.NO_FLAG_COMPANY)

    def registered(company, number, county, city):
        return company, TradeName(
            document_number=company.document_number, trade_name="SUNNY SUBS", registration_number=number, status="active",
            filed_date=fx.BUILT_ON, expiration_date=fx.BUILT_ON.replace(year=fx.BUILT_ON.year + 5), source_url="https://dos.fl.gov/sunbiz/search/",
            fetched_at=datetime(2026, 12, 3, 20, 41, 49, tzinfo=timezone.utc), fetched_at_is_approximate=False,
            registration_county=county, mailing_city=city, mailing_zip="99990",
        )

    names = [registered(other, "X26000900001", "MULTIPLE", "ELSEWHERE"), registered(owner, "X26000900002", "ST. JOHNS", "ELSEWHERE")]
    fields = {"business_name": "Sunny Subs", "city": "Saint Johns", "street": "", "is_specific": True}
    app, _ = make(extract=lambda note: dict(fields), trade_names=names, by_name=[])
    browser = client_for(app)
    shortlist = browser.post("/search", data={"note": "sunny subs saint johns"})
    first_card, second_card = (card.split("</article>")[0] for card in shortlist.text.split("<article>")[1:3])
    assert owner.document_number in first_card and other.document_number in second_card
    no_place = client_for(make(extract=lambda note: dict(fields, city=""), trade_names=names, by_name=[])[0]).post("/search", data={"note": "sunny subs"})
    assert other.document_number in no_place.text.split("<article>")[1]   # with no city given, and so no place to agree, the other company is first
    # Dec 24, 2026. The address on this card is in another town, so the card says why the place matches. It is the one kind of card with a sentence of its own.
    line = "The place matches through its trade name, which was registered with St. Johns as its county."
    assert f'<p class="reason as-recorded">{line}</p>' in first_card and "The place matches" not in second_card
    assert why_of(shortlist.text)[owner.entity_name] == "Its trade name is the name you typed, and was registered with St. Johns as its county."
    assert why_of(shortlist.text)[other.entity_name] == "Its trade name is the name you typed. Its principal address is in Miami."
    # The registration's source stands on the card once, and it covers the sentence.
    assert first_card.count('href="https://dos.fl.gov/sunbiz/search/"') == 1 and first_card.count(trade_source_line("X26000900002")) == 1
    assert "<small>(Source:" not in first_card
    assert second_card.count(trade_source_line("X26000900001")) == 1      # the other company's card names its own registration
    assert "99990" not in shortlist.text                                  # no ZIP code was typed, so the registration's is not shown (question Q105)
    assert '<span class="tag">Name and place match</span>' in first_card and '<span class="tag">Only the name matches</span>' in second_card   # the registration has the name, and its county is the place
    report = seen(browser.get(re.search(r'href="(/company/' + owner.document_number + r'[^"]+)"', shortlist.text).group(1)).text)
    identified, by_registration = report.split(wording.LABEL_MATCHED_BY)
    assert "hat registration" not in identified and "ST. JOHNS" not in identified and "X26000900002" not in identified   # the identification line stands under the COMPANY's source (question Q84)
    assert "The registration of the trade name SUNNY SUBS names ST. JOHNS as its county." in by_registration and "X26000900002" in by_registration and "2026-12-03" in by_registration   # the county that decided the label stands apart, with its own
    banned = re.compile(r"\b(" + "|".join(wording.BANNED_WORDS) + r")\b", re.IGNORECASE)
    assert not banned.search(seen(shortlist.text))


def test_the_home_page_answers_200_holds_the_search_form_and_its_form_reaches_the_search(browser):
    # Leg H1: the home page is the approved design, and the search box in its hero is the real search.
    home = browser.get("/")
    assert home.status_code == 200 and home.text.count('<form method="post" action="/search">') == 1
    assert '<input id="note" name="note" type="text" maxlength="500" required' in home.text and '<label for="note">Describe the client</label>' in home.text
    assert "Know who you&#39;re working for" in home.text and '<body class="home">' in home.text
    answer = browser.post("/search", data={"note": NOTE})                # what the form sends: one field, named note, by POST
    assert answer.status_code == 200 and "Is this the company you mean?" in answer.text and '<body>' in answer.text   # and no other page takes the home page's class



def test_a_card_and_its_report_say_when_a_trade_names_registration_ran_out_since_the_states_list():
    # Decision d51: on Jan 1, 2027 the name still finds its company, and the page says the date and that a renewal may be missing.
    companies, fetched = fx.load_companies(), datetime(2026, 12, 3, 20, 41, 49, tzinfo=timezone.utc)
    owner = next(c for c in companies if c.document_number == fx.NO_FLAG_COMPANY)
    row = TradeNameRow("X26000900001", "SUNNY SUBS BARTRAM PARK", "https://dos.fl.gov/sunbiz/search/", fetched, False, date(2026, 12, 31))
    matched = TradeName(owner.document_number, row.trade_name, row.registration_number, "active", date(2021, 5, 4), row.expiration_date, row.source_url, fetched, False)
    note = "Registered through Dec 31, 2026. Datum has not seen a newer state list, so a renewal may be missing."

    def pages(day):
        app, _ = make(extract=lambda text: {"business_name": "Sunny Subs Bartram Park", "city": "", "street": "", "is_specific": True}, trade_names=[(owner, matched)],
                      by_name=[c for c in companies if c is not owner], report_trade_names={"trade_names": {owner.document_number: [row]}}, today=lambda: day)
        browser = client_for(app)
        card = browser.post("/search", data={"note": "sunny subs bartram park"}).text.split("<article>")[1].split("</article>")[0]
        return card, browser.get(re.search(r'href="(/company/' + fx.NO_FLAG_COMPANY + r'[^"]+)"', card).group(1)).text

    card, report = pages(date(2027, 1, 1))
    pill = PILL.format(name=row.trade_name)
    assert f'{pill}\n<p class="note">{note}</p>' in card and card.count(note) == 1
    assert f'{pill}\n<p class="note">{note}</p>' in report and f"fetched 2026-12-03<br>{note}</span></li>" in report
    assert not any("Registered through" in page for page in pages(date(2026, 12, 31)))   # up to its last day nothing is added

    # A typed ZIP code that only the registration has: no sentence on the page says that the name is registered today.
    def results(day, zip_code="", **data):
        fields = {"business_name": "Sunny Subs Bartram Park", "city": "", "street": "", "is_specific": True, "zip_code": zip_code}
        return client_for(make(extract=lambda text: fields, today=lambda: day, **data)[0]).post("/search", data={"note": f"sunny subs bartram park {zip_code}"}).text

    by_zip = results(date(2027, 1, 1), "32258", trade_names=[(owner, replace(matched, mailing_zip="32258"))], by_name=[])
    assert "was registered with a mailing address in ZIP code 32258." in seen(by_zip) and "is registered" not in seen(by_zip) and by_zip.count(note) == 1
    # Seven companies of one name: five are on the list and two under it, and every card has the note.
    seven = [replace(owner, document_number=f"T2600000010{n}", entity_name=f"SUNNY SUBS BARTRAM PARK {suffix}", name_key=f"SUNNY SUBS BARTRAM PARK {suffix}")
             for n, suffix in enumerate(("LLC", "INC", "CORP", "CO", "LTD", "LP", "PA"), start=1)]
    many = {"companies": seven, "trade_names": [(company, replace(matched, document_number=company.document_number)) for company in seven]}
    assert results(date(2027, 1, 1), **many).count(note) == 7 and results(date(2026, 12, 31), **many).count(note) == 0


def test_a_report_shows_its_companys_trade_names_under_the_summary_each_linked_to_the_states_search():
    # Leg J1. It fails if the names move below the records, lose their link or their registration number, let markup through,
    # or if a report without names says a sentence about them.
    fetched = datetime(2026, 12, 3, 20, 41, 49, tzinfo=timezone.utc)
    name = TradeNameRow("Z26000000001", "INVENTED ACORN <b>&</b> CO", "https://dos.fl.gov/sunbiz/search/", fetched, False, date(2029, 12, 31))
    browser = client_for(make(report_trade_names={"trade_names": {fx.NO_FLAG_COMPANY: [name]}})[0])
    page = browser.get("/company/" + fx.NO_FLAG_COMPANY).text
    assert ('<section class="trade-names">\n<p><strong>Also registered to trade under:</strong></p>\n<ul>\n'
            '<li>' + record_link("https://dos.fl.gov/sunbiz/search/", "INVENTED ACORN &lt;b&gt;&amp;&lt;/b&gt; CO") + ' '
            '<span class="registration">Florida Division of Corporations fictitious name registration Z26000000001 · fetched 2026-12-03</span></li>') in page   # escaped, never markup
    text = seen(page)
    assert text.index("Active, on record since") < text.index("Also registered to trade under:") < text.index("The records behind this summary")
    assert "<li>Fictitious names (the names a business trades under) that are not listed here, such as ones registered together with a person</li>" in page   # question Q128: the report did not check them all
    assert BANNED.findall(text) == []
    without = client_for(make()[0]).get("/company/" + fx.NO_FLAG_COMPANY).text
    assert 'class="trade-names"' not in without and "trade name registration" not in seen(without).lower()


def test_the_page_for_emro_corporation_shows_sinsations_linked_to_its_registration():
    # The real case of tests/fixtures/report_cases/, as a browser gets it. It fails if the page drops the name or its registration number.
    app, _ = make(companies=fx.load_companies(fx.CASES), flags=[], report_trade_names={"trade_names": fx.case_report_trade_names()})
    page = client_for(app).get("/company/" + fx.EMRO).text
    assert "Also registered to trade under: SINSATIONS Florida Division of Corporations fictitious name registration G19000058120" in seen(page)
    assert record_link("https://dos.fl.gov/sunbiz/search/", "SINSATIONS") in page   # the state's search, in a new tab, with the registration number beside it


# --- Links to official records, and the folds as bulleted groups (Dec 17, 2026) ----------------------------------------

def every_page(browser):
    """A report with liens, one with a license, a shortlist, an address page and a report found by address: every kind of record link."""
    shortlist = browser.post("/search", data={"note": NOTE}).text
    app, _ = make(extract=lambda note: dict(BY_ADDRESS), companies=at_palm_pkwy(active=2, inactive=1))
    by_address = client_for(app)
    address = by_address.post("/search", data={"note": "8586 palm pwwy"}).text
    picked = by_address.get(re.search(r'href="(/company/T26000000200\?from=[^"]+)"', address).group(1)).text
    return {"lien report": browser.get("/company/" + fx.LIEN_COMPANY).text, "license report": browser.get("/company/" + fx.LICENSE_COMPANY).text,
            "inactive report": browser.get("/company/" + fx.INACTIVE_COMPANY).text, "new company report": browser.get("/company/" + fx.NEW_COMPANY).text,
            "shortlist": shortlist, "address page": address, "report found by address": picked}


def test_every_link_to_an_official_record_opens_in_a_new_tab_and_says_so():
    # It fails if one link to a source's site opens in the same tab, keeps a way back to this page (noopener) or sends where it came
    # from (noreferrer), or loses the arrow or the words a screen reader says. The app's own links, and the survey and mail links of
    # the home page, are not records and are left as they are.
    kinds = set()
    for name, page in every_page(client_for(make()[0])).items():
        outside = re.findall(r'<a href="(https?://[^"]+)"([^>]*)>(.*?)</a>', page, flags=re.DOTALL)
        buttons = re.findall(r'<button type="submit" class="as-link" form="sunbiz-(T\d{11})">(.*?)</button>', page, flags=re.DOTALL)
        assert outside or buttons, name
        kinds = kinds | ({"link"} if outside else set()) | ({"form"} if buttons else set())
        for url, attributes, inner in outside:
            assert attributes == ' target="_blank" rel="noopener noreferrer"', (name, url, attributes)
            assert inner.endswith(CUE), (name, url, inner)                # the small arrow, and "(opens in a new tab)" for a screen reader
        for number, inner in buttons:
            assert inner.endswith(CUE), (name, number, inner)
        rules = page.count('<a class="rules-link" href="/matching" target="_blank" rel="noopener">')   # the app's own page of matching rules, the one page of ours that opens in a new tab (Dec 24, 2026)
        assert page.count('aria-hidden="true">↗</span>') == len(outside) + len(buttons) + rules and rules == ("shortlist" in name), name   # no arrow without its link
    assert kinds == {"link", "form"}                                      # both kinds were read
    css = (WEB / "static" / "datum.css").read_text()
    assert ".unseen { position: absolute;" in css and ".new-tab {" in css   # the words are kept from sight, and the arrow is drawn small


def test_a_company_record_link_is_a_form_that_asks_the_states_search_for_its_document_number():
    # docs/access/sunbiz.md, tested 2026-09-15: the search answers a document number only to a POST of these three fields, and a link to
    # its address opens an empty form. It fails if a field, its value, the method, the address, the new tab or the button's form is wrong.
    for name, page in every_page(client_for(make()[0])).items():
        forms = re.findall(r'<form id="sunbiz-(T\d{11})"([^>]*)>(.*?)</form>', page)
        assert forms, name
        for number, attributes, fields in forms:
            assert attributes == (' class="record-form" method="post" action="https://search.sunbiz.org/Inquiry/CorporationSearch/ByDocumentNumber" '
                                  'target="_blank" rel="noopener noreferrer"'), (name, attributes)
            assert fields == (f'<input type="hidden" name="SearchTerm" value="{number}"><input type="hidden" name="InquiryType" value="DocumentNumber">'
                              '<input type="hidden" name="SearchNameOrder" value="">'), (name, fields)
        ids = [number for number, _, _ in forms]
        assert len(ids) == len(set(ids)), name                            # one form per company on a page
        assert set(re.findall(r'form="sunbiz-(T\d{11})"', page)) == set(ids), name   # every button sends a form that is on the page, and every form has a button
        plain = re.findall(r'<a href="https://search\.sunbiz\.org/Inquiry/CorporationSearch/ByDocumentNumber"[^>]*>([^<]*)', page)
        assert set(plain) <= {"Florida Division of Corporations (Sunbiz) company records"}, (name, plain)   # no plain link to the empty form, except a count's, which names no one company
    report = every_page(client_for(make()[0]))["lien report"]
    assert f'<td>{record_link(SUNBIZ, "Florida Division of Corporations (Sunbiz) record, document number T26000000001, data published 2026-10-07", "T26000000001")}' in report
    address = every_page(client_for(make()[0]))["address page"]
    assert record_link(SUNBIZ, "Florida Division of Corporations (Sunbiz) company records") in address   # a count names no one company, so it stays a link to the search


def test_federal_lien_and_license_links_stay_search_page_links_with_their_number_beside_them():
    # A lien filing and a license have no form to fill from here: their link opens the source's search page in a new tab, and the
    # number to type there is on the link itself. It fails if either becomes a form or loses its number.
    browser = client_for(make()[0])
    lien = browser.get("/company/" + fx.LIEN_COMPANY).text
    license_page = browser.get("/company/" + fx.LICENSE_COMPANY).text
    for page, url, number in ((lien, "https://dos.fl.gov/sunbiz/search/", "26FLR9900001"), (lien, "https://dos.fl.gov/sunbiz/search/", "19FLR9900002"),
                              (license_page, "https://www.myfloridalicense.com/portalsearches/VerifyLicensee", "CGC9900004")):
        line = re.search(r'<li class="source">Source: (.*?)</li>', page[page.index(number):], flags=re.DOTALL).group(1)
        assert line.startswith(f'<a href="{url}" target="_blank" rel="noopener noreferrer">') and f"{number}{CUE}</a> · fetched" in line, (number, line)


def test_the_policy_header_lets_a_form_go_to_this_app_and_to_the_states_corporate_search_and_nowhere_else(browser):
    # It fails if form-action loses 'self' (the search box), names any other host or a wildcard, or allows plain http.
    policy = browser.get("/company/" + fx.LIEN_COMPANY).headers["content-security-policy"]
    form_action = [part.strip() for part in policy.split(";") if part.strip().startswith("form-action")]
    assert form_action == ["form-action 'self' https://search.sunbiz.org"]
    assert policy.count("sunbiz") == 1 and "*" not in policy and "http:" not in policy


OLD_PROSE = ("A company matches when its principal address on record begins with the house number 8586, and every word of its street name is among the "
             "words you typed once three things are left out of both: the kind of street, such as ST or PKWY; a direction (N, S, E, W, NORTH, SOUTH, EAST, "
             "WEST, NE, NW, SE or SW); and an office unit word (STE, SUITE, BLDG, FL, FLOOR, RM or ROOM) with the one word after it, unless that word is a "
             "unit word too. A street name with no word left after that matches nothing. Words that stand side by side may be written as one, so RACE TRACK and RACETRACK are the same. That never joins a number, a word that is left out, or an APT, UNIT or LOT, and a single letter at the end only to other single letters, as in P G A. Punctuation counts as a space, so in STE 400-B the B is still "
             "compared, and so is a unit written as one word, such as STE200. An apartment, unit or lot on the record is compared, the word and its number, "
             "so both have to be typed too.")   # the one description as pages showed it until Dec 17, 2026, typed out, with the sentence of decision d79


def clauses(prose: str) -> list[str]:
    """The prose cut at the joints the groups cut it at: after "A company matches when", at ", and ", at the colon, the semicolons and each sentence's end."""
    body = prose.removeprefix("A company matches when ")
    parts = re.split(r", and (?=every)|: |; and |; |(?<=too)\. |(?<=nothing\.) |(?<=P G A\.) |(?<=STE200\.) ", body)
    return [part for part in parts if part]


def test_no_rule_sentence_was_lost_when_the_folds_became_bulleted_groups():
    # Andres asked on Dec 17, 2026 to keep every rule. Each clause of the one description, and the sentence about the city, must stand as a
    # bullet of its own inside the fold, on the address page and on the report of a company found there. It fails if a clause is dropped,
    # shortened, merged with another or left outside the fold, and the first line fails if the prose itself changed a word.
    assert wording.address_compared_text("8586", city_given=False) == OLD_PROSE + " You gave no city, so a match can be in any city."
    expected = clauses(OLD_PROSE)
    assert len(expected) == 9 and expected[0] == "its principal address on record begins with the house number 8586"   # the cut really cut
    for city, city_sentence in (("", "You gave no city, so a match can be in any city."), ("Orlando", "Its principal city on record also begins with the city you gave.")):
        app, _ = make(extract=lambda note, city=city: {**BY_ADDRESS, "city": city}, companies=at_palm_pkwy())
        browser = client_for(app)
        address = browser.post("/search", data={"note": "8586 palm pwwy"}).text
        report = browser.get(re.search(r'href="(/company/T26000000200\?from=[^"]+)"', address).group(1)).text
        for name, page in (("address page", address), ("report", report)):
            fold = page[page.index('<details class="fold"><summary>How we matched these</summary>'):]
            fold = fold[:fold.index("</details>")]
            bullets = [" ".join(item.split()) for item in re.findall(r"<li>([^<]*)</li>", fold.replace("&#39;", "'"))]
            for clause in expected + [city_sentence]:
                assert clause.rstrip(".") in [bullet.rstrip(".") for bullet in bullets], (name, city, clause)
            headings = re.findall(r'<h[23] class="group">([^<]+)</h[23]>', fold)
            assert headings == ["You typed", "A company matches when", "Ignored when comparing street names",
                                "Still compared, so type them if you have them", "Why this company matched"], (name, headings)   # in the order Andres approved


def test_the_one_fold_says_what_was_typed_how_the_list_is_ordered_and_why_each_company_is_on_it_in_a_line():
    # Andres, Dec 24, 2026: the matching sentences were too long and stood on the page three times. It fails if a rule comes back into the fold,
    # if rule S12's sentence is lost or shown when it does not apply, or if a company on the list has no reason.
    acme = {"business_name": "Acme Roofing", "city": "Jacksonville", "street": "", "is_specific": True}
    page = client_for(make(companies=five_out_of_level_order(), extract=lambda note: dict(acme))[0]).post("/search", data={"note": "acme roofing jacksonville"}).text
    fold = seen(page_fold(page))
    assert f'You typed the business name "Acme Roofing" and the city "Jacksonville". {S12_SENTENCE} The reasons below leave out "the", "and" and legal endings such as LLC, INC and COMPANY.' in fold
    said = why_of(page)
    assert len(said) == 5 and all(0 < len(why.split()) <= 20 for why in said.values()), said
    assert "✓" not in fold and "out of 100" not in fold and "ignoring capitals" not in fold
    assert '<a class="rules-link" href="/matching" target="_blank" rel="noopener">Read the matching rules' + CUE + "</a>" in page_fold(page)
    plain = client_for(make()[0]).post("/search", data={"note": NOTE}).text          # labels in order: no S12 sentence
    assert S12_SENTENCE not in plain
    assert why_of(plain) == {
        "INVENTED AIR CONDITIONING, LLC": "The name you typed, and its principal address is in Boynton Beach.",
        "INVENTED POOLS INC": "A similar name. Its principal address is in Jacksonville.",
        "INVENTED HOLDINGS TRUST": "A similar name. No principal city is on record.",
        "INVENTED ROOFING CORP": "A similar name. Its principal address is in Tampa.",
        "INVENTED GLASS LLC": "A similar name. Its principal address is in Orlando.",
    }
    no_city = client_for(make(extract=lambda note: {**FIELDS, "city": ""})[0]).post("/search", data={"note": NOTE}).text
    assert set(why_of(no_city).values()) == {"The name you typed.", "A similar name."}   # no place was typed, so no reason speaks of one


def test_the_page_of_matching_rules_opens_for_everyone_and_names_every_label():
    app, _ = make(public=True, local_only=False)
    page = client_for(app, signed_in=False, address="203.0.113.9").get("/matching")
    text = seen(page.text)
    assert page.status_code == 200 and "<h1>How Datum matches companies</h1>" in page.text
    for label in wording.MATCH_LABELS.values():
        assert label in text, label                                       # a label on a card that this page does not explain would be a word nobody defines
    assert f"within {NEAR_MILES} miles" in text                           # the number the page states is the one the code holds
    assert BANNED.findall(text) == [] and "http" not in text


def test_a_check_mark_stands_only_inside_a_fold_beside_a_typed_part_that_agrees_with_the_record():
    # docs/prompts/app_design.md bans a tick on a company or a report as a verdict. Andres approved this one on Dec 17, 2026, in the closed
    # "How we matched these" fold only, beside what was typed (question Q129). It fails if a check mark appears anywhere else on a page.
    for name, page in every_page(client_for(make()[0])).items():
        outside_folds = re.sub(r'<details class="fold">.*?</details>', "", page, flags=re.DOTALL)
        assert "✓" not in outside_folds, name
        marks = page.count("✓")
        assert marks == page.count('<span class="agree" aria-hidden="true">✓</span>'), name   # each one is the muted, silent mark of a matched list


def test_a_flag_from_the_companys_own_record_cites_it_with_the_form_that_opens_its_page():
    # Review round 2: an inactive company's flag and a new company's flag cite the company's own Sunbiz record. It fails if either goes back to a plain link.
    browser = client_for(make()[0])
    for number, title in ((fx.INACTIVE_COMPANY, "Inactive with the state"), (fx.NEW_COMPANY, "New company")):
        page = browser.get("/company/" + number).text
        card = page[page.index(f"<h3>{title}</h3>"):]
        card = card[:card.index("</article>")]
        assert f'<li class="source">Source: <button type="submit" class="as-link" form="sunbiz-{number}">' in card, (number, card)


def test_a_registration_number_in_the_registers_shape_links_to_the_registrations_own_page_on_a_card_and_in_its_fold():
    # Question Q79, answered Dec 18, 2026: a person may tap a link to a registration's own page. The number here is invented, in the
    # shape the state's register uses, with mixed digits so that a rule for zeros alone would fail. The address is typed out and never read from the app. Nothing requests it.
    # It fails if the link keeps the search page, if its words or its sentence still describe the search page, or if the card links twice.
    number = "G" + "00" + "999" + "123456"   # built from pieces and not written out: no file of the repo may hold a number of the real shape
    direct = f"https://dos.sunbiz.org/scripts/ficidet.exe?action=DETREG&amp;docnum={number}&amp;rdocnum={number}"
    companies = fx.load_companies()
    owner = next(c for c in companies if c.document_number == fx.NO_FLAG_COMPANY)
    registered = TradeName(document_number=owner.document_number, trade_name="SUNNY SUBS BARTRAM PARK", registration_number=number, status="active",
                           filed_date=date(2020, 1, 1), expiration_date=date(2029, 12, 31), source_url="https://dos.fl.gov/sunbiz/search/",
                           fetched_at=datetime(2026, 12, 3, 20, 41, 49, tzinfo=timezone.utc), fetched_at_is_approximate=False)
    fields = {"business_name": "Sunny Subs Bartram Park", "city": "", "street": "", "is_specific": True}
    app, _ = make(extract=lambda note: dict(fields), trade_names=[(owner, registered)], by_name=[c for c in companies if c is not owner])
    page = client_for(app).post("/search", data={"note": "sunny subs bartram park"}).text
    source = (f'<p class="source"><a href="{direct}" target="_blank" rel="noopener noreferrer">Trade name registration {number}' + CUE
              + '</a><span class="fetched">Fetched Dec 3, 2026</span></p>')
    card = next(card.split("</article>")[0] for card in page.split("<article>")[1:] if fx.NO_FLAG_COMPANY in card)
    assert source in card
    assert card.count("dos.sunbiz.org") == 1 and "dos.fl.gov" not in card   # one link, to the registration's page, and none to the search page beside it
    assert "search page" not in seen(card) and "https://" not in seen(card)   # nothing still describes the search page, and no address stands as text
    # The note about that link stands on the page of matching rules since Dec 24, 2026: the link is built, and Datum does not check the page.
    assert "When the link of a trade name registration opens the state's own page for it, Datum built that link from the registration's number and does not check what the page shows." in seen(client_for(app).get("/matching").text)
    # A number in any other shape keeps the state's search page and the sentence about it: the fixture's X number, as every other test here shows.
    other = replace(registered, registration_number="X26000900001")
    plain = client_for(make(extract=lambda note: dict(fields), trade_names=[(owner, other)], by_name=[c for c in companies if c is not owner])[0]).post(
        "/search", data={"note": "sunny subs bartram park"}).text
    assert "dos.sunbiz.org" not in plain and plain.count(trade_source_line("X26000900001")) == 1


def test_a_trade_name_that_is_only_close_is_called_similar_and_its_registration_is_still_a_source_of_the_card():
    companies = fx.load_companies()
    owner = next(c for c in companies if c.document_number == fx.NO_FLAG_COMPANY)
    registered = TradeName(document_number=owner.document_number, trade_name="SUNNY SUBS BARTRAM PARK", registration_number="X26000900001", status="active",
                           filed_date=date(2020, 1, 1), expiration_date=date(2029, 12, 31), source_url="https://dos.fl.gov/sunbiz/search/",
                           fetched_at=datetime(2026, 12, 3, 20, 41, 49, tzinfo=timezone.utc), fetched_at_is_approximate=False)
    fields = {"business_name": "Sunny Subs Bartram Parkway", "city": "", "street": "", "is_specific": True}   # a word the trade name lacks
    app, _ = make(extract=lambda note: dict(fields), trade_names=[(owner, registered)], by_name=[])   # the trade-name step alone brings a company back
    page = client_for(app).post("/search", data={"note": "sunny subs bartram parkway"}).text
    assert why_of(page) == {owner.entity_name: "Its trade name is similar."}
    assert page.count(trade_source_line("X26000900001")) == 1


def test_a_reason_from_a_third_record_keeps_its_own_source_beside_it():
    # A sentence of the company's own record or of its trade name's is covered by a source in view on the card. One that states another record,
    # a location's, is not, so its source stands beside it, on the card and in the fold. The card is built by hand, so each of the three is there.
    from jinja2 import Environment, FileSystemLoader                     # the app's own templates, rendered without the app
    from datum.models import Candidate, Fact, TradeNameFact
    fetched = datetime(2026, 12, 3, 20, 41, 49, tzinfo=timezone.utc)

    def fact(text, citation, url="https://example.test/record"):
        return Fact(text=text, source_url=url, citation=citation, fetched_at=fetched, fetched_at_is_approximate=False)

    own, trade, third = fact("An own line.", "company record 1"), fact("A trade line.", "registration 2"), fact("An invented line.", "third record 3", "https://example.test/third")
    candidate = Candidate(document_number="T26000000001", name=fact("INVENTED LLC", "company record 1"), place=None, level="Likely", evidence=(own,), reasons=(third,),
                          why=(own, trade, third), trade_name=TradeNameFact(**fact("INVENTED NAME", "registration 2").model_dump()), trade_source=fact("Trade name registration 2", "registration 2"))
    templates = Environment(loader=FileSystemLoader(Path(web.__file__).parent / "templates"), autoescape=True)
    context = {"w": wording, "sunbiz": "https://example.test/sunbiz", "candidate": candidate, "token": ""}
    cited = '<small>(Source: <a href="https://example.test/third" target="_blank" rel="noopener noreferrer">third record 3' + CUE + "</a> · fetched 2026-12-03)</small>"
    card = templates.get_template("_candidate.html").render(context)
    assert f'<p class="reason as-recorded">An invented line. {cited}</p>' in card
    each = '{% import "_links.html" as links with context %}{% for reason in candidate.why %}[{{ reason.text }}{{ links.other_source(reason, candidate) }}]{% endfor %}'
    assert templates.from_string(each).render(context) == f"[An own line.][A trade line.][An invented line. {cited}]"


def test_the_shortlist_fold_lists_what_was_typed_and_the_strong_companies_it_left_off_the_list():
    # Review round 2. "You typed" holds the street when one was read, and the fold names the companies counted below the list too.
    many = [replace(c, document_number=f"T2600000040{n}", entity_name="INVENTED AIR CONDITIONING LLC", name_key="INVENTED AIR CONDITIONING LLC", principal_city="BOYNTON BEACH")
            for n, c in enumerate([next(c for c in fx.load_companies() if c.document_number == fx.LIEN_COMPANY)] * 7)]
    page = client_for(make(companies=many, extract=lambda note: {**FIELDS, "street": "1 invented way"})[0]).post("/search", data={"note": NOTE}).text
    fold = page_fold(page)
    assert 'You typed the business name "Invented Air Conditioning", the city "Boynton Beach" and the street "1 invented way".' in seen(fold)
    assert "The name you typed. Its principal address is at the house number and street you typed, in Boynton Beach." in seen(fold)
    assert fold.count('<p class="matched-name">INVENTED AIR CONDITIONING LLC</p>') == 7   # five on the list and the two Strong ones left off it


@pytest.mark.parametrize("note", ["CFC1234567", "cgc 000001", "EC13000000", "license # RF0000001", "Florida license number: CCC0000001", "DBPR lic. no. RA-0000008"])
def test_a_license_number_alone_gets_a_link_to_the_states_license_search_and_spends_no_model_call(note):
    caps = capped(Clock())
    app, handed = make(caps=caps)
    answer = client_for(app).post("/search", data={"note": note})
    assert answer.status_code == 200 and handed == [] and caps.model_calls.used == 0 and note not in answer.text      # the page doesn't show back what was typed (rule W6)
    assert ("That looks like a license number. Datum searches by a business's name or its street address. "
            "DBPR, the state's licensing agency, has a search by license number. DBPR's license search page") in seen(answer.text)
    assert f'<a href="{web.DBPR_LICENSE_SEARCH}" target="_blank" rel="noopener noreferrer">' in answer.text and 'name="note"' in answer.text
    project = (Path(__file__).parents[1] / "pipeline" / "dbt_project.yml").read_text()
    assert f'dbpr_license_search_url: "{web.DBPR_LICENSE_SEARCH}"' in project           # the page a report's license lines link to


@pytest.mark.parametrize("note", ["FL 32202", "sr 200", "invented plumbing CFC1234567", "no 1 roofing", "a1a 123456", "L26000000001", "F08000000001", "904-555-0100", "ABC Supply 1234567"])
def test_a_note_that_is_not_a_license_number_alone_is_searched_as_before(note):
    # A state and a ZIP code, a road, a business with its license number, a phone number and Sunbiz's own document numbers.
    app, handed = make()
    client_for(app).post("/search", data={"note": note})
    assert handed == [note]


# --- The two spending caps of the public beta (src/datum/web/limits.py, Dec 17, 2026) ---------

class Clock:
    """A clock a test moves by hand, so the window passes without waiting."""
    def __init__(self):
        self.now, self.day = 1000.0, date(2026, 12, 17)


def capped(clock, searches=3, minutes=10, calls=1000, header=""):
    return limits.caps_from(limits.Settings(searches, minutes, calls, header), clock=lambda: clock.now, today=lambda: clock.day)


def test_a_visitor_over_the_search_limit_is_asked_to_try_later_and_no_model_call_is_made():
    # Fails if the limit is not checked, if it is checked after the extraction step, or if one address's count is shared with another.
    clock = Clock()
    app, handed = make(caps=capped(clock, searches=3))
    first, other = client_for(app), client_for(app, address="::1")
    assert [first.post("/search", data={"note": NOTE}).status_code for _ in range(3)] == [200, 200, 200]
    refused = first.post("/search", data={"note": NOTE})
    assert refused.status_code == 429 and "You can search again in about 10 minutes." in seen(refused.text)
    clock.now += 8 * 60 + 30
    assert "You can search again in about 2 minutes." in seen(first.post("/search", data={"note": NOTE}).text)   # 90 seconds are left: the page never names a shorter wait than the real one
    clock.now += 31
    assert "You can search again in about a minute." in seen(first.post("/search", data={"note": NOTE}).text)
    clock.now -= 9 * 60 + 1
    assert len(handed) == 3 and "INVENTED AIR CONDITIONING" not in refused.text   # no fourth call, and no company on the page
    assert other.post("/search", data={"note": NOTE}).status_code == 200          # another address still has its own allowance
    clock.now += 10 * 60                                                          # the window slides past the first three searches
    assert first.post("/search", data={"note": NOTE}).status_code == 200 and len(handed) == 5


def test_the_wait_counts_from_the_oldest_search_in_the_window():
    clock = Clock()
    browser = client_for(make(caps=capped(clock, searches=3))[0])
    for later in (0, 300, 240):                                           # searches at 0, 300 and 540 seconds
        clock.now += later
        assert browser.post("/search", data={"note": NOTE}).status_code == 200
    clock.now += 1                                                        # the first of them leaves the window 59 seconds from here
    assert "You can search again in about a minute." in seen(browser.post("/search", data={"note": NOTE}).text)


def test_an_empty_note_counts_toward_the_visitors_limit_but_spends_no_model_call():
    clock = Clock()
    app, handed = make(caps=capped(clock, searches=2, calls=1))
    browser = client_for(app)
    assert [browser.post("/search", data={"note": " "}).status_code for _ in range(2)] == [200, 200]
    assert browser.post("/search", data={"note": NOTE}).status_code == 429 and handed == []   # the third search is over the limit
    clock.now += 600
    assert browser.post("/search", data={"note": NOTE}).status_code == 200 and handed == [NOTE]   # the one model call of the day was still there


def test_the_daily_model_call_cap_stops_every_visitor_until_the_next_utc_day():
    # Fails if a call is made past the cap, if the cap is per visitor, or if it never resets.
    clock = Clock()
    app, handed = make(caps=capped(clock, searches=100, calls=2), local_only=False)   # visitors from other machines, as on a host
    assert [client_for(app, address=f"10.0.0.{n}").post("/search", data={"note": NOTE}).status_code for n in (1, 2)] == [200, 200]
    for n in (1, 3):
        refused = client_for(app, address=f"10.0.0.{n}").post("/search", data={"note": NOTE})
        assert refused.status_code == 429 and site_text.LIMIT_TODAY in seen(refused.text)
    assert len(handed) == 2
    clock.day = date(2026, 12, 18)
    assert client_for(app, address="10.0.0.3").post("/search", data={"note": NOTE}).status_code == 200 and len(handed) == 3


def test_a_failed_extraction_still_spends_its_call():
    # The call was made and billed even though its reply was unusable, so it counts.
    def broken(note):
        raise ValueError("the API is down")
    app, handed = make(extract=broken, caps=capped(Clock(), searches=100, calls=1))
    browser = client_for(app)
    assert browser.post("/search", data={"note": NOTE}).status_code == 503
    assert browser.post("/search", data={"note": NOTE}).status_code == 429 and len(handed) == 1


def test_behind_a_proxy_the_named_header_tells_visitors_apart():
    # On a host every request comes from its proxy. Without the header every visitor would share one count.
    app, _ = make(caps=capped(Clock(), searches=1, header="X-Real-IP"), local_only=False)
    browser = client_for(app, address="10.9.9.9")                         # the proxy's own address, the same for everyone
    assert browser.post("/search", data={"note": NOTE}, headers={"X-Real-IP": "203.0.113.7"}).status_code == 200
    assert browser.post("/search", data={"note": NOTE}, headers={"X-Real-IP": "203.0.113.7"}).status_code == 429
    assert browser.post("/search", data={"note": NOTE}, headers={"X-Real-IP": "203.0.113.8"}).status_code == 200
    assert limits.visitor_address("10.9.9.9", {"X-Real-IP": "203.0.113.7, 198.51.100.4"}, "X-Real-IP") == "198.51.100.4"   # the proxy's entry is the last
    assert limits.visitor_address("10.9.9.9", {}, "X-Real-IP") == "10.9.9.9"   # a request without the header is counted by where it came from
    for made_up in ("x" * 5000, "not-an-address", "203.0.113.7.9", "", "fe80::1%" + "x" * 5000, "fe80::1%eth0"):  # a value that is not an address gives no fresh count
        assert limits.visitor_address("10.9.9.9", {"X-Real-IP": made_up}, "X-Real-IP") == "10.9.9.9"
    two_lines = Headers(raw=[(b"x-real-ip", b"198.51.100.66"), (b"x-real-ip", b"203.0.113.7")])   # the visitor's line, then the proxy's
    assert limits.visitor_address("10.9.9.9", two_lines, "X-Real-IP") == "203.0.113.7"
    assert limits.visitor_address("10.9.9.9", {"X-Real-IP": "::ffff:203.0.113.7"}, "X-Real-IP") == "203.0.113.7"
    one_block = {limits.visitor_address("10.9.9.9", {"X-Real-IP": f"2001:db8:1:2::{n}"}, "X-Real-IP") for n in (1, 2, "abcd")}
    assert one_block == {"2001:db8:1:2::/64"}                             # one /64 block is one visitor


def test_with_no_header_setting_a_visitor_sent_header_changes_nothing():
    # Fails if the header is believed when no setting asked for it: then each made-up value would be a fresh count.
    app, handed = make(caps=capped(Clock(), searches=1), local_only=False)
    browser = client_for(app, address="10.9.9.9")
    assert browser.post("/search", data={"note": NOTE}, headers={"X-Real-IP": "203.0.113.7"}).status_code == 200
    assert browser.post("/search", data={"note": NOTE}, headers={"X-Real-IP": "203.0.113.8"}).status_code == 429
    assert limits.visitor_address("10.9.9.9", {"X-Real-IP": "203.0.113.7", "": "203.0.113.9"}, "") == "10.9.9.9"
    assert len(handed) == 1


def test_the_real_start_in_public_mode_opens_every_page_and_keeps_the_caps(monkeypatch):
    # Fails if create_app_from_environment drops public= or caps= on its way to create_app (decision d37).
    import sys
    import types

    import anthropic

    def refuses(client, note):
        raise RuntimeError("no model in tests")

    # A stand-in for datum.extract, so the test never imports the real one, which reads the local secrets file.
    monkeypatch.setitem(sys.modules, "datum.extract_two", types.SimpleNamespace(extract_note=refuses))
    monkeypatch.setattr(anthropic, "Anthropic", lambda **options: object())
    monkeypatch.delenv("APP_ACCESS_CODE", raising=False)
    for name, value in (("APP_PUBLIC", "yes"), ("APP_ALLOW_OTHER_MACHINES", "yes"), ("APP_SEARCHES_PER_VISITOR", "1")):
        monkeypatch.setenv(name, value)
    visitor = client_for(web.create_app_from_environment(), signed_in=False, address="203.0.113.5")
    home = visitor.get("/")
    assert home.status_code == 200 and "www-authenticate" not in home.headers
    visitor.post("/search", data={"note": NOTE})
    refused = visitor.post("/search", data={"note": NOTE})
    assert refused.status_code == 429 and "You can search again in about 10 minutes." in seen(refused.text)
    monkeypatch.setenv("APP_PUBLIC", "Yes")                               # anything but exactly "yes" keeps the code, and there is none
    with pytest.raises(RuntimeError, match="will not start"):
        web.create_app_from_environment()


def test_the_real_start_hands_its_cap_settings_to_the_app(monkeypatch):
    # Fails if create_app_from_environment builds its caps but does not hand them to the app.
    import sys
    import types

    import anthropic

    def refuses(client, note):
        raise RuntimeError("no model in tests")

    # A stand-in for datum.extract, so the test never imports the real one, which reads the local secrets file.
    monkeypatch.setitem(sys.modules, "datum.extract_two", types.SimpleNamespace(extract_note=refuses))
    monkeypatch.setattr(anthropic, "Anthropic", lambda **options: object())
    for name, value in (("APP_ACCESS_CODE", CODE), ("APP_SEARCHES_PER_VISITOR", "5"), ("APP_MODEL_CALLS_PER_DAY", "1")):
        monkeypatch.setenv(name, value)
    browser = client_for(web.create_app_from_environment())
    browser.post("/search", data={"note": NOTE})                          # spends the day's one call, and fails as the stand-in does
    refused = browser.post("/search", data={"note": NOTE})
    assert refused.status_code == 429 and site_text.LIMIT_TODAY in refused.text
    monkeypatch.setenv("APP_SEARCHES_PER_VISITOR", "0")
    with pytest.raises(RuntimeError, match="APP_SEARCHES_PER_VISITOR is not a whole number above zero"):
        web.create_app_from_environment()


def test_the_cap_settings_default_to_20_in_10_minutes_and_2000_a_day_and_a_bad_value_stops_the_start():
    assert limits.settings_from_environment({}) == limits.Settings(20, 10, 2000, "")
    assert limits.settings_from_environment({"APP_SEARCHES_PER_VISITOR": "5", "APP_SEARCH_WINDOW_MINUTES": " 1 ",
                                             "APP_MODEL_CALLS_PER_DAY": "300", "APP_CLIENT_IP_HEADER": "X-Real-IP"}) == limits.Settings(5, 1, 300, "X-Real-IP")
    for bad in ("0", "-1", "ten", "2.5", "²"):                             # a typing mistake must not turn a cap off
        for name in ("APP_SEARCHES_PER_VISITOR", "APP_SEARCH_WINDOW_MINUTES", "APP_MODEL_CALLS_PER_DAY"):
            with pytest.raises(RuntimeError, match=f"{name} is not a whole number above zero"):
                limits.settings_from_environment({name: bad})


def test_the_visitor_store_forgets_quiet_addresses_and_stays_bounded():
    clock = Clock()
    store = limits.SearchesPerVisitor(limit=1, seconds=60, clock=lambda: clock.now, most=3)
    assert all(store.allow(f"10.0.0.{n}") for n in range(5)) and list(store.times) == ["10.0.0.2", "10.0.0.3", "10.0.0.4"]
    clock.now += 60
    assert store.allow("10.0.0.9") and list(store.times) == ["10.0.0.9"]  # the three quiet addresses are gone


# --- The time one search may hold the database (src/datum/web/limits.py, Dec 24, 2026) ---------

class StoppedByPostgres(Exception):
    """What psycopg raises when Postgres stops a question: the driver puts Postgres's code in `sqlstate`."""
    sqlstate = "57014"


class SlowConnection:
    """A stand-in for a Postgres connection on which every question takes `takes` seconds of a test's clock."""

    def __init__(self, clock, takes=0.0, error=None):
        self.clock, self.takes, self.error = clock, takes, error
        self.sent = []                      # everything sent, in order: a time limit as a number of milliseconds, another setting by name, a question as its SQL

    def __enter__(self):
        return self

    def __exit__(self, *error):
        return False

    def execute(self, sql, values=None):
        if "set_config" in sql:             # the settings a backend makes when it opens are answered at once
            self.sent.append(int(values[0]) if "statement_timeout" in sql else "a setting")
            return None
        self.sent.append(sql)
        self.clock.now += self.takes
        if self.error:
            raise self.error
        return "the rows"

    def transaction(self):
        return "a savepoint"

    def rollback(self):
        raise ConnectionError("not kept for another search, so that every test counts its own questions")

    def close(self):
        pass


def test_every_question_of_a_search_gets_only_the_time_the_ones_before_it_left():
    # Fails if each question gets the full time again: a search of many slow questions would then have no limit at all.
    clock = Clock()
    conn = SlowConnection(clock, takes=8)
    limited = limits.TimeLimited(conn, seconds=20, clock=lambda: clock.now)
    assert [limited.execute(f"question {n}") for n in (1, 2, 3)] == ["the rows"] * 3
    with pytest.raises(limits.SearchTookTooLong):
        limited.execute("question 4")
    assert conn.sent == [20_000, "question 1", 12_000, "question 2", 4_000, "question 3"]   # each limit before its question, and none of 0, which Postgres reads as "no limit"
    assert limited.transaction() == "a savepoint"                         # whatever else a backend asks of its connection still answers


def test_a_step_the_search_can_do_without_stops_before_the_search_does():
    # Fails if a slow last step can take the time that the steps behind it need, or can run past the search's own end.
    clock = Clock()
    conn = SlowConnection(clock, takes=5)
    limited = limits.TimeLimited(conn, seconds=20, clock=lambda: clock.now)
    limited.execute("the search")
    limited.stopping_after(12).execute("the last step")
    limited.stopping_after(30).execute("another")
    assert [one for one in conn.sent if isinstance(one, int)] == [20_000, 7_000, 10_000]      # counted from the start of the search
    clock.now += 1
    with pytest.raises(limits.SearchTookTooLong):
        limited.stopping_after(12).execute("too late")


def always(conn):
    """Stands in for psycopg.connect: everybody gets this one connection."""
    return lambda dsn, **settings: conn


def test_the_real_start_gives_the_last_step_less_time_than_the_search(monkeypatch):
    # Fails if the step gets the whole search's time: a slow one would then leave nothing for the steps behind it, and the page would fail.
    import sys
    import types

    import anthropic
    import psycopg

    from datum.last_step import LAST_STEP_SECONDS

    monkeypatch.setitem(sys.modules, "datum.extract_two", types.SimpleNamespace(extract_note=None))
    monkeypatch.setattr(anthropic, "Anthropic", lambda **options: object())
    asked_for = []
    monkeypatch.setattr(psycopg, "connect", lambda dsn, **settings: asked_for.append(settings) or types.SimpleNamespace(execute=lambda *question: None, rollback=lambda: None))
    monkeypatch.setattr(web, "create_app", lambda code, extract, open_backends, **settings: open_backends)
    with web.create_app_from_environment()() as (search_backend, *_):
        # Fails if a database that is gone without a word can hold a page for minutes, or if a plan is kept from one name to the next.
        assert asked_for == [{"prepare_threshold": None, "connect_timeout": 5, "tcp_user_timeout": 5000}]
        whole, step = search_backend.conn, search_backend.name_lookup.conn
        assert step.conn is whole.conn and step.ends == whole.began + LAST_STEP_SECONDS < whole.ends


def test_less_than_a_millisecond_left_is_no_time_left():
    # Fails if the rest is rounded to 0 and sent, which would switch the limit off.
    clock = Clock()
    conn = SlowConnection(clock, takes=19.9995)
    limited = limits.TimeLimited(conn, seconds=20, clock=lambda: clock.now)
    limited.execute("question 1")
    with pytest.raises(limits.SearchTookTooLong):
        limited.execute("question 2")
    assert conn.sent == [20_000, "question 1"]


def test_only_a_question_that_postgres_stopped_counts_as_too_long():
    clock = Clock()
    with pytest.raises(limits.SearchTookTooLong):
        limits.TimeLimited(SlowConnection(clock, error=StoppedByPostgres()), clock=lambda: clock.now).execute("a slow question")
    with pytest.raises(ConnectionError):                                  # any other failure keeps its own name, which is what the log gets
        limits.TimeLimited(SlowConnection(clock, error=ConnectionError()), clock=lambda: clock.now).execute("a question")


def test_the_real_app_stops_a_search_that_takes_too_long_and_limits_the_report_page_too(monkeypatch, caplog):
    # Fails if create_app_from_environment hands the backends a connection without the limit, or if the page says "unavailable".
    import sys
    import types

    import anthropic
    import psycopg

    from datum.web import ahead

    conn = SlowConnection(Clock(), error=StoppedByPostgres(PRIVATE[0]))
    monkeypatch.setattr(psycopg, "connect", always(conn))
    monkeypatch.setattr(ahead, "questions_ahead", lambda read: [])         # the search's own questions are counted here. tests/test_ahead.py has the helpers' ones
    monkeypatch.setitem(sys.modules, "datum.extract_two", types.SimpleNamespace(extract_note=lambda client, note: dict(FIELDS)))
    monkeypatch.setattr(anthropic, "Anthropic", lambda **options: object())
    monkeypatch.setenv("APP_ACCESS_CODE", CODE)
    one_allowance, made = limits.TimeLimited, []
    monkeypatch.setattr(limits, "TimeLimited", lambda conn: made.append("one") or one_allowance(conn))
    browser = client_for(web.create_app_from_environment())
    answer = browser.post("/search", data={"note": NOTE})
    assert made == ["one"]                                                # both backends share it. With one each, a search would have twice the time

    def questions():
        """What was asked, once it is certain that a limit went out before each thing sent."""
        before, sent = conn.sent[0::2], conn.sent[1::2]
        assert len(before) == len(sent) and all(isinstance(limit, int) and 0 < limit <= 20_000 for limit in before)
        return [sql for sql in sent if sql != "a setting"]

    assert len(questions()) == 1                                          # the search ended with the first question that was stopped
    assert answer.status_code == 503 and "/company/" not in answer.text
    assert ("That search took too long, so Datum stopped it and no company is shown. "
            "Type the business's full name, or try again in a few minutes.") in seen(answer.text)
    assert "SearchTookTooLong" in caplog.text and PRIVATE[0] not in caplog.text
    conn.sent.clear()
    report = browser.get(f"/company/{fx.LIEN_COMPANY}")
    assert report.status_code == 503 and len(questions()) == 1            # the report's own question had a limit before it too


# --- The terms of use and the privacy page (Dec 17, 2026) -------------------------------------

def test_the_terms_say_what_andres_asked_for_with_beta_at_the_top(browser):
    # Fails if a required statement is dropped or reworded, or if "Beta" is not the first thing on the page.
    answer = browser.get("/terms")
    text = seen(answer.text)
    assert answer.status_code == 200 and "New search Beta Terms of use Datum is in beta." in text   # "Beta" is the first word of the page's own content
    for sentence in ("When you use Datum By searching, you agree to these terms. Datum repeats public records, and those can hold mistakes. "
                     "You check the official record before you decide anything, and you don't hold Datum responsible for a mistake in it.",
                     "Datum shows public business records published by the State of Florida and its counties, each with a link to its official source.",
                     "The kind of business comes mostly from a code in a public record, which Datum puts into everyday words. The code can be wrong or out of date.",
                     "If something about your business is wrong Write to the address below and we will check it.",
                     "What Datum shows is information, not legal, financial or business advice.",
                     "What Datum shows is not a consumer report. Datum looks up businesses, never a person.",
                     "A record may be missing, incomplete or out of date",
                     "Before you rely on anything Datum shows, check it on the official record, using the link beside it.",
                     "Questions go to hello@datumriskservices.com"):
        assert sentence in text, sentence


def test_the_privacy_page_names_every_thing_the_app_keeps_and_for_how_long(browser):
    text = seen(browser.get("/privacy").text)
    assert text.index("Beta Privacy") < text.index("What you type")
    for sentence in ("sent to Anthropic's Claude API", "A ZIP code is read by Datum's own code.",
                     "The business name, city, ZIP code, street and unit read from your search are kept in the app's memory", "If that request fails, it is sent again, at most twice more.",
                     "Datum does not save what you typed, does not write it to a log and does not show it back on a page.",
                     "at most the 200 most recent lists are kept", "Lists older than an hour are dropped the next time anyone gets a list of companies, goes back to one or opens a location or a report from one",
                     "The page with your list is kept with them, so that your browser's Back button can show it again.", "Anyone you give that address to can open the list until it is dropped.",
                     "Once 10 minutes have passed since your last search, they are dropped the next time anyone searches", "The app sets no cookies"):
        assert sentence in text, sentence
    # The numbers the page states are the ones the code holds.
    assert web.Picks().keep == 200 and web.Picks().seconds == 3600
    assert limits.DEFAULT_SEARCH_WINDOW_MINUTES == 10
    import anthropic
    assert anthropic.DEFAULT_MAX_RETRIES == 2                             # the library's default; create_app_from_environment passes no max_retries


def test_the_end_of_every_page_links_to_the_terms_and_the_privacy_page(browser):
    for path in ("/", "/terms", "/privacy", "/no-such-page", "/company/" + fx.LIEN_COMPANY):
        page = browser.get(path).text
        assert '<a href="/terms">Terms</a> <a href="/privacy">Privacy</a></p>' in page, path
    assert client_for(make(local_only=False)[0], signed_in=False, address="203.0.113.9").get("/terms").status_code == 401   # still behind the code while the app is private


def test_the_terms_and_privacy_words_hold_no_banned_word_and_no_address_outside_the_app():
    texts = [site_text.TERMS_INTRO, site_text.PRIVACY_INTRO] + [part for heading, paragraphs in site_text.TERMS_SECTIONS + site_text.PRIVACY_SECTIONS
                                                                for part in (heading, *paragraphs)]
    assert len(texts) == 33                                               # two introductions, a heading and a paragraph for each of 15 sections, and a second paragraph about a list of companies
    for text in texts:
        assert not BANNED.findall(text) and "http" not in text, text


# --- Public mode, the public beta (decision d37, Dec 17, 2026) --------------------------------

def test_a_public_app_asks_no_visitor_for_the_code():
    # Fails if public mode leaves any page behind the code.
    app, handed = make(public=True, local_only=False)
    visitor = client_for(app, signed_in=False, address="203.0.113.9")
    for method, path in (("GET", "/"), ("POST", "/search"), ("GET", "/company/" + fx.LIEN_COMPANY), ("GET", "/robots.txt"), ("GET", "/healthz")):
        answer = visitor.request(method, path, data={"note": NOTE} if method == "POST" else None)
        assert answer.status_code == 200 and "www-authenticate" not in answer.headers, (method, path)
    assert handed == [NOTE]


LISTED = {"/": "https://datumriskservices.com/", "/terms": "https://datumriskservices.com/terms", "/privacy": "https://datumriskservices.com/privacy"}
# The three pages a search engine may list (question Q92), each with its one address. Typed out, not read from the app.
KEPT_OUT = '<meta name="robots" content="noindex, nofollow">'


def test_a_public_app_lets_search_engines_list_its_three_pages_that_show_no_companys_record():
    # Fails if one of the three still says noindex, in the header or in the meta tag: either one alone keeps a page out of a list.
    visitor = client_for(make(public=True, local_only=False)[0], signed_in=False, address="203.0.113.9")
    for path, address in LISTED.items():
        for asked in (path, path + "?utm_source=an-email", "https://app.datumriskservices.com" + path, "https://another-host.example" + path):
            answer = visitor.get(asked)
            assert answer.status_code == 200 and "x-robots-tag" not in answer.headers and 'name="robots"' not in answer.text, asked
            assert re.findall(r'<link rel="canonical" href="([^"]*)">', answer.text) == [address], asked   # the same address whatever host or query was asked for


@pytest.mark.parametrize("method, path", [(method, path) for method, path in EVERY_ADDRESS if not (method == "GET" and path in LISTED)]
                         + [("GET", "/company/" + fx.LIEN_COMPANY), ("GET", "/company/" + fx.LIEN_COMPANY + "?from=a-token"), ("GET", "/healthz"),
                            ("HEAD", "/"), ("POST", "/"), ("GET", "/terms/"), ("GET", "//terms"), ("GET", "/TERMS"), ("GET", "/terms%0A"), ("GET", "/privacy/extra")])
def test_a_public_app_keeps_every_other_address_out_of_a_search_engines_list(method, path):
    # Fails if a shortlist, a report, an error or any other spelling of the three pages loses its noindex, which is how a company's record would be listed.
    visitor = client_for(make(public=True, local_only=False)[0], signed_in=False, address="203.0.113.9")
    answer = visitor.request(method, "http://testserver" + path, data={"note": NOTE} if method == "POST" else None, follow_redirects=method == "POST")   # a GET of /search only points at the home page, which may be listed. With the host written out, "//terms" stays a path
    assert answer.headers["x-robots-tag"] == "noindex, nofollow" and 'rel="canonical"' not in answer.text
    assert KEPT_OUT in answer.text or not answer.text.startswith("<!doctype html>")   # every page that is sent. An answer to HEAD has no body
    if (method, path) in (("POST", "/search"), ("GET", "/company/" + fx.LIEN_COMPANY)):   # a real shortlist and a real report, so the check is about what matters most
        assert answer.status_code == 200 and " | Datum</title>" in answer.text and "INVENTED AIR" in answer.text


def test_an_error_in_place_of_a_listed_page_still_says_noindex(monkeypatch):
    monkeypatch.delattr(site_text, "TERMS_SECTIONS")                      # the terms page can no longer be built
    answer = client_for(make(public=True, local_only=False)[0], signed_in=False, address="203.0.113.9").get("/terms")
    assert (answer.status_code, answer.text) == (500, "") and answer.headers["x-robots-tag"] == "noindex, nofollow"


def test_a_public_apps_robots_file_lets_a_crawler_in_to_read_noindex_and_a_private_apps_does_not():
    # Question Q103: a crawler that the file keeps out never reads "noindex", and it can still list the bare address of a report it found a link to.
    for public, text, may_read in ((True, "User-agent: *\nAllow: /\n", True), (False, "User-agent: *\nDisallow: /\n", False)):
        answer = client_for(make(public=public, local_only=False)[0], signed_in=False, address="203.0.113.9").get("/robots.txt")
        assert (answer.status_code, answer.text) == (200, text)
        rules = RobotFileParser()
        rules.parse(answer.text.splitlines())                             # read the way a crawler reads it
        for path in (*LISTED, "/search", "/company/" + fx.LIEN_COMPANY):
            assert rules.can_fetch("Googlebot", "https://datumriskservices.com" + path) is may_read, (public, path)


def test_a_private_app_lets_none_of_its_pages_be_listed(browser):
    hosted = client_for(make(local_only=False)[0], address="203.0.113.9")
    for visitor in (browser, hosted):
        for path in LISTED:
            answer = visitor.get(path)
            assert answer.status_code == 200 and KEPT_OUT in answer.text and 'rel="canonical"' not in answer.text, path
            assert answer.headers["x-robots-tag"] == "noindex, nofollow", path


def test_a_search_result_and_a_shared_link_show_the_words_of_the_old_public_page(browser):
    # Typed out from the head of the static page that search engines listed until the app took its place on Dec 23, 2026, so that the result reads the same.
    home = browser.get("/").text
    assert "<title>Datum | Public-records checks for trade contractors</title>" in home
    assert ('<meta name="description" content="Datum checks public records on commercial clients so small trade and construction contractors can see '
            'what is on file about a client before committing labor and materials.">') in home
    assert re.findall(r'<meta property="og:([a-z]+)" content="([^"]*)">', home) == [
        ("type", "website"), ("url", "https://datumriskservices.com/"), ("title", "Datum"),
        ("description", "Public-records checks on commercial clients, built for small trade and construction contractors.")]
    assert "<title>Terms of use | Datum</title>" in browser.get("/terms").text and "<title>Privacy | Datum</title>" in browser.get("/privacy").text


def test_a_tab_says_which_page_it_holds(browser):
    # Decided by Andres on Dec 24, 2026. A report's tab carries the company's name, so three open reports can be told apart. A list's tab
    # says only what the page asks: neither what was typed nor a company's name.
    def title(answer):
        return re.search(r"<title>(.*?)</title>", answer.text).group(1)
    listed = browser.post("/search", data={"note": NOTE})
    assert title(listed) == ("Is this the company you mean? | Datum" if wording.ONE_COMPANY_HEADING in listed.text else "Which company do you mean? | Datum")
    report = browser.get("/company/" + fx.LIEN_COMPANY)
    assert title(report) == re.search(r'<h1 class="company">(.*?)</h1>', report.text).group(1) + " | Datum" and "INVENTED AIR" in title(report)
    assert title(browser.post("/search", data={"note": " "})) == "Check a company | Datum"
    at_address = client_for(make(extract=lambda note: {"business_name": "", "city": "", "street": "1 Invented Way", "is_specific": False})[0]).post("/search", data={"note": NOTE})
    assert title(at_address).endswith(" | Datum") and "INVENTED" not in title(at_address)


def test_a_public_app_is_built_without_a_code_and_still_refuses_other_machines_unless_told():
    app, _ = make(public=True)                                            # local_only stays True: APP_ALLOW_OTHER_MACHINES is a separate switch
    assert client_for(app, signed_in=False, address="203.0.113.9").get("/").status_code == 403
    assert client_for(app, signed_in=False).get("/").status_code == 200
    built = create_app("", lambda note: dict(FIELDS), lambda: None, public=True)   # no code at all, which a private app refuses
    assert client_for(built, signed_in=False).get("/healthz").status_code == 200


def test_only_the_exact_word_yes_makes_the_app_public():
    assert web.public_mode("yes")
    for setting in (None, "", "Yes", "YES", "true", "1", " yes", "yes ", "on"):
        assert not web.public_mode(setting), setting


# --- The license line (leg K1) --------------------------------------------------------------
DBPR_SEARCH = "https://www.myfloridalicense.com/portalsearches/VerifyLicensee"   # typed out, not read from the app


def a_license(number: str, kind: str | None = "Certified Roofing Contractor", status: str = "current, active", expires: date | None = date(2027, 8, 31)) -> LicenseRow:
    """An invented license row as the mart holds one: no name in it."""
    return LicenseRow(number, number[:-7], kind, status, expires, DBPR_SEARCH, f"Florida DBPR license {number}", datetime(2026, 11, 12, 6, 49, 42, tzinfo=timezone.utc), True)


def test_a_shortlist_card_says_its_companys_license_once_with_dbprs_search_page_and_a_card_without_one_says_nothing():
    base = next(company for company in fx.load_companies() if company.document_number == fx.NO_FLAG_COMPANY)
    one = replace(base, document_number="T26000000910", entity_name="INVENTED AIR CONDITIONING ONE LLC", name_key="INVENTED AIR CONDITIONING ONE")
    three = replace(base, document_number="T26000000911", entity_name="INVENTED AIR CONDITIONING TWO LLC", name_key="INVENTED AIR CONDITIONING TWO")
    none = replace(base, document_number="T26000000912", entity_name="INVENTED AIR CONDITIONING SIX LLC", name_key="INVENTED AIR CONDITIONING SIX")
    hidden = replace(base, document_number="T26000000913", entity_name="INVENTED AIR CONDITIONING TEN LLC", name_key="INVENTED AIR CONDITIONING TEN")
    lapsed = replace(base, document_number="T26000000914", entity_name="INVENTED AIR CONDITIONING NINE LLC", name_key="INVENTED AIR CONDITIONING NINE")
    licenses = {"T26000000910": [a_license("CCC0000001")],
                "T26000000914": [a_license("CCC0000007", expires=date(2026, 11, 23)), a_license("CCC0000008", expires=None)],   # the page is built on 2026-11-24
                "T26000000911": [a_license("RA0000003", None), a_license("CGC0000002", "Certified General <b>Contractor</b>"), a_license("CAC0000004", "Certified Air Conditioning Contractor")],
                "T26000000913": [a_license("CCC0000009", status="current, probation")]}
    app, _ = make(companies=[one, three, none, hidden, lapsed], report_trade_names={"licenses": licenses})
    page = client_for(app).post("/search", data={"note": NOTE}).text
    cards = {re.search(r"document number (\S+?)<", card).group(1): card for card in re.findall(r"<article>.*?</article>", page, flags=re.DOTALL)}
    assert len(cards) == 5
    link = record_link(DBPR_SEARCH, "DBPR&#39;s license search page")
    assert ('<p class="license"><strong>Licensed as:</strong> <span class="as-recorded">certified roofing contractor (DBPR license CCC0000001, current, active, expiration date 2027-08-31)</span>'
            ' <small>(Each license here names this company and is held by a person.)</small></p>') in cards["T26000000910"]
    behind_the_tap = cards["T26000000910"].split('<details class="fold more-sources"><summary>1 more source</summary>')[1]
    assert f'<p class="source"><span class="which-record">Florida DBPR license CCC0000001</span> {link}<span class="fetched">Fetched about Nov 12, 2026</span></p>' in behind_the_tap
    # Three licenses: the first by number, how many more, one link. The kind is DBPR's words in lower case, escaped, never markup.
    assert ('<span class="as-recorded">certified air conditioning contractor (DBPR license CAC0000004, current, active, expiration date 2027-08-31)</span> and 2 more licenses <small>'
            in cards["T26000000911"])
    assert "CGC0000002" not in cards["T26000000911"] and "RA0000003" not in cards["T26000000911"] and "<b>" not in page
    for number in ("T26000000910", "T26000000911"):
        card = cards[number]
        assert card.count("Licensed as:") == 1 and card.count(DBPR_SEARCH) == 1
        assert card.index('<p class="tags">') < card.index('<p class="license">') < card.index('<div class="card-sources">') < card.index(f"document number {number}") < card.index('<details class="fold more-sources">') < card.index(DBPR_SEARCH)   # the company's own record in view, the license's behind one tap (Dec 24, 2026)
    # No license in the data, only one whose status a page may not print, or only ones past their date or with none:
    # no line, and no sentence about licenses at all.
    for number in ("T26000000912", "T26000000913", "T26000000914"):
        assert "Licensed" not in cards[number] and "license" not in seen(cards[number]).lower() and DBPR_SEARCH not in cards[number]
    assert "probation" not in page and BANNED.findall(seen(page)) == []
    # The line changes no level and no order: the same search without licenses gives the same cards but for the line.
    plain = client_for(make(companies=[one, three, none, hidden, lapsed])[0]).post("/search", data={"note": NOTE}).text
    assert "Licensed" not in plain
    without = re.sub(r'<p class="license">.*?</p>\n|<details class="fold more-sources">.*?</details>\n', "", re.sub(r"from=[^\"]+", "from=", page), flags=re.DOTALL).replace(">Sources<", ">Source<")
    assert without == re.sub(r"from=[^\"]+", "from=", plain)


def test_the_companies_under_a_shortlist_get_no_license_line_and_none_is_read_for_them():
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    seven = [replace(base, document_number=f"T2600000010{n}", entity_name=f"INVENTED AIR {suffix}", name_key=f"INVENTED AIR {suffix}")
             for n, suffix in enumerate(("LLC", "INC", "CORP", "CO", "LTD", "LP", "PA"), start=1)]
    asked = []

    class Counting(FakeReportBackend):
        def licenses(self, document_number, on):
            asked.append((document_number, on))
            return super().licenses(document_number, on)

    backend = Counting(seven, [], fx.load_sources(), licenses={company.document_number: [a_license("CCC0000001")] for company in seven})

    @contextmanager
    def open_backends():
        yield FakeBackend(seven), backend, FakePlaces()

    app = create_app(CODE, lambda note: {"business_name": "Invented Air", "city": "", "street": "", "is_specific": True}, open_backends, today=lambda: fx.BUILT_ON)
    page = client_for(app).post("/search", data={"note": "invented air"}).text
    cards = re.findall(r"<article>.*?</article>", page, flags=re.DOTALL)
    listed, under = [card for card in cards if 'href="/company/' in card], [card for card in cards if 'href="/company/' not in card]
    assert len(listed) == 5 and len(under) == 2
    assert all(card.count("Licensed as:") == 1 for card in listed) and all("Licensed" not in card for card in under)
    assert len(asked) == 5 and len(set(asked)) == 5 and {on for _, on in asked} == {fx.BUILT_ON}   # one read for each company on the list, for the day the page is built, and none for the two under it


def test_a_license_read_that_fails_costs_a_shortlist_its_license_lines_and_nothing_else(caplog):
    # A table with an older layout, or one the app's role may not read: the search worked, so the list is shown, without the line.
    class Failing(FakeReportBackend):
        def licenses(self, document_number, on):
            raise RuntimeError("relation company_licenses: permission denied for INVENTED AIR CONDITIONING, LLC")

    companies = fx.load_companies()

    @contextmanager
    def open_backends():
        yield FakeBackend(companies), Failing(companies, fx.load_flags(), fx.load_sources()), FakePlaces()

    app = create_app(CODE, lambda note: dict(FIELDS), open_backends, today=lambda: fx.BUILT_ON)
    with caplog.at_level(logging.WARNING):
        answer = client_for(app).post("/search", data={"note": NOTE})
    plain = client_for(make()[0]).post("/search", data={"note": NOTE})
    assert answer.status_code == 200 and "Licensed" not in answer.text
    assert re.sub(r"from=[^\"]+", "from=", answer.text) == re.sub(r"from=[^\"]+", "from=", plain.text)   # the page a search with no license table gives
    assert [(record.levelname, record.getMessage()) for record in caplog.records] == [("WARNING", "the license read failed: RuntimeError")]
    assert "permission denied" not in caplog.text and "INVENTED AIR" not in caplog.text   # the kind of error, and none of its words, in the message or in a traceback


def test_the_licenses_are_read_while_the_database_is_open_and_a_license_dated_the_day_of_the_page_is_shown():
    # The real open_backends closes its connection when its `with` ends. A read moved after that would fail on every search,
    # the guard above would swallow it, and no card would ever show a license.
    state = {"open": False}

    class Guarded(FakeReportBackend):
        def licenses(self, document_number, on):
            if not state["open"]:
                raise RuntimeError("the connection is closed")
            return super().licenses(document_number, on)

    companies = fx.load_companies()

    @contextmanager
    def open_backends():
        state["open"] = True
        try:
            yield FakeBackend(companies), Guarded(companies, fx.load_flags(), fx.load_sources(),
                                                  licenses={company.document_number: [a_license("CCC0000001", expires=fx.BUILT_ON)] for company in companies}), FakePlaces()
        finally:
            state["open"] = False

    app = create_app(CODE, lambda note: dict(FIELDS), open_backends, today=lambda: fx.BUILT_ON)
    page = client_for(app).post("/search", data={"note": NOTE}).text
    assert "Licensed as:" in page and "expiration date 2026-11-24" in page    # read in time, and the day of the page itself still counts on a card


def test_a_search_query_that_fails_is_still_the_unavailable_page_and_not_a_license_failure(caplog):
    class Broken(FakeBackend):
        def nearest(self, *args, **kwargs):
            raise ConnectionError("could not send the query")

    companies = fx.load_companies()

    @contextmanager
    def open_backends():
        yield Broken(companies), FakeReportBackend(companies, fx.load_flags(), fx.load_sources()), FakePlaces()

    app = create_app(CODE, lambda note: dict(FIELDS), open_backends, today=lambda: fx.BUILT_ON)
    with caplog.at_level(logging.WARNING):
        answer = client_for(app).post("/search", data={"note": NOTE})
    assert answer.status_code == 503 and "The search is unavailable right now" in seen(answer.text)
    assert "the search failed: ConnectionError" in caplog.text and "the license read failed" not in caplog.text


def test_a_report_page_lists_every_license_under_the_flags_with_the_caveat_once_and_a_report_without_one_says_nothing():
    licenses = {fx.NO_FLAG_COMPANY: [a_license("CGC0000002", "Certified General <b>Contractor</b>"), a_license("CCC0000001"), a_license("CCC0000009", status="suspended"),
                                     a_license("CCC0000006", expires=date(2026, 11, 23))]}
    page = client_for(make(report_trade_names={"licenses": licenses})[0]).get("/company/" + fx.NO_FLAG_COMPANY).text
    link = record_link(DBPR_SEARCH, "DBPR&#39;s license search page")
    assert ('<section class="licenses">\n<h2>Contractor licenses</h2>\n<p><strong>Licensed as:</strong></p>\n<ul>\n'
            '<li><span class="as-recorded">certified roofing contractor (DBPR license CCC0000001, current, active, expiration date 2027-08-31)</span> '
            f'<span class="registration">Source: {link} · fetched about 2026-11-12</span></li>\n'
            '<li><span class="as-recorded">certified general &lt;b&gt;contractor&lt;/b&gt; (DBPR license CGC0000002, current, active, expiration date 2027-08-31)</span> '
            f'<span class="registration">Source: {link} · fetched about 2026-11-12</span></li>\n</ul>\n'
            '<p><small>From DBPR&#39;s construction licensee file. Listed here: each license that names this company and is current and active '
            'in that file, with an expiration date that had not passed on the day this report was built. A license is held by a '
            'person who qualifies the business. What is listed is about the license, not about the person who holds it. '
            'A status that changed after the file was fetched is not here.</small></p>\n</section>') in page
    assert page.count("held by a person who qualifies the business") == 1    # the caveat once, whatever the number of licenses
    text = seen(page)
    assert text.index("Active, on record since") < text.index("Licensed as:") < text.index("The records behind this summary")
    assert "CCC0000009" not in page and "suspended" not in page           # ruling R12: a status about discipline reaches no page
    assert "CCC0000006" not in page                                       # its date passed the day before the page was built
    # On a report with flags the licenses stand under them, and never between the summary and the flags.
    flagged = seen(client_for(make(report_trade_names={"licenses": {fx.LIEN_COMPANY: [a_license("CCC0000001")]}})[0]).get("/company/" + fx.LIEN_COMPANY).text)
    assert flagged.index("Flags") < flagged.index("Licensed as:") < flagged.index("The records behind this summary")
    both = client_for(make(report_trade_names={"licenses": {fx.LIEN_COMPANY: [a_license("CCC0000001")]},
                                               "trade_names": {fx.LIEN_COMPANY: [TradeNameRow("Z26000000001", "INVENTED ACORN CO", "https://dos.fl.gov/sunbiz/search/", datetime(2026, 12, 3, 20, 41, 49, tzinfo=timezone.utc), False, date(2029, 12, 31))]}})[0]).get("/company/" + fx.LIEN_COMPANY).text
    assert both.index('<section class="trade-names">') < both.index('<section class="flags">') < both.index('<section class="licenses">') < both.index('<section class="records">')
    assert both.index("</section>", both.index('<section class="flags">')) < both.index('<section class="licenses">')   # after the flags, and not inside them
    assert re.findall(r"<h2>([^<]+)</h2>", both)[:3] == ["Flags", "Contractor licenses", "The records behind this summary"]
    assert "No flags found in the sources checked." in text               # a license is not a flag, and the summary's count does not move
    assert BANNED.findall(text) == []
    without = client_for(make()[0]).get("/company/" + fx.NO_FLAG_COMPANY).text
    assert 'class="licenses"' not in without and "Licensed" not in without and "held by a person" not in without and "Contractor licenses" not in without



def test_markup_in_a_license_kind_is_escaped_on_a_shortlist_card():
    base = next(company for company in fx.load_companies() if company.document_number == fx.NO_FLAG_COMPANY)
    one = replace(base, document_number="T26000000910", entity_name="INVENTED AIR CONDITIONING ONE LLC", name_key="INVENTED AIR CONDITIONING ONE")
    app, _ = make(companies=[one], report_trade_names={"licenses": {"T26000000910": [a_license("CGC0000002", "Certified General <b>Contractor</b>")]}})
    page = client_for(app).post("/search", data={"note": NOTE}).text
    assert '<span class="as-recorded">certified general &lt;b&gt;contractor&lt;/b&gt; (DBPR license CGC0000002, ' in page and "<b>" not in page

# --- The principal address on a shortlist card and under a report's title (Dec 18, 2026) ---

def test_a_shortlist_card_shows_the_street_as_the_state_has_it_and_nothing_when_the_state_has_none():
    # Two companies of one name in one city are told apart by the street. One has none on record: its card says nothing
    # about an address, and nothing stands in for it. Every value here is invented.
    base = next(c for c in fx.load_companies() if c.document_number == fx.LIEN_COMPANY)
    with_street = replace(base, principal_address_1="12  INVENTED TRACK RD <STE 4>")   # two spaces, and marks a page must escape
    without = replace(base, document_number="T26000000901", principal_address_1=None)
    spaces_only = replace(base, document_number="T26000000902", principal_address_1="   ")
    care_of = replace(base, document_number="T26000000903", principal_address_1="C/O INVENTED PERSON 12 INVENTED TRACK RD")   # a line that names somebody: none of it is shown
    app, _ = make(companies=[with_street, without, spaces_only, care_of])
    answer = client_for(app).post("/search", data={"note": NOTE})
    cards = re.findall(r"<article>.*?</article>", answer.text, flags=re.DOTALL)
    assert len(cards) == 4 and "INVENTED PERSON" not in answer.text and "C/O" not in answer.text
    by_number = {re.search(r"/company/(T\d{11})", card).group(1): card for card in cards}
    # The record's own spacing is kept (class as-recorded), and its marks are escaped and never read as HTML.
    # In title case since Dec 18, 2026: only the case of letters changes, so the two spaces and the marks are the record's still.
    assert map_street("12  Invented Track Rd &lt;Ste 4&gt;") + '<span class="unseen">, </span><span class="place as-recorded">Boynton Beach, FL</span>' in by_number[fx.LIEN_COMPANY]
    for number in ("T26000000901", "T26000000902", "T26000000903"):
        assert 'class="street' not in by_number[number] and "Invented Track" not in by_number[number] and "Not on record" not in by_number[number]
        # Question Q140: with no street line to show, the city and state stand alone beside the pin.
        assert '<span class="lines"><span class="unseen">Principal address: </span><span class="place as-recorded">Boynton Beach, FL</span></span></p>' in by_number[number]
    # The line is the street and nothing more: the city, the state and the ZIP code are not said a second time on the card.
    assert by_number[fx.LIEN_COMPANY].count("Boynton Beach") == by_number["T26000000901"].count("Boynton Beach") == 1 and "33426" not in by_number[fx.LIEN_COMPANY]
    # A record with a street and no city: the card says the street all the same. A street never waits on a city.
    no_city = replace(base, principal_city=None, principal_address_1="7 INVENTED TRACK RD")
    card = re.search(r"<article>.*?</article>", client_for(make(companies=[no_city])[0]).post("/search", data={"note": NOTE}).text, flags=re.DOTALL).group(0)
    assert '<span class="unseen">Principal address: </span>' + map_street("7 Invented Track Rd") + MAP_CUE + '</span></a></p>' in card
    assert "BOYNTON BEACH" not in card.upper() and 'class="place' not in card


def test_a_report_page_says_the_principal_address_under_its_title_and_only_when_the_state_has_one(browser):
    answer = browser.get("/company/" + fx.LIEN_COMPANY)
    head = answer.text[answer.text.index("<h1 class="):answer.text.index('<section class="summary">')]
    # Laid out as a shortlist card lays it out (Dec 18, 2026): a pin, the street in title case, and the city and state under it.
    assert ('<p class="where">' + map_link("1+INVENTED+WAY%2C+BOYNTON+BEACH%2C+FL") + '<svg class="pin"' in head
            and '<span class="lines"><span class="unseen">Principal address: </span>' + map_street("1 Invented Way")
            + '<span class="unseen">, </span><span class="place as-recorded">Boynton Beach, FL</span>' + MAP_CUE + '</span></a></p>' in head)
    # It is the same record as the row further down, which shows it whole, as the state writes it, with the record's source and fetch date.
    assert '<tr><th scope="row">Principal address</th><td class="as-recorded">1 INVENTED WAY, BOYNTON BEACH, FL 33426</td></tr>' in answer.text
    assert answer.text.count("1 INVENTED WAY, BOYNTON BEACH, FL 33426") == 1 and "33426" not in head
    # The fixture company with no address on record: the row says so, and the head of the page says nothing, and draws no pin.
    gaps = browser.get("/company/" + fx.GAPS_COMPANY)
    gaps_head = gaps.text[gaps.text.index("<h1 class="):gaps.text.index('<section class="summary">')]
    assert "Principal address" not in gaps_head and "Not on record" not in gaps_head and "<svg" not in gaps_head
    assert '<tr><th scope="row">Principal address</th><td class="as-recorded">Not on record</td></tr>' in gaps.text
    # A street line that says "in care of" somebody, or holds no digit, is not repeated at the head, as a card does not show it,
    # and the city and state then stand alone (question Q140). The record's own row leaves out a care-of line too, and says so (decision d80).
    base = next(company for company in fx.load_companies() if company.document_number == fx.LIEN_COMPANY)
    for line, row in (("C/O INVENTED PERSON 12 INVENTED WAY", "BOYNTON BEACH, FL 33426 (a &#34;care of&#34; line is left out)"), ("INVENTED PERSON", "INVENTED PERSON, BOYNTON BEACH, FL 33426")):
        held = client_for(make(companies=[replace(base, principal_address_1=line)])[0]).get("/company/" + fx.LIEN_COMPANY)
        held_head = held.text[held.text.index("<h1 class="):held.text.index('<section class="summary">')]
        assert 'class="street' not in held_head and "PERSON" not in held_head.upper()
        assert '<span class="unseen">Principal address: </span><span class="place as-recorded">Boynton Beach, FL</span></span></p>' in held_head
        assert held.text.count("PERSON") == row.count("PERSON") and f'<td class="as-recorded">{row}</td>' in held.text
    # The rule that puts the street on its own line over the city, on a card and at the head of a report. It stands outside
    # every @media block, so no width undoes it, and no other rule says how a street or a place is displayed.
    sheet = re.sub(r"/\*.*?\*/", " ", (WEB / "static" / "datum.css").read_text(), flags=re.DOTALL)   # without its comments: a rule inside one is no rule
    rules = [(match.start(), match.group(1).strip(), match.group(2).strip()) for match in re.finditer(r"([^{}]+)\{([^{}]*)\}", sheet)]
    on_the_lines = [(at, selector, body) for at, selector, body in rules if ".street" in selector or ".place" in selector]
    assert [selector for _, selector, _ in on_the_lines] == [".where .street", ".where .place"] and all("display: block;" in body for _, _, body in on_the_lines)
    for at, _, _ in on_the_lines:
        assert sheet[:at].count("{") == sheet[:at].count("}")             # every block opened before the rule is closed again: it is in no @media block


# --- The address is the link to a map (Dec 18, 2026) ---

def test_a_map_link_is_googles_documented_search_address_with_the_address_url_encoded():
    # https://developers.google.com/maps/documentation/urls/get-started, read Dec 18, 2026: /maps/search/ with api=1 and the query
    # URL-encoded, a comma as %2C and a space as + (its own example: City+Hall%2C+New+York%2C+NY). It fails if a mark that would end
    # or split the query (& # ? = / and a space) goes into the link as it is, or if the address is changed on the way.
    url = web.maps_search_url
    assert url("City Hall", "New York, NY") == "https://www.google.com/maps/search/?api=1&query=City+Hall%2C+New+York%2C+NY"
    assert url("12 INVENTED RD #4 & 5/6?=", "ST. INVENTED, FL") == "https://www.google.com/maps/search/?api=1&query=12+INVENTED+RD+%234+%26+5%2F6%3F%3D%2C+ST.+INVENTED%2C+FL"
    assert url("9 CALLE INVENTADA Ñ", "") == "https://www.google.com/maps/search/?api=1&query=9+CALLE+INVENTADA+%C3%91"   # no city on record: the street alone
    assert url("  7 INVENTED WAY ", " TAMPA, FL ") == "https://www.google.com/maps/search/?api=1&query=7+INVENTED+WAY%2C+TAMPA%2C+FL"
    assert url("", "TAMPA, FL") == "" and url("   ", "TAMPA, FL") == ""    # a city alone is no address: no link
    # Google's page: "URLs are limited to 2,048 characters". A longer one is not written at all.
    longest = "1 " + "A" * (2048 - len("https://www.google.com/maps/search/?api=1&query=1+"))
    assert len(url(longest)) == 2048 and url(longest + "A") == ""


def report_head_of(html: str) -> str:
    return html[html.index("<h1 class="):html.index('<section class="summary">')]


def test_the_address_on_a_card_and_at_the_head_of_a_report_is_one_link_to_a_map_in_a_new_tab_and_only_when_the_street_is_shown():
    # The pin and both lines stand inside one link, which opens in a new tab, tells Google nothing of this page (noreferrer) and is
    # named for a screen reader. It fails if the link is missing, not encoded, opens in the same tab, or stands where the care-of rule
    # hides the street line or the record has none. Every value here is invented.
    base = next(c for c in fx.load_companies() if c.document_number == fx.LIEN_COMPANY)
    with_street = replace(base, principal_address_1="12 INVENTED TRACK RD #4 & <5>")
    without = replace(base, document_number="T26000000901", principal_address_1=None)
    care_of = replace(base, document_number="T26000000903", principal_address_1="C/O INVENTED PERSON 12 INVENTED TRACK RD")
    no_digit = replace(base, document_number="T26000000904", principal_address_1="INVENTED PERSON")
    app, _ = make(companies=[with_street, without, care_of, no_digit])
    browser = client_for(app)
    answer = browser.post("/search", data={"note": NOTE})
    by_number = {re.search(r"/company/(T\d{11})", card).group(1): card for card in re.findall(r"<article>.*?</article>", answer.text, flags=re.DOTALL)}
    opening = map_link("12+INVENTED+TRACK+RD+%234+%26+%3C5%3E%2C+BOYNTON+BEACH%2C+FL")
    whole = (r'<p class="where">' + re.escape(opening) + r'<svg class="pin"[^>]*>.*?</svg><span class="lines"><span class="unseen">Principal address: </span>'
             + re.escape(map_street("12 Invented Track Rd #4 &amp; &lt;5&gt;") + '<span class="unseen">, </span><span class="place as-recorded">Boynton Beach, FL</span>' + MAP_CUE + '</span></a></p>'))
    report = browser.get("/company/" + fx.LIEN_COMPANY).text
    head = report[report.index("<h1 class="):report.index('<section class="summary">')]
    for where in (by_number[fx.LIEN_COMPANY], head):
        assert len(re.findall(whole, where)) == 1 and where.count("<a class=\"map-link\"") == 1   # one link, and the pin, the street and the city inside it
    assert report.count("google.") == 1                                   # the head's link and no other: the record's row further down is plain text
    for number in ("T26000000901", "T26000000903", "T26000000904"):
        assert "google." not in by_number[number] and "map-link" not in by_number[number] and 'class="out"' not in by_number[number] and '<p class="where"><svg class="pin"' in by_number[number]
    assert answer.text.count("google.") == 1 and "INVENTED+PERSON" not in answer.text
    # A street too long for the 2,048 characters Google's page allows: the street is still shown, whole, and is no link.
    long_street = "12 " + "INVENTED " * 230 + "RD"
    long_one = client_for(make(companies=[replace(base, principal_address_1=long_street)])[0])
    long_card = re.search(r"<article>.*?</article>", long_one.post("/search", data={"note": NOTE}).text, flags=re.DOTALL).group(0)
    for where in (long_card, report_head_of(long_one.get("/company/" + fx.LIEN_COMPANY).text)):
        assert '<span class="street as-recorded">' + wording.title_case(long_street) + "</span>" in where
        assert "google." not in where and "map-link" not in where and 'class="road"' not in where and 'class="out"' not in where
    for line in ("C/O INVENTED PERSON 12 INVENTED WAY", "INVENTED PERSON", None):   # and the head of a report follows the same rule
        held = client_for(make(companies=[replace(base, principal_address_1=line)])[0]).get("/company/" + fx.LIEN_COMPANY).text
        assert "google." not in held and "map-link" not in held and 'class="out"' not in held


def test_a_list_of_companies_asks_for_a_city_or_zip_code_only_when_the_search_gave_no_place():
    # Andres, Dec 25, 2026: tell people, very simply, that a place helps. It fails if the line is missing from a list with no place
    # typed, stands under a search that gave one, or stands above a single company, where there is nothing to tell apart.
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    two = [replace(base, document_number=f"T2600000030{n}", entity_name="ZENTRIQ PLUMBING LLC", name_key="ZENTRIQ PLUMBING LLC") for n in (1, 2)]
    def page(companies=two, **typed):
        fields = {"business_name": "Zentriq Plumbing", "city": "", "street": "", "is_specific": True, "zip_code": "", **typed}
        return client_for(make(extract=lambda note: fields, companies=companies, by_name=companies)[0]).post("/search", data={"note": "a note"}).text
    asked = page()
    assert asked.count("To find the right one faster, add its city or ZIP code to your search.") == 1
    assert asked.index(wording.PLACE_HINT) < asked.index("<article>")
    for typed in ({"city": "Miami"}, {"zip_code": "33130"}, {"street": "12 Invented Way"}):
        assert "<article>" in page(**typed) and wording.PLACE_HINT not in page(**typed)
    assert page(two[:1]).count("<article>") == 1 and wording.PLACE_HINT not in page(two[:1])


def test_a_typed_zip_code_puts_its_company_first_and_the_page_and_the_report_say_why():
    # Question Q105. Two companies with one name. It fails if the ZIP code stops deciding, if a card or the fold does not say so
    # with the right record behind it, or if a list where nobody has the ZIP code does not say that.
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    first, second = (replace(base, document_number=f"T2600000030{n}", entity_name="ZENTRIQ PLUMBING LLC", name_key="ZENTRIQ PLUMBING LLC", principal_zip=code)
                     for n, code in ((1, "33130"), (2, "32259")))
    trade = TradeName(document_number="T26000000303", trade_name="ZENTRIQ PLUMBING", registration_number="X26000900001", status="active",
                      filed_date=date(2020, 1, 1), expiration_date=date(2029, 12, 31), source_url="https://dos.fl.gov/sunbiz/search/",
                      fetched_at=datetime(2026, 12, 3, 20, 41, 49, tzinfo=timezone.utc), fetched_at_is_approximate=False, mailing_zip="32259")
    third = replace(base, document_number="T26000000303", entity_name="INVENTED HOLDINGS LLC", name_key="INVENTED HOLDINGS LLC", principal_zip="33130")
    fields = {"business_name": "Zentriq Plumbing", "city": "", "street": "", "is_specific": True, "zip_code": "32259"}
    browser = client_for(make(extract=lambda note: dict(fields), companies=[first, second, third], by_name=[first, second], trade_names=[(third, trade)])[0])
    page = browser.post("/search", data={"note": "zentriq plumbing 32259"}).text
    cards = [card.split("</article>")[0] for card in page.split("<article>")[1:]]
    assert [re.search(r"T2600000030\d", card).group() for card in cards] == ["T26000000302", "T26000000303", "T26000000301"]
    assert 'You typed the business name "Zentriq Plumbing" and the ZIP code "32259".' in seen(page) and "No company on this list has the ZIP code" not in seen(page)
    line = "The place matches through its trade name, which was registered with a mailing address in ZIP code 32259."
    assert [line in seen(card) for card in cards] == [False, True, False]   # only on the card whose address is somewhere else
    assert cards[1].count(trade_source_line("X26000900001")) == 1 and "<small>(Source:" not in cards[1]
    fold = seen(page_fold(page))
    reasons = ["The name you typed, and its principal address is in Miami, ZIP code 32259.",
               "Its trade name is the name you typed, and was registered with a mailing address in ZIP code 32259.", "The name you typed. Its principal address is in Miami, ZIP code 33130."]
    assert [fold.index(reason) for reason in reasons] == sorted(fold.index(reason) for reason in reasons)
    report = seen(browser.get(re.search(r'href="(/company/T26000000302[^"]+)"', page).group(1)).text)
    assert 'the business name "Zentriq Plumbing", the ZIP code "32259"' in report and "principal ZIP code on record is the one you gave" in report

    nobody = client_for(make(extract=lambda note: dict(fields), companies=[first])[0]).post("/search", data={"note": "zentriq plumbing 32259"}).text
    line = "No company on this list has the ZIP code 32259 in its principal address"
    assert line in seen(nobody) and nobody.index("No company on this list") < nobody.index("<article>")
    assert "ZIP" not in client_for(make()[0]).post("/search", data={"note": NOTE}).text.replace(wording.SEARCH_HINT, "")   # none was typed, so only the hint at the search box speaks of one


def zentriq(number, name="ZENTRIQ PLUMBING LLC", zip_code="33130", **changed):
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    return replace(base, document_number=f"T260000003{number}", entity_name=name, name_key=name.replace(",", ""), principal_zip=zip_code, **changed)


def zentriq_trade_name(owner, name="ZENTRIQ PLUMBING", zip_code="32259"):
    return owner, TradeName(document_number=owner.document_number, trade_name=name, registration_number="X26000900001", status="active",
                            filed_date=date(2020, 1, 1), expiration_date=date(2029, 12, 31), source_url="https://dos.fl.gov/sunbiz/search/",
                            fetched_at=datetime(2026, 12, 3, 20, 41, 49, tzinfo=timezone.utc), fetched_at_is_approximate=False, mailing_zip=zip_code)


BY_ZIP = {"business_name": "Zentriq Plumbing", "city": "", "street": "", "is_specific": True, "zip_code": "32259"}


@pytest.mark.parametrize("trade_name", ["ZENTRIQ PLUMBING", "ZENTRIQ PLUMMING SUPPLY", "ZENTRIC PLUMBERS"])
def test_a_list_never_denies_a_zip_code_that_a_record_on_a_card_holds(trade_name):
    # The only record with the ZIP code is a trade-name registration's, and it is on the last card. The name can be one the ZIP code lifts nothing by.
    owner = zentriq("21", "INVENTED HOLDINGS LLC")
    exact = [zentriq("22"), zentriq("23", "ZENTRIQ PLUMBING INC")]
    app, _ = make(extract=lambda note: dict(BY_ZIP), companies=[owner, *exact], by_name=exact, trade_names=[zentriq_trade_name(owner, trade_name)])
    text = seen(client_for(app).post("/search", data={"note": "a note"}).text)
    assert "T26000000321" in text and "No company on this list has the ZIP code" not in text
    assert 'You typed the business name "Zentriq Plumbing" and the ZIP code "32259".' in text   # the fold's group says it was typed


def test_a_tie_a_label_and_a_caution_count_the_zip_code():
    here, there = zentriq("31", zip_code="32259"), zentriq("32")
    browser = client_for(make(extract=lambda note: dict(BY_ZIP), companies=[here, there])[0])
    page = browser.post("/search", data={"note": "a note"}).text
    report = seen(browser.get(re.search(r'href="(/company/T26000000331[^"]+)"', page).group(1)).text)
    assert "other compan" not in report.split("How this company was identified")[1].split("Source")[0]   # the namesake in another ZIP code has another label

    similar = zentriq("33", "ZENTRIQ PLUMBING SUPPLY OF INVENTVILLE LLC", "32259")
    browser = client_for(make(extract=lambda note: dict(BY_ZIP), companies=[similar, there])[0])
    page = browser.post("/search", data={"note": "a note"}).text
    assert "Name and place match" in page.split("<article>")[1] and "Is this the company you mean?" in page and S12_SENTENCE not in seen(page)
    assert "Check that this is" not in seen(browser.get(re.search(r'href="(/company/T26000000333[^"]+)"', page).group(1)).text)
    browser = client_for(make(extract=lambda note: dict(BY_ZIP), companies=[replace(similar, principal_zip="33130")])[0])
    elsewhere = browser.post("/search", data={"note": "a note"}).text
    assert "Only the name matches" in seen(elsewhere) and "ZIP code agrees" not in seen(elsewhere)
    for page in (browser.get(re.search(r'href="(/company/T26000000333[^"]+)"', elsewhere).group(1)).text,):
        assert "The name matches what you typed, but nothing Datum compared puts this company in the place you typed." in seen(page)
    far = client_for(make(extract=lambda note: dict(BY_ZIP), companies=[zentriq("34", "ZENTRIQ LLC", "32259")])[0]).post("/search", data={"note": "a note"}).text
    assert "Similar name, place matches" in seen(far) and "Which company do you mean?" in far   # it lacks a typed word, so it does not stand alone, and its label still may not deny its ZIP code


def test_a_trade_name_a_slip_away_says_where_it_is_registered_and_that_its_name_is_similar():
    owner = zentriq("35", "INVENTED HOLDINGS LLC")
    app = make(extract=lambda note: {**BY_ZIP, "business_name": "Zentriq Plumbng"}, companies=[owner], by_name=[], trade_names=[zentriq_trade_name(owner)])[0]
    browser = client_for(app)
    page = browser.post("/search", data={"note": "a note"}).text
    assert '<span class="tag">Similar name, place matches</span>' in page   # a slip and another name look alike, so it is not called a match
    report = seen(browser.get(re.search(r'href="(/company/T26000000335[^"]+)"', page).group(1)).text)
    assert "The place matches, and the name is only similar to the one you typed." in report
    assert why_of(page) == {"INVENTED HOLDINGS LLC": "Its trade name is similar, and was registered with a mailing address in ZIP code 32259."}


def test_a_number_that_belongs_to_a_name_is_read_back_as_a_part_of_it_and_no_page_speaks_of_a_zip_code():
    meant, other = zentriq("36", "ZENTRIQ PLUMBING 32259 LLC"), zentriq("37", zip_code="32259")
    in_name = {**BY_ZIP, "name_with_zip": "Zentriq Plumbing 32259"}
    browser = client_for(make(extract=lambda note: dict(in_name), companies=[other, meant])[0])
    page = browser.post("/search", data={"note": "a note"}).text
    assert 'You typed the business name "Zentriq Plumbing 32259"' in seen(page) and "ZIP" not in page.replace(wording.SEARCH_HINT, "").replace(wording.PLACE_HINT, "")
    assert page.index("T26000000336") < page.index("T26000000337")
    report = seen(browser.get(re.search(r'href="(/company/T26000000336[^"]+)"', page).group(1)).text)
    assert 'from the business name "Zentriq Plumbing 32259"' in report and "ZIP code" not in report.split("How this company was identified")[1].split("Source")[0]
    for reply, companies in ((in_name, [other]), (BY_ZIP, [other, meant])):   # no name holds the number, or it was typed somewhere else than in the name
        read = client_for(make(extract=lambda note, reply=reply: dict(reply), companies=companies)[0]).post("/search", data={"note": "a note"}).text
        assert 'You typed the business name "Zentriq Plumbing" and the ZIP code "32259".' in seen(read) and re.findall(r"T2600000033\d", read)[0] == "T26000000337"


def test_the_privacy_page_gives_the_day_its_words_last_changed_and_the_terms_page_its_own():
    browser = client_for(make()[0])
    assert "Last updated December 26, 2026." in seen(browser.get("/privacy").text)     # the day its section on the microphone came and went
    assert "Last updated December 26, 2026." in seen(browser.get("/terms").text)


@pytest.mark.parametrize(("clock", "day"), [
    ("2026-12-25T01:37:00+00:00", date(2026, 12, 24)),      # 8:37 PM on Dec 24 in Florida: the live site said Dec 25
    ("2026-12-25T04:59:59+00:00", date(2026, 12, 24)),      # one second before midnight there, in winter
    ("2026-12-25T05:00:00+00:00", date(2026, 12, 25)),
    ("2026-07-02T03:59:59+00:00", date(2026, 7, 1)),        # the same second in summer, when Florida is four hours behind UTC and not five
    ("2026-07-02T04:00:00+00:00", date(2026, 7, 2)),
])
def test_a_day_ends_at_midnight_in_florida(clock, day):
    assert florida_today(lambda: datetime.fromisoformat(clock)) == day


def test_a_report_opened_in_the_evening_carries_floridas_date_and_keeps_what_runs_out_that_day(monkeypatch):
    # No `today` is handed to the app here, as in the real start, so this reads the clock the live site reads.
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2027, 1, 1, 0, 30, tzinfo=timezone.utc).astimezone(tz)   # 7:30 PM on Dec 31, 2026 in Florida

    monkeypatch.setattr(web, "datetime", Clock)
    name = TradeNameRow("G00000000000", "INVENTED EVENING NAME", "https://dos.fl.gov/sunbiz/search/", datetime(2026, 12, 3, tzinfo=timezone.utc), False, date(2026, 12, 31))
    backend = FakeReportBackend(fx.load_companies(), fx.load_flags(), fx.load_sources(), trade_names={fx.LIEN_COMPANY: [name]})

    @contextmanager
    def open_backends():
        yield FakeBackend([]), backend, FakePlaces()

    app = create_app(CODE, lambda note: {}, open_backends)
    page = as_user(app, "datum", CODE).get("/company/" + fx.LIEN_COMPANY).text
    assert "Report built 2026-12-31" in page
    assert "INVENTED EVENING NAME" in page and "Registered through" not in page   # its last day is Dec 31, and that day is not over
