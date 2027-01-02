"""app.py: the web app a contractor uses on a phone (Phase C, leg C4).

    GET  /                           the home page: the search box in its hero, and under it what Datum is (leg H1)
    POST /search                     the note ─▶ extract fields ─▶ a business is named: the shortlist of the name search
                                                              ├▶ no business, and a street with a house number: the companies at that address
                                                              └▶ neither: ask for a business name or an address, and show no company
                                     A name search that finds nobody goes on to the companies at the address, when the note gives one (question Q153).
                                     A page that lists companies is answered with its own address, the next line, and not with the page (decision d44).
    GET  /search                     goes to the home page, where the search box is
    GET  /results/{code}             that page, as it was made, for an hour at most. So the Back button finds it again
    GET  /company/{document_number}  the report for one company
    GET  /matching                   how Datum matches companies: the rules that are the same for every search
    GET  /terms, /privacy            the terms of use and what the app keeps about a visit, linked from the footer (Dec 17, 2026)
    GET  /healthz                    "ok", and nothing else
    GET  /robots.txt                 tells search engines to stay out, or lets them in when the app is public. Needs no code when the app is hosted
    GET  /static/...                 the style sheet, the two scripts, the two font files and the small picture a browser shows on its tab

The app is FastAPI (a Python web framework) with pages rendered on the server from Jinja
templates (decision d20). Since leg E1 the pages are styled by one style sheet of Datum's own,
static/datum.css, in place of Pico CSS, and static/README.md says why. Since leg H1 that sheet
holds the calm look of the approved home page mockup, docs/design/home_direction_b.html. There is one script,
static/datum.js, of a few lines: it changes the Search button's label while a search runs. It
reads nothing that was typed, and every page works the same without it. Since leg H1 the home
page loads a second one, static/motion.js, which moves the page as it scrolls and is held to
the same rule. A report that a search led to loads static/back.js, a line that goes back to the
results the way the browser's own Back button does (decision d46).

Run it from ~/datum with the virtual environment active and Postgres running:
    PYTHONPATH=src uvicorn datum.web.app:app --host 127.0.0.1
Uvicorn is the program that serves a FastAPI app. PYTHONPATH=src tells Python where the
`datum` package lives. The app needs two settings in the environment: APP_ACCESS_CODE (the
code a visitor must give) and ANTHROPIC_API_KEY (for the extraction step).

Four rules shape this file (docs/prompts/florida_master.md, section 6):
  W6  The typed note is used for one extraction call and then dropped. It arrives by POST,
      so it is never part of an address, a browser history or an access log. This file
      never logs it, never stores it and never shows it back. When the extraction step
      fails, only the error's class name is logged, because an error's message can quote
      what it was given.
  W7  A tie is said out loud, on the shortlist and on the report of the company picked.
  W8  The app is private and fails closed. Every address except /healthz needs the access
      code. The app refuses to start without one. Search engines are told not to index it
      in three places: a meta tag on every page, a header on every answer, and /robots.txt.
      A request that does not come from this machine is refused, unless the app is set to
      answer other machines (APP_ALLOW_OTHER_MACHINES, below).
      One exception since question Q43 was answered: when the app is set that way, a plain
      GET of /robots.txt needs no code either, so that a crawler can read that it must stay
      out. Nothing else is opened. The answer says "once the app is hosted", and the setting
      is the only switch there is, so a tunnel from this Mac opens the file too, which the
      tunnel guide does not call hosting (question Q103).
      Public mode (decision d37, Dec 17, 2026, the public beta): with APP_PUBLIC set to
      exactly "yes", no address asks for the access code and the app starts without one.
      Other machines are still refused unless APP_ALLOW_OTHER_MACHINES is "yes" too. Any other
      value, a typing mistake included, keeps the code, so a slip closes the app and never opens it.
      Search engines may list three pages of a public app (LISTED_PAGES, questions Q92 and Q135,
      Dec 23, 2026), which show no company's record. Every other answer still says "noindex" in its
      header, and every other page in its meta tag too. /robots.txt lets crawlers in, because a
      crawler that is kept out never reads "noindex" and can still list the bare address of a
      report (question Q103). To take a listed page back out of search results, remove it from
      LISTED_PAGES and leave /robots.txt open, so that crawlers can read the "noindex" that returns.
  W1  Everything a page states about a company is a Fact, with its source and fetch date.

Two spending caps guard the extraction step, the one part of a search that is billed (Dec 17, 2026,
for the public beta): a number of searches per network address in a sliding window, and a number of
calls a day for the whole app. When either is reached the page says so, and how long the wait is for the first, and no call
is made. src/datum/web/limits.py holds both and the settings that size them. It also holds the time one
request may keep the database busy, after which Postgres stops the question it is on (Dec 24, 2026).

Everything the app depends on is PASSED IN to create_app(): the extraction step, and a
function that opens the two backends. That is called dependency injection, and it is why
every test runs with stand-ins and no network (CLAUDE.md rule 4).

Every sentence a page shows about a company is in datum.wording. What the site says about itself,
the home page's sections and the footer's contact address, is in datum.web.site_text (leg H1). The templates only lay out.
"""

import base64                               # decodes the "Authorization: Basic ..." header
import logging                              # the app's log. It never receives the note
import re                                   # the shape of a license number
import secrets                              # compare_digest (a comparison that takes the same time for any input) and random tokens
import threading                            # a lock, because requests are answered on several threads
import time                                 # a clock for forgetting old shortlists
from dataclasses import replace                # a copy of a company with its second address line
from collections import OrderedDict         # a dict that remembers the order things were added in, to drop the oldest first
from collections.abc import Callable        # the types of the functions passed in
from contextlib import AbstractContextManager, contextmanager   # the type of "something you open with `with`", and what turns a function with one `yield` into one
from datetime import UTC, date, datetime   # the day a report is built
from pathlib import Path                    # where the templates and the style sheets are
from urllib.parse import quote_plus         # writes an address into a link: a space as +, a comma as %2C
from zoneinfo import ZoneInfo               # Eastern time, for the day a report is built

from fastapi import FastAPI, Form, Request                    # the app, a form field, and the incoming request
from fastapi.exceptions import RequestValidationError          # what the framework raises for a form it cannot read
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response   # a finished page, plain text, and "go to this address"
from fastapi.staticfiles import StaticFiles                    # serves the files in static/
from fastapi.templating import Jinja2Templates                 # renders the HTML templates, with auto-escaping on
from starlette.exceptions import HTTPException as StarletteHTTPException   # what the framework raises for an unknown address

from datum import two_businesses, wording
from datum.brand_box import BrandBox, brand_box
from datum.chain_box import ChainBox, chain_box, spelled
from datum.models import BusinessHere, CompanyAtLocation, Difference, Fact, Identification, LocationInFront, LocationPicked, PayerAndSite, SiteOnPage, read_extracted, read_payer_and_site
from datum.last_step import Reordered, last_step
from datum.location_page import companies_for
from datum.places import AtAddress, Found, PlacesBackend, Site, another_on_second_line, companies_of, label_group, on_second_line, only_fit, place_compared, place_that_fits, sites_at, stands_alone, what_fits, with_sites, without_inactive
from datum.report_builder import CompanyNotFound, ReportBackend, ReportBuilder, about_beside, about_company, address_candidate_for_page, address_counts, businesses_here, candidate_for_page, chosen_locations, company_fact, has_care_of, has_zip, left_out_counts, location_in_front, place_fact, registration_fact, site_for_page, sites_in_report, with_difference, with_licenses, with_locations, with_other_zip, with_reasons, zip_at_address
from datum.roads import road_out_of_name
from datum.search import AddressMatches, Candidate as SearchCandidate, Company, SearchBackend, address_after_no_name, address_search, companies_that_go_by, everyone_by_that_name, evidence, has_zip_code, listed_only, match_level, name_or_zip_code, search_kind, search_pool, shortlist, trade_name_evidence
from datum.web import limits, site_text
from datum.web.ahead import Connections, Helpers

HERE = Path(__file__).resolve().parent                     # src/datum/web/
EASTERN = ZoneInfo("America/New_York")                      # python:3.12-slim carries the time zone files, so the image needs no package for this
MOST_AT_ADDRESS = 50                                        # how many locations one section of an address page lists: a mall can have over two hundred
MOST_ON_COMPANY = 5                                         # how many locations at the address the card of a company there lists
BRAND_SHOPS_OPEN, MOST_BRAND_SHOPS = 5, 25                    # how many locations of a brand the box above the list shows, and how many with its fold (decision d69)
MOST_WITHOUT_A_COMPANY = 5                                  # how many locations a name search lists that no record ties to a company
MAX_NOTE = 500                                              # a note longer than this is not sent to the extraction step
LOOPBACK = {"127.0.0.1", "::1"}                             # the two addresses that mean "this machine itself"
NO_INDEX = "noindex, nofollow"                              # what search engines are told, in the header and in the meta tag
LISTED_PAGES = frozenset({"/", "/terms", "/privacy"})       # the only pages a search engine may list, and only in public mode (question Q92). A page added later stays unlisted until it is named here
SECURITY_HEADERS = {
    "X-Robots-Tag": NO_INDEX,                               # rule W8: on every answer, the 401 included, so a crawler that never signs in still sees it. The gate takes it off a listed page of a public app
    "Cache-Control": "no-store",                            # a shortlist or a report is not kept by the browser or by anything between
    "Referrer-Policy": "no-referrer",                       # a link to a source's site does not tell that site which page it came from
    "X-Content-Type-Options": "nosniff",                    # the browser must not guess a file's type
    "Content-Security-Policy": "default-src 'none'; style-src 'self'; script-src 'self'; font-src 'self'; img-src 'self'; form-action 'self' https://search.sunbiz.org; base-uri 'none'; frame-ancestors 'none'",
    # Content-Security-Policy tells the browser what a page may load: the style sheet, the app's
    # own script files, the two font files and the tab's small picture, all from this app's own static/
    # folder, and nothing else. `script-src 'self'` lets the files in static/ run and nothing more: a
    # script written into a page, which is what markup that slipped through would be, is still
    # refused, and so is a script from any other site. Until leg E1 the policy let no script run
    # at all, and it let a picture be written into a file (`data:`), which only Pico CSS needed.
    # `form-action` lets a form be sent to this app and to one other host, the state's corporate search, and nowhere
    # else (Dec 17, 2026): a company record link is a small form that asks that search for the company's document
    # number, because the search answers a document number only by POST (docs/access/sunbiz.md, tested 2026-09-15).
}
SUNBIZ_DOCUMENT_SEARCH = "https://search.sunbiz.org/Inquiry/CorporationSearch/ByDocumentNumber"   # the form's action; its host is the one form-action allows
DBPR_LICENSE_SEARCH = "https://www.myfloridalicense.com/portalsearches/VerifyLicensee"   # the page a license line of a report links to (dbpr_license_search_url in pipeline/dbt_project.yml, ruling R27)
LICENSE_NUMBER = re.compile(r"((dbpr|florida|license|lic|number|no)\b[\s.:#]*)*#?\s*[a-z]{2,3}[\s-]?\d{6,8}", re.IGNORECASE)
# A note that is a license number and nothing else: two or three letters, then six to eight digits, such as CGC0000001. Five digits would
# take in a state and a ZIP code, FL 32202. A note that also names a business is searched by that name. The pattern also takes a few notes
# that are no license, such as "tel 5550100", which name nothing to search for either. The page says "looks like" and keeps the search box.
SITE_ADDRESS = "https://datumriskservices.com"   # the site's one address. A listed page gives it as its canonical address, so that a search engine does not list the same page again at app.datumriskservices.com
# It is typed out here and never read from a request, because a request can name any host it likes.
MAPS_SEARCH = "https://www.google.com/maps/search/?api=1&query="   # Google's documented Maps URLs search form; api=1 is required and 1 is its only value
MAPS_URL_LIMIT = 2048                       # "URLs are limited to 2,048 characters for each request", the same page
log = logging.getLogger("datum.web")


def maps_search_url(street: str, place: str = "") -> str:
    """The address a reader's browser opens to see a principal address on Google Maps, or "" when there is no street.

    The form is the search action of Google's Maps URLs, read on Dec 18, 2026 at
    https://developers.google.com/maps/documentation/urls/get-started: no key, the query
    URL-encoded, a comma as %2C and a space as + (the page's own example is
    City+Hall%2C+New+York%2C+NY). It is a link and nothing more. This app never asks Google
    anything itself, so nothing of Google's is fetched, shown or stored, and Google learns
    of an address only when a reader taps it. The query is the street line and the city and
    state as the state's record holds them, the same text the page already shows.
    """
    if not street.strip():                  # a city alone is not an address worth a pin
        return ""
    url = MAPS_SEARCH + quote_plus(", ".join(part.strip() for part in (street, place) if part.strip()))
    return url if len(url) <= MAPS_URL_LIMIT else ""   # no link at all before a link Google's own page says it will not take

OpenBackends = Callable[[], AbstractContextManager[tuple[SearchBackend, ReportBackend, PlacesBackend]]]
# "A function that, called with nothing, gives something to open with `with`, which then hands
# over the search backend, the report backend and the backend of the stores." The real one opens a Postgres connection
# for one request and closes it afterwards. A test's one hands over three fakes.
# The search backend answers both searches: by name (nearest) and by address (at_house_number).


class Picks:
    """Remembers, for a short while, how each company on a shortlist was identified, and the shortlist's page.

    Why it exists: the search is a POST, and the report is a GET of
    /company/{document_number}. The report has to say how the company was identified (the
    extracted fields, the level, the evidence, the tie), and none of that may travel in the
    address, where a browser history or a log would keep it. So the shortlist page carries a
    random token, and this object keeps what the token stands for, in memory only.

    It also keeps the page itself, which GET /results/{code} gives back (decision d44). A
    page that answers a POST can't be shown again by the Back button: the browser would have
    to send the search a second time, and Chrome shows an error page in its place. Keeping
    the page and not only the fields means that Back is instant, and that nobody can make the
    database search again without spending one of their searches. The page has a random code
    of its own, because the token stands in the address of every report opened from the list:
    whoever is sent the link of one report must not get the whole list with it.

    It holds EXTRACTED fields, in the page too, and the registration number of a matched trade name, which
    is the state's, never the note. It forgets an entry after an hour, and keeps
    at most 200 shortlists. A report opened with no token, or with one that was forgotten,
    says it was opened by its document number.

    "After an hour" is enforced on every call by forget_old(): an entry is
    removed the first time anything touches the store once the entry is an hour old, whether
    or not anybody asks for it again. So nothing older than an hour is in memory while the
    app is in use. An app that nobody uses holds its last entries until it is next used or
    stopped, which the leg report says in so many words.
    """

    def __init__(self, keep: int = 200, seconds: float = 3600, clock: Callable[[], float] = time.monotonic):
        self.keep, self.seconds, self.clock = keep, seconds, clock
        self.entries: OrderedDict[str, tuple[float, dict[str, Identification], str, bytes, dict[str, LocationPicked]]] = OrderedDict()
        self.lock = threading.Lock()        # one thread at a time may change the entries

    def put(self, identifications: dict[str, Identification], locations: dict[str, LocationPicked] | None = None) -> str:
        """Keep one shortlist's identifications, and the locations that open a page of their own, and return the token that stands for them."""
        token = secrets.token_urlsafe(16)   # 16 random bytes as text: it cannot be guessed, and it says nothing about the search
        with self.lock:
            self.forget_old()
            self.entries[token] = (self.clock(), identifications, "", b"", locations or {})   # the page and its code come after, because its links hold the token
            while len(self.entries) > self.keep:
                self.entries.popitem(last=False)   # drop the oldest
        return token

    def keep_page(self, token: str, html: bytes) -> str:
        """Keep the finished page of a shortlist beside its identifications, and return the page's own code. Its hour still counts from put()."""
        code = secrets.token_urlsafe(16)
        with self.lock:
            if entry := self.entries.get(token):   # gone already only when 200 other lists were made meanwhile
                self.entries[token] = (entry[0], entry[1], code, html, entry[4])
        return code

    def page(self, code: str) -> bytes:
        """The page this code stands for, or b"" when it was forgotten or never was. A shortlist's token opens no page."""
        with self.lock:
            self.forget_old()
            return next((html for _, _, kept, html, _ in self.entries.values() if kept == code), b"")

    def get(self, token: str | None, document_number: str) -> Identification | None:
        """How this company was identified on the shortlist the token stands for, or None."""
        if not token:
            return None
        with self.lock:
            self.forget_old()
            entry = self.entries.get(token)
            return entry[1].get(document_number) if entry else None

    def location(self, token: str | None, at: str | None) -> LocationPicked | None:
        """The location of the list the token stands for, or None."""
        with self.lock:
            self.forget_old()
            entry = self.entries.get(token or "")
            return entry[4].get(at or "") if entry else None

    def forget_old(self) -> None:
        """Remove every entry that is more than `seconds` old. The caller holds the lock."""
        now = self.clock()
        for token in [token for token, (kept_at, *_) in self.entries.items() if now - kept_at > self.seconds]:
            del self.entries[token]


def more_locations_text(count: int, all_named: bool) -> str:
    """How many locations a page leaves out. "" for none, and no number when not all of them were read."""
    return "" if count <= 0 else wording.SITES_NOT_LISTED.format(count=count) if all_named else wording.SITES_NOT_LISTED_SOME


def box_for_page(chain: ChainBox, zip_code: str, on: date) -> dict:
    """What the box above the list shows (decision d67): the locations and the one company of that name, each with its sources."""
    shops = sorted(chain.shops, key=lambda site: not has_zip(site, zip_code))      # the ones in the typed ZIP code are never among those left out
    return {"name": chain.name, "city": chain.city, "shops": [site_for_page(site, typed_zip=zip_code) for site in shops[:MOST_WITHOUT_A_COMPANY]],
            "more": more_locations_text(len(chain.shops) - MOST_WITHOUT_A_COMPANY, True),
            "company": candidate_for_page(SearchCandidate(chain.company, 100, False, True, True), "Strong", False, on=on)}


def brand_box_for_page(box: BrandBox, zip_code: str, measured_from: str) -> dict:
    """What the box of decision d69 shows: a row for each location, with the company of its own record. `at` is the end of the row's link, so that each opens a report of its own."""
    rows = [{"at": f"b{at}", "active": not company or company.status_code == "A", "site": site_for_page(site, company, typed_zip=zip_code)}
            for at, site in enumerate(box.shops[:MOST_BRAND_SHOPS], start=1)
            for company in [box.companies[site.document_number].company if site.document_number else None]]
    shown = {row["site"].document_number for row in rows}
    leader = box.first.company.document_number
    leads = leader not in {row["site"].document_number for row in rows[:BRAND_SHOPS_OPEN]}     # the list's first company has a row of its own when no open row names it
    named = {number: found for number, found in box.companies.items() if number in shown} | ({leader: box.first} if leads else {})
    return {"name": box.name, "heading": wording.brand_heading(box.name, zip_code, measured_from),
            "shops": rows[:BRAND_SHOPS_OPEN], "more": rows[BRAND_SHOPS_OPEN:], "more_line": wording.count_text(len(box.shops) - BRAND_SHOPS_OPEN, wording.BRAND_MORE_ONE, wording.BRAND_MORE_MANY),
            "not_listed": wording.count_text(len(box.shops) - len(rows), wording.BRAND_NOT_LISTED_ONE, wording.BRAND_NOT_LISTED_MANY),
            "companies": (companies := {number: candidate_for_page(found, "Strong", False, with_street=False) for number, found in named.items()}).values(),
            "leader": companies[leader] if leads else None}


def code_given(header: str | None) -> str | None:
    """The password part of an "Authorization: Basic ..." header, or None when there is no readable one."""
    if not header or not header.startswith("Basic "):
        return None
    try:
        decoded = base64.b64decode(header[len("Basic "):], validate=True).decode("utf-8")   # "name:password"
    except ValueError:                      # not base64, or not text
        return None
    _, colon, password = decoded.partition(":")
    return password if colon else None


def florida_today(now: Callable[[], datetime] = lambda: datetime.now(UTC)) -> date:
    """Today's date in Florida's Eastern time.

    The host's clock runs on UTC, which is already on the next day from 7 PM Eastern (8 PM in summer). Read from that clock, a
    report opened in the evening is dated tomorrow, and a license or a trade name leaves it hours before its last day is over.
    """
    return now().astimezone(EASTERN).date()


def create_app(access_code: str, extract: Callable[[str], dict], open_backends: OpenBackends,
               today: Callable[[], date] = florida_today, local_only: bool = True, caps: limits.Caps | None = None,
               public: bool = False) -> FastAPI:
    """Build the app. Unless it is public, it refuses to be built without an access code (rule W8: a forgotten setting locks the app, it does not publish it)."""
    if not public and (not access_code or not access_code.strip()):   # missing, empty, or only spaces: none of them is a code
        raise RuntimeError("APP_ACCESS_CODE is not set, so the app will not start. Set it and start again.")
    expected = (access_code or "").encode("utf-8")
    open_paths = frozenset({"/healthz"} if local_only else {"/healthz", "/robots.txt"})
    # The addresses that answer without the access code. /robots.txt joins /healthz once the app answers other machines, which
    # is the nearest thing the app has to "once the app is hosted" in Andres's answer to question Q43 (the word is used loosely: a
    # tunnel from this Mac sets it too, question Q103): a crawler has no code, and some crawlers read a robots
    # file they cannot open as "no rules". A private app's file tells every crawler to stay out. On this Mac alone no crawler can
    # reach the app, so there the file stays behind the code like every other address.
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)   # no automatic pages that describe the app
    templates = Jinja2Templates(directory=str(HERE / "templates"))   # auto-escaping is ON for .html: a company name can never become markup
    picks = Picks()
    caps = caps or limits.caps_from(limits.Settings())   # the defaults: 20 searches in 10 minutes for one address, 2,000 model calls a day

    def listed(request: Request) -> bool:
        """True for a page a search engine may list: a plain GET of one of LISTED_PAGES, in public mode. The meta tag and the header both ask here, so they cannot disagree."""
        return public and request.method == "GET" and request.scope["path"] in LISTED_PAGES

    def page(request: Request, name: str, status: int = 200, **context) -> Response:
        """Render one template. Every template gets the wording module as `w` and the site's own words as `s`, and holds no sentence of its own."""
        canonical = SITE_ADDRESS + request.scope["path"] if listed(request) else ""   # a page with a canonical address carries no robots tag (templates/base.html)
        return templates.TemplateResponse(request, name, {"w": wording, "s": site_text, "robots": NO_INDEX, "canonical": canonical, "site": SITE_ADDRESS,
                                                          "other_part": getattr(request.state, "other_part", ""),   # which part of a note with a payer and a job site this search is not about (search())
                                                          "sunbiz": SUNBIZ_DOCUMENT_SEARCH, "maps_url": maps_search_url, **context},
                                          status_code=status)

    def list_page(request: Request, name: str, identifications: dict[str, Identification], location_pages: dict[str, LocationPicked] | None = None, **context) -> Response:
        """A page that lists companies: keep it, and send the browser to its address (decision d44).

        303 is the status that says "now GET this other address". The browser's history then
        holds that address and no POST, so the Back button shows the list again. The address
        holds a random code and nothing about the search.
        """
        token = picks.put(identifications, location_pages)
        code = picks.keep_page(token, page(request, name, token=token, **context).body)
        return RedirectResponse(f"/results/{code}", status_code=303)

    @contextmanager
    def timed(request: Request, step: str):
        """Note how long one step of a search took, whether or not it worked. The number holds nothing about what was typed or found."""
        began = time.monotonic()
        try:
            yield
        finally:
            request.state.steps = getattr(request.state, "steps", {}) | {step: time.monotonic() - began}

    async def answered(request: Request, call_next) -> Response:
        """Let the request through to its page, and turn anything that goes wrong there into an empty 500.

        Without this, an error nobody foresaw would reach Uvicorn, which prints the error's
        message and the lines of code around it into the server's log. That message can quote
        an extracted field. Here only the error's class name is logged.
        """
        try:
            return await call_next(request)
        except Exception as error:
            log.error("a page failed: %s", type(error).__name__)
            return PlainTextResponse("", status_code=500)

    @app.middleware("http")
    async def gate(request: Request, call_next):
        """Runs around every request: the door (rule W8), and the headers on every answer."""
        client = request.client.host if request.client else ""
        path = request.scope["path"]        # the path exactly as the router will match it. request.url.path is the same text parsed
                                            # again, and that parse drops a tab or a line break, so "/heal<line break>thz" would read as /healthz
        if local_only and client not in LOOPBACK:                  # not this machine: refused, before anything else is looked at
            answer: Response = PlainTextResponse("", status_code=403)
        elif public or (path in open_paths and request.method == "GET"):   # the public beta, or an address that needs no code, and only for a plain GET
            answer = await answered(request, call_next)
        else:
            given = code_given(request.headers.get("authorization"))
            if given is None or not secrets.compare_digest(given.encode("utf-8"), expected):
                # compare_digest takes the same time whether the first character is wrong or the
                # last, so the time an answer takes tells a guesser nothing.
                answer = PlainTextResponse("", status_code=401, headers={"WWW-Authenticate": 'Basic realm="Datum", charset="UTF-8"'})
            else:
                answer = await answered(request, call_next)
        for name, value in SECURITY_HEADERS.items():
            answer.headers[name] = value
        if steps := getattr(request.state, "steps", None):         # a search. Whoever measures the site's speed reads here where the time went
            answer.headers["Server-Timing"] = ", ".join(f"{name};dur={seconds * 1000:.0f}" for name, seconds in steps.items())
        if listed(request) and answer.status_code == 200:          # the page itself. An error in its place still says noindex
            del answer.headers["X-Robots-Tag"]
        return answer

    @app.exception_handler(StarletteHTTPException)
    async def plain_error(request: Request, error: StarletteHTTPException):
        """An unknown address, or a method an address does not take: one plain page that repeats nothing that was typed."""
        status = error.status_code if error.status_code in (404, 405) else 404
        return page(request, "message.html", status=status, heading=wording.NOT_FOUND_HEADING, message=wording.NOT_FOUND, form=False)

    @app.exception_handler(RequestValidationError)
    async def unreadable(request: Request, error: RequestValidationError):
        """A form the search box did not send, such as a file in the note field. The framework's own answer would describe what was sent."""
        return page(request, "message.html", status=400, heading=wording.SEARCH_HEADING, message=wording.REQUEST_NOT_READ, form=True)

    @app.get("/healthz")
    def healthz():
        return PlainTextResponse("ok")

    @app.get("/robots.txt")
    def robots():
        # A public app lets every crawler in, because Google can act on "noindex" only on a page that the robots file does not block
        # (https://developers.google.com/search/docs/crawling-indexing/block-indexing, read on Dec 23, 2026).
        return PlainTextResponse("User-agent: *\nAllow: /\n" if public else "User-agent: *\nDisallow: /\n")

    @app.get("/")
    def index(request: Request):
        return page(request, "index.html", home=True)   # the base template gives the home page its own class, for its wider bands

    @app.get("/terms")
    def terms(request: Request):
        return page(request, "legal.html", title=site_text.TERMS_TITLE, intro=site_text.TERMS_INTRO, updated=site_text.TERMS_UPDATED, sections=site_text.TERMS_SECTIONS)

    @app.get("/privacy")
    def privacy(request: Request):
        return page(request, "legal.html", title=site_text.PRIVACY_TITLE, intro=site_text.PRIVACY_INTRO, updated=site_text.PRIVACY_UPDATED, sections=site_text.PRIVACY_SECTIONS)

    @app.get("/matching")
    def matching(request: Request):
        return page(request, "legal.html", title=site_text.MATCHING_TITLE, intro=site_text.MATCHING_INTRO, updated="", sections=site_text.MATCHING_SECTIONS)

    def or_else(read: Callable, otherwise):
        """What `read` gives, or `otherwise` when it fails. For what a page can do without: the locations, their Facts included, and the last question before one company stands alone. One bad row must not cost the page.

        A merge reaches the live app before the stores table is loaded there, and a search
        that worked must not turn into "unavailable" for it. The page then shows what it
        showed before. Only the kind of error is logged, because its message can quote what was typed.
        """
        try:
            return read()
        except Exception as error:
            log.warning("a read the page can do without failed: %s", type(error).__name__)
            return otherwise

    def locations_at(places_backend: PlacesBackend, street: str, city: str, zip_code: str, unit: str) -> tuple[AtAddress, dict[Site, SiteOnPage], list[Fact], dict[str, Company]]:
        """The locations on record that match an address, each one as a page shows it, their companies by document number, and the sentences that count those of a company that is not active (rule S6)."""
        def read():
            at = sites_at(places_backend, street, city, zip_code, unit)
            companies = companies_of(places_backend, at.in_unit + at.others)
            at = without_inactive(at, companies)
            return at, {site: site_for_page(site, companies.get(site.document_number), zip_code) for site in at.in_unit + at.others}, left_out_counts(at, companies), companies
        return or_else(read, (AtAddress(sites_known=False), {}, [], {}))

    def address_page(request: Request, found: AddressMatches, at: AtAddress, shown: dict[Site, SiteOnPage], left_out: list[Fact], companies: dict[str, Company], street: str, city: str, zip_code: str, words: str,
                     name_found_nobody: str = "", typed: tuple[str, ...] = (), name_not_found: str = "") -> Response:
        """The page that lists the active companies an address search found and the locations on record there, and counts the others. `name_found_nobody` is the sentence for a note whose name was searched first, and `typed` is all that the note gave.

        The typed unit's locations stand first. When none is found the page says nothing of the
        unit, because a record can lack it or write it another way, and the search by principal
        address does not compare it (question Q62). Then come the companies with that principal
        address, then the other locations. A location whose company is on the page already
        is said on that company's card. That order put the right company first most often on
        the saved test notes (docs/legs/n2-stores-to-companies.md).

        When no active company has that principal address and a location matches, the page
        opens with the locations and says so in quiet lines under them. "No active company" at
        the top read as if the search had found nothing (Andres, Dec 27, 2026). Too many
        companies to list is not that case: they do match, and the way to one is to add a name.
        """
        listed = {company.document_number for company in found.active}
        # A location's link says which one it is by its place on the page, so that its report begins with it and leads back here.
        locations_listed = {f"{site.document_number}@{spot}": site for spot, site in enumerate(at.in_unit + at.others) if site.document_number}
        opens = {shown[site]: key.replace("@", "?at=") for key, site in locations_listed.items()}
        in_unit = businesses_here(at.in_unit, shown)
        elsewhere = businesses_here(tuple(site for site in at.others if site.document_number not in listed), shown)

        def not_listed_text(count: int) -> str:
            return wording.SITES_NOT_LISTED.format(count=count) if count > 0 else ""

        def locations_in(businesses: list[BusinessHere]) -> int:
            return sum(business.locations for business in businesses)

        by_company = {}
        for one in at.in_unit + at.others:
            by_company.setdefault(one.document_number, []).append(one)

        def zip_there(company: Company | None, site: Site | None) -> Difference | None:
            """The line about the typed ZIP code for the report of a company, or of one of the locations."""
            there = by_company.get(site.document_number if site else company.document_number, [])
            return or_else(lambda: zip_at_address(company, site, there, zip_code, at.measured_from), None)

        def here(document_number: str) -> tuple[tuple[SiteOnPage, ...], str]:
            """The locations of a company that stands on the page by its principal address, and the line for those its card leaves out."""
            own = tuple(shown[site] for site in at.others if site.document_number == document_number)
            return own[:MOST_ON_COMPANY], not_listed_text(len(own) - MOST_ON_COMPANY)

        locations = bool(at.in_unit or at.others)
        identifications = {
            company.document_number: Identification(found_by="address", street=street, city=city, zip_code=zip_code, tied_others=len(found.active) - 1, name_not_found=name_not_found,
                                                     different_zip=zip_there(company, None))
            for company in found.active     # only a listed company can be opened from this page
        } | {
            key: Identification(found_by="address", street=street, city=city, zip_code=zip_code, name_not_found=name_not_found, different_zip=zip_there(companies.get(site.document_number), site),
                                location=LocationInFront(label=wording.SITE_ANYWHERE, site=shown[site]))
            for key, site in locations_listed.items()
        }
        not_listed = address_counts(found)  # each count is a Fact, so it cites the records it was made from. The terminal takes its counts from the same function
        return list_page(
            request, "address.html", identifications, opens=opens, words_read=words, name_found_nobody=name_found_nobody,
            heading=wording.address_heading(locations), locations=locations, unit=at.unit, principal_last=locations and not found.active and not found.too_many,
            in_unit=in_unit[:MOST_AT_ADDRESS], more_in_unit=not_listed_text(locations_in(in_unit[MOST_AT_ADDRESS:])),
            elsewhere=elsewhere[:MOST_AT_ADDRESS], more_elsewhere=not_listed_text(locations_in(elsewhere[MOST_AT_ADDRESS:])),
            left_out=left_out, not_read="" if at.sites_known else wording.LOCATIONS_NOT_READ,
            zip_note=wording.ADDRESS_ZIP_NOT_COMPARED if zip_code and found.active and not name_found_nobody else "",   # after a name search, name_found_nobody says it
            groups=wording.address_rule_groups(street, city, found.house_number, typed),
            active_line=wording.count_text(len(found.active), wording.ADDRESS_ACTIVE_ONE, wording.ADDRESS_ACTIVE_MANY)
            or (" ".join((wording.TOO_MANY_PRINCIPAL_HERE, *(() if name_found_nobody else (wording.TOO_MANY_PRINCIPAL_ADD_A_NAME,)))) if found.too_many else wording.NO_ACTIVE_PRINCIPAL_HERE if locations or not at.sites_known else wording.ADDRESS_NO_ACTIVE),
            candidates=[address_candidate_for_page(company, found.house_number, city_given=bool(city), here=here(company.document_number))
                        for company in found.active], not_listed=not_listed,
            only_inactive=wording.only_inactive_text(len(found.active), len(found.inactive)),   # rule S16: no active company and at least one inactive one
        )

    def by_address(request: Request, street: str, city: str, zip_code: str, unit: str) -> Response:
        """The page for a note that names no business and gives a street with a house number (working rules S5, S6 and S8).

        It lists the ACTIVE companies whose principal address matches, says how many inactive
        ones it does not list, and says once that a principal address is not always where a
        company does business. When no active company matches and at least one inactive one
        does, it also asks for the business's name, so that the name search can look for it
        (rule S16). Whatever the extraction step put in the business name is not shown: the
        note named no business.
        """
        words = wording.words_read("", city, f"{street} {unit}".strip(), zip_code)
        try:
            with timed(request, "companies"), open_backends() as (search_backend, _, places_backend):
                found = address_search(search_backend, street, city)
                at, shown, left_out, companies = locations_at(places_backend, street, city, zip_code, unit)
        except Exception as error:          # the database cannot be reached
            log.warning("the search failed: %s", type(error).__name__)
            return page(request, "message.html", status=503, heading=wording.SEARCH_HEADING, message=wording.SEARCH_UNAVAILABLE, words_read=words, form=True)
        typed = tuple(part for part in (wording.FIELD_STREET.format(value=street), wording.FIELD_CITY.format(value=city) if city else "",
                                        wording.FIELD_ZIP_CODE.format(value=zip_code) if zip_code else "") if part)
        read_as = wording.READ_AS.format(fields=", ".join(typed))
        if at.in_unit or at.others:
            return address_page(request, found, at, shown, left_out, companies, street, city, zip_code, words, typed=typed)
        if found.too_many:                  # an office tower, a mail drop or an agent's office: no list of fifty would help
            return page(request, "message.html", heading=wording.SEARCH_HEADING, message=wording.ADDRESS_TOO_MANY, read_as=read_as, words_read=words, form=True, counts=left_out, not_read="" if at.sites_known else wording.LOCATIONS_NOT_READ)
        if not (found.active or found.inactive or found.no_status):
            if not at.sites_known:
                return page(request, "message.html", status=503, heading=wording.SEARCH_HEADING, message=wording.SEARCH_UNFINISHED, read_as=read_as, words_read=words, form=True)
            return page(request, "message.html", heading=wording.SEARCH_HEADING, message=wording.address_not_found_text(found.house_number, city_given=bool(city)), read_as=read_as, words_read=words, form=True, counts=left_out)
        return address_page(request, found, at, shown, left_out, companies, street, city, zip_code, words, typed=typed)

    def which_business(request: Request, parts: PayerAndSite) -> Response:
        """The question for a note that names the business that pays and another one at the job site. It lists no company, because the choice is the contractor's.

        Each answer is a form with the words Datum read for that business, and sends them as a search of their own.
        """
        choices = [(label, part.business_name, two_businesses.address_read(part), wording.words_read(part.business_name, part.city, f"{part.street} {part.unit}".strip(), part.zip_code))
                   for label, part in ((wording.LABEL_PAYER, parts.payer), (wording.LABEL_JOB_SITE, parts.job_site))]
        return list_page(request, "which_business.html", {}, choices=choices)

    @app.get("/search")
    def search_box():
        """Somebody opened the search's own address, from the address bar or a bookmark. Anything written after it in the address is dropped, not searched."""
        return RedirectResponse("/", status_code=303)

    @app.post("/search")
    def search(request: Request, note: str = Form("")):
        """The note comes in the BODY of a POST. From here it goes to the extraction step and nowhere else."""
        visitor = limits.visitor_address(request.client.host if request.client else "", request.headers, caps.client_ip_header)
        if not caps.searches.allow(visitor):    # checked before anything else, so a script that sends empty notes is slowed down too
            return page(request, "message.html", status=429, heading=wording.SEARCH_HEADING, message=site_text.limit_visitor_text(caps.searches.minutes_to_wait(visitor)), form=False)
        note = note.strip()
        if not note:
            return page(request, "message.html", heading=wording.SEARCH_HEADING, message=wording.NOTE_EMPTY, form=True)
        if len(note) > MAX_NOTE:
            return page(request, "message.html", heading=wording.SEARCH_HEADING, message=wording.NOTE_TOO_LONG, form=True)
        if LICENSE_NUMBER.fullmatch(note):      # Datum has no search by license number, and a pattern can tell, so no model call is spent
            return page(request, "message.html", heading=wording.SEARCH_HEADING, message=wording.LOOKS_LIKE_A_LICENSE_NUMBER, license_search=DBPR_LICENSE_SEARCH, form=True)
        if not caps.model_calls.take():         # the day's allowance is spent: no call is made, so nothing more is billed
            return page(request, "message.html", status=429, heading=wording.SEARCH_HEADING, message=site_text.LIMIT_TODAY, form=False)
        try:
            with timed(request, "model"):
                reply = extract(note)       # the ONLY use of the note. The reply is checked here, inside the try
            if parts := read_payer_and_site(reply):
                if two_businesses.names_two(parts):
                    return which_business(request, parts)
                extracted = two_businesses.the_one_named(parts)
                request.state.other_part = two_businesses.other_part_text(parts, extracted)
            else:
                extracted = read_extracted(reply)
            business_name, city, street, zip_code = extracted.business_name, extracted.city, extracted.street, extracted.zip_code
            street_line = f"{street} {extracted.unit}".strip()   # for the words the page repeats. The searches compare the street alone
            kind = search_kind(business_name, street, extracted.is_specific)   # "name", "address" or "ask" (working rules S5 and S7)
        except Exception as error:          # the API is down, the key is wrong, the reply is malformed
            log.warning("the extraction step failed: %s", type(error).__name__)   # the class name only. The message could quote the note
            return page(request, "message.html", status=503, heading=wording.SEARCH_HEADING, message=wording.SEARCH_UNAVAILABLE, form=True)
        def ask():
            return page(request, "message.html", heading=wording.SEARCH_HEADING, message=wording.ASK_FOR_A_BUSINESS_ON_A_PAGE, form=True)

        asked = kind == "ask"               # no business, and no street that begins with a house number: ask (acceptance test A2)
        if asked and (street or not business_name):
            return ask()                    # nothing to look up, so no company at all
        if kind == "address":               # no business, and a street with a house number: the companies whose principal address that is
            return by_address(request, street, city, zip_code, extracted.unit)
        missed = []                         # the reads that could have found a company and failed

        def finding(read: Callable, otherwise):
            """or_else() for a read that can find a company, so that a page with none doesn't say that no company matches."""
            answer = or_else(read, missed)
            if answer is missed:
                missed.append(otherwise)
                return otherwise
            return answer

        try:
            with timed(request, "companies"), open_backends() as (search_backend, report_backend, places_backend):
                if ask_ahead := getattr(search_backend, "ask_ahead", None):
                    ask_ahead(extracted)    # the slow questions, side by side (web/ahead.py). The steps below ask as if nobody had
                business_name, zip_code = name_or_zip_code(search_backend, business_name, zip_code, extracted.name_with_zip)
                if asked:                   # the question stays, and the active companies that go by those very words stand under it (decision d50)
                    pool = companies_that_go_by(search_backend, business_name, city, street, zip_code)
                    if not pool:
                        return ask()
                    # Their locations are read, so that a card compares the typed place with them as every card does. A company that only a location's name brings in stays out.
                    found_sites = or_else(lambda: with_sites(places_backend, pool, business_name, city, zip_code, street, add_companies=False), Found.without_sites(pool))
                else:
                    split = finding(lambda: road_out_of_name(search_backend, places_backend, business_name, street, city, zip_code), (business_name, street))
                    if split != (business_name, street):           # a road stood in the name (decision d63)
                        business_name, street = split
                        street_line = f"{street} {extracted.unit}".strip()
                        extracted = extracted.model_copy(update={"business_name": business_name, "street": street, "name_with_zip": ""})
                    pool = search_pool(search_backend, business_name, city, zip_code=zip_code)
                    order = last_step(search_backend, places_backend, extracted, business_name, city, zip_code)
                    # Without the lookup tables, or when the step takes too long, the list stays as the steps before it made it.
                    again = order and (lambda ordered: finding(lambda: order(ordered), Reordered(ordered)))
                    found_sites = finding(lambda: with_sites(places_backend, pool, business_name, city, zip_code, street, reorder=again), Found.without_sites(pool))   # leg N2
                short = shortlist(found_sites.pool, city_given=bool(city))
                if asked:
                    short = listed_only(short)
                fits = what_fits(found_sites, business_name, city, zip_code, street)
                alone = "" if asked or not found_sites.sites_known else only_fit(found_sites.pool, fits)   # when the locations cannot be read, the page shows the list, as it does when the register cannot be asked
                if alone and not or_else(lambda: stands_alone(alone, found_sites, fits, everyone_by_that_name(search_backend, business_name), places_backend.middles, business_name, city, zip_code, street), False):
                    alone = ""                                     # when the register cannot be asked, the page shows the list, which claims less
                at_address = None if short.candidates else address_after_no_name(search_backend, street, city)   # question Q153: the name found nobody, so the address in the note is tried
                at, shown, left_out, companies = locations_at(places_backend, street, city, zip_code, extracted.unit) if at_address is not None else (AtAddress(), {}, [], {})
                # Leg K1: the licenses of the companies ON the list, five at most. The companies named under it get none read.
                # A read that fails costs the cards their license line and nothing else: a missing line is never a finding,
                # and a search that worked must not turn into "unavailable" for it. Only the kind of error is logged.
                on = today()
                try:
                    licenses = {found.company.document_number: report_backend.licenses(found.company.document_number, on) for found in short.candidates}
                except Exception as error:
                    log.warning("the license read failed: %s", type(error).__name__)
                    licenses = {}
                # What each company on the list is, in one sentence (descriptions.py). A read that fails costs the cards that line and nothing else.
                about = {number: or_else(lambda: about_company(
                    places_backend, found.company, report_backend.trade_names(number, on), licenses.get(number, []), on,
                    found.trade_name.trade_name if trade_name_evidence(found) else "",
                ), {}) for found in short.candidates if (number := found.company.document_number)}
                # A street can stand on the second address line, which the search doesn't read (decision d47). A failed read costs only this comparison.
                chain = None if asked or not short.candidates else or_else(lambda: chain_box(search_backend, places_backend, business_name, city, street, [found.company for found in found_sites.pool]), None)   # decision d67. Asked behind the others, so that a failure costs the page this box alone
                second_lines = {} if not street else or_else(lambda: {number: full.principal_address_2 for found in short.candidates if (full := report_backend.company(number := found.company.document_number))}, {})
        except Exception as error:          # the database cannot be reached, or the search took too long
            log.warning("the search failed: %s", type(error).__name__)
            if asked:                       # the question needs no database
                return ask()
            message = site_text.LIMIT_TIME if isinstance(error, limits.SearchTookTooLong) else wording.SEARCH_UNAVAILABLE
            return page(request, "message.html", status=503, heading=wording.SEARCH_HEADING, message=message, words_read=wording.words_read(business_name, city, street_line, zip_code), form=True)
        typed = wording.name_typed(business_name, city, street, zip_code)
        words = wording.words_read(business_name, city, street_line, zip_code)
        read_as = wording.READ_AS.format(fields=", ".join(typed))
        no_company = found_sites.without_a_company[:MOST_WITHOUT_A_COMPANY]
        without_a_company = finding(lambda: [site_for_page(site, typed_zip=zip_code) for site in no_company], [])
        more_without_a_company = more_locations_text(len(found_sites.without_a_company) - len(no_company), found_sites.all_named)
        if not short.candidates:
            not_read = "" if at.sites_known else wording.LOCATIONS_NOT_READ      # only the read of the typed address failed: what the name search says is whole
            if missed:                      # before every page below, because each of them says that the name found no company, and so would the reports opened from it
                return page(request, "message.html", status=503, heading=wording.SEARCH_HEADING, message=wording.SEARCH_UNFINISHED, read_as=read_as, words_read=words, form=True)
            if at_address is not None and (at_address.active or at.in_unit or at.others):
                return address_page(request, at_address, at, shown, left_out, companies, street, city, zip_code, words, name_found_nobody=wording.address_tried_text(bool(zip_code and at_address.active)), typed=typed,   # the ZIP code: a location was compared with it
                                    name_not_found=business_name)
            if without_a_company:
                return page(request, "message.html", heading=wording.SEARCH_HEADING, message=wording.NO_COMPANY_FOUND_BUT_LOCATIONS if len(found_sites.without_a_company) > 1 else wording.NO_COMPANY_FOUND_BUT_LOCATION, read_as=read_as, words_read=words, form=True, without_a_company=without_a_company,
                            more_without_a_company=more_without_a_company, counts=left_out, not_read=not_read)
            if not_read and not at_address.too_many:
                return page(request, "message.html", status=503, heading=wording.SEARCH_HEADING, message=wording.SEARCH_UNFINISHED, read_as=read_as, words_read=words, form=True)
            message = wording.nobody_found_text(at_address is not None, at_address is not None and at_address.too_many, bool(city))
            return page(request, "message.html", heading=wording.SEARCH_HEADING, message=message, read_as=read_as, words_read=words, form=True, counts=left_out, not_read=not_read)

        listed = [replace(found, company=replace(found.company, principal_address_2=second_lines.get(found.company.document_number))) for found in short.candidates]
        fits |= {found.company.document_number: on_second_line(fits[found.company.document_number], found, city, zip_code, street) for found in listed}
        if alone and or_else(lambda: another_on_second_line(alone, listed, found_sites, city, zip_code, street), False):
            alone = ""
        sites = {found.company.document_number: found_sites.sites.get(found.company.document_number, ()) for found in short.candidates}
        place_given = bool(city or zip_code)

        def labelled(shown):
            return shown.model_copy(update={"label": wording.MATCH_LABELS[said[shown.document_number]]})

        def card(level, found):
            number = found.company.document_number
            made = labelled(with_licenses(candidate_for_page(found, level, short.city_given, on=on), licenses.get(number, []), on))
            made = or_else(lambda: with_locations(made, sites[number], business_name, zip_code, place_given, found_sites.measured_from, found_sites.all_read, found.zip_match, place_compared(city, zip_code, street), city, street), made)
            if compared:                    # a street with no house number, and no city or ZIP code beside it, is no place to compare
                made = or_else(lambda: with_difference(made, found_sites, found, fits[number], city, zip_code, street), made)
            if compared and said[number][1] is not False:       # when nothing agrees with the typed place, the label and the report's caution say so
                made = or_else(lambda: with_other_zip(made, found_sites, found, zip_code), made)
            return explained(made, found)

        def explained(made, found):         # why it is on the list, from the same comparison as its label
            return or_else(lambda: with_reasons(made, found, fits[found.company.document_number], business_name, compared, city, bool(zip_code)), made)

        def described(made):                # what the company is, once the card's own names are settled
            sites = made.sites
            in_front = sites and (sites.choices or sites.first and (sites.first,)) or ()
            return made.model_copy(update={"about": about_beside(about[made.document_number].get("about"), made.trade_name or sites and sites.trades_as,
                                                                     [site.name for site in in_front], [site.name for site in sites.others] if sites else ())})

        def by_registration(found):         # the registration whose place decided a label, as a Fact
            sentence = fits[found.company.document_number].by_registration
            return registration_fact(found.trade_name, sentence) if sentence else None

        def pages_of_the_box(brand_rows):
            """What the page of each row's location shows (decision d70)."""
            def why(shown, site):
                company, trade = shown.candidate.company, shown.candidate.trade_name
                if shown.tie == "record":
                    return (place_fact(next(record for record in site.records if record.document_number), wording.LOCATION_WHY_RECORD),)
                if shown.tie == "brand":
                    record = next(record for record in shown.site.records if record.document_number)
                    return (place_fact(record, wording.LOCATION_WHY_OTHER.format(street=wording.title_case(record.street))),)
                named = (registration_fact(trade, wording.LOCATION_WHY_TRADE_NAME.format(name=trade.trade_name)),) if trade else ()
                on_record, own = {record.zip5 for record in site.records if record.zip5}, shown.line.zip5
                other_zip = own and on_record and own not in on_record
                gave = wording.LOCATION_WHY_ADDRESS_ZIP.format(street=wording.THIS_STREET if has_care_of(company) else wording.title_case(shown.line.street), zip_code=own) if other_zip else wording.LOCATION_WHY_ADDRESS
                return (company_fact(company, gave), *named)

            pages = {}
            for row, site in zip(brand_rows["shops"] + brand_rows["more"], brand.shops):
                shown, several = companies_for(site, brand, found_sites)
                pages[row["at"]] = LocationPicked(
                    site=site_for_page(site, typed_zip=zip_code), tie=shown[-1].tie, several=several,
                    companies=tuple(CompanyAtLocation(document_number=one.candidate.company.document_number, at=row["at"] if one.tie == "record" else "", why=why(one, site)) for one in shown))
            return pages

        def picked_in_the_box(brand_rows):
            """How the company of each row was found, for a report that begins with that row's location. Some of them stand too far down for the list."""
            picked = {}
            for row, site in zip(brand_rows["shops"] + brand_rows["more"], brand.shops):
                if not (number := site.document_number):
                    continue
                found = brand.companies[number]
                label = wording.site_label(False, has_zip(site, zip_code), True, False, zip_code, found_sites.measured_from)   # the box holds no location that isn't in or near the typed place
                location = LocationInFront(label=label, site=site_for_page(site, typed_zip=zip_code))
                pill = identifications[number].trade_registration if number in identifications else ""     # the trade name on its card, when the list has one
                if pill and spelled(found.trade_name.trade_name) != spelled(business_name):     # FERNIX #202 and FERNIX 1 INVENTED can be another shop's name
                    pill = ""
                picked[f"{number}@{row['at']}"] = Identification(
                    business_name=business_name, city=city, zip_code=zip_code, registration_zip_agrees=found.trade_zip_agrees, level=match_level(found, short.city_given),
                    name_fits=True, place_fits=True, matched_at=location.site, evidence=tuple(evidence(found, short.city_given)),
                    found_by_registered_name=found.found_by_registered_name, location=location,
                    trade_registration=pill,
                )
            return picked

        # The label says that a place agrees only when one was typed: a street with its house number, a city or a ZIP code.
        compared = place_compared(city, zip_code, street)
        said = {}
        for found in (*listed, *short.not_shown):
            fit = fits[found.company.document_number]
            said[found.company.document_number] = (fit.name, place_that_fits(found_sites, found, fit, city, zip_code, street) if compared else None)
        # The labels are final here, so here the companies are grouped by them (decision d53), and the one that fits best goes first (decision d42).
        by_label = sorted(zip(short.levels, listed), key=lambda pair: label_group(said[pair[1].company.document_number], pair[1], business_name, city, street))
        in_order = sorted(by_label, key=lambda pair: pair[1].company.document_number != alone)
        cards = [card(level, found) for level, found in in_order]
        cards = [described(shown) for shown in cards]
        labels = [said[shown.document_number] for shown in cards]
        any_sites = any(shown.sites for shown in cards) or bool(without_a_company)
        in_zip = any(shown.sites and shown.sites.in_zip for shown in cards) or bool(without_a_company) and any(has_zip(site, zip_code) for site in no_company)
        # A chain whose shops in the typed city name no company stands in a box above the list, and the list keeps its order (decision d67).
        # When the list begins with a company that goes by the typed name, there is nothing to add.
        box = None if not chain or in_order[0][1].company.document_number in chain.by_that_name else or_else(lambda: box_for_page(chain, zip_code, on), None)
        if box:                             # its locations are in the box, so the section under the list leaves them out
            in_box = {record.place_id for site in chain.shops for record in site.records}
            apart = [site for site in found_sites.without_a_company if not in_box & {record.place_id for record in site.records}]
            without_a_company = or_else(lambda: [site_for_page(site, typed_zip=zip_code) for site in apart[:MOST_WITHOUT_A_COMPANY]], [])
            more_without_a_company = more_locations_text(len(apart) - len(without_a_company), found_sites.all_named)
            any_sites, in_zip = True, in_zip or any(has_zip(site, zip_code) for site in chain.shops)
        # A brand whose locations near the typed place belong to other companies than the list begins with. The list keeps its order here too (decision d69).
        first = in_order[0][1]
        brand = None if asked or box else or_else(lambda: brand_box(found_sites, business_name, zip_code, street, first, bool(alone)), None)
        brand_rows = brand and or_else(lambda: brand_box_for_page(brand, zip_code, found_sites.measured_from), None)
        near_by = found_sites.measured_from == zip_code and any(site.near for site in (*(found[0] for found in sites.values() if found), *no_company))   # near the ZIP code itself, not near a city typed with it
        identifications = {}
        for (level, found), shown, label in zip(in_order, cards, labels):
            identifications[found.company.document_number] = Identification(
                business_name=business_name, city=city, zip_code=zip_code, registration_zip_agrees=found.trade_zip_agrees, street=street, level=level,
                name_fits=label[0], place_fits=label[1], different=shown.different, different_zip=shown.different_zip, matched_by=by_registration(found),
                matched_at=or_else(lambda: site_for_page(site, typed_zip=zip_code), None) if (site := fits[found.company.document_number].site) else None,
                evidence=tuple(evidence(found, short.city_given)), tied_others=labels.count(label) - 1,
                found_by_registered_name=found.found_by_registered_name,
                location=location_in_front(shown),
                trade_registration=found.trade_name.registration_number if shown.trade_name else "",   # the report has the pill of the card
            )
            for at, location in chosen_locations(shown).items():   # the card asks which location is meant: each answer has a report of its own (decision d64)
                identifications[f"{found.company.document_number}@{at}"] = identifications[found.company.document_number].model_copy(
                    update={"location": location} | ({"matched_at": location.site} if identifications[found.company.document_number].matched_at else {}))
        location_pages = {}
        if brand_rows and (made := or_else(lambda: (picked_in_the_box(brand_rows), pages_of_the_box(brand_rows)), None)):
            picked, location_pages = made
            identifications |= picked
            in_box = {record.place_id for site in brand.shops[:MOST_BRAND_SHOPS] for record in site.records}
            apart = [site for site in found_sites.without_a_company if not in_box & {record.place_id for record in site.records}]
            without_a_company = or_else(lambda: [site_for_page(site, typed_zip=zip_code) for site in apart[:MOST_WITHOUT_A_COMPANY]], [])
            more_without_a_company = more_locations_text(len(apart) - len(without_a_company), found_sites.all_named)
            any_sites, near_by = True, near_by or bool(zip_code)     # every location in the box is in or near the typed ZIP code
        else:
            brand_rows = None               # a row whose report could not be prepared would open the wrong one
        no_zip = wording.no_zip_text(zip_code, in_zip or near_by or any(has_zip_code(found, zip_code) for found in short.candidates), any_sites,
                                     any(shown.sites for shown in cards) and all(shown.sites.nearest for shown in cards if shown.sites))   # question Q105: a typed ZIP code that nobody on the list has
        # The page says it once: on the card when one company stands by itself, and above the list when there are more. The reports have their own line either way.
        if no_zip and (alone and not brand_rows or len(cards) == 1) and cards[0].different_zip:
            no_zip = ""
        elif no_zip:
            cards = [shown.model_copy(update={"different_zip": None}) for shown in cards]
        return list_page(
            request, "shortlist.html", identifications, location_pages, box=box, brand=brand_rows,
            words_read=words,
            alone=bool(alone) and not (box or brand_rows), candidates=cards, any_sites=any_sites, without_a_company=without_a_company, more_without_a_company=more_without_a_company,
            place_hint=more if asked and (more := wording.maybe_more_text(len(found_sites.pool) > len(cards), place_given)) else wording.SITES_HINT if not (place_given or box) and any(shown.sites and shown.sites.others for shown in cards) else wording.PLACE_HINT if not (compared or alone or asked or box) and len(cards) > 1 else "",
            question=wording.count_text(len(cards), wording.MAYBE_ITS_NAME_ONE, wording.MAYBE_ITS_NAME_MANY) if asked else "",
            tie="" if alone or asked else wording.label_tie_text(labels),   # rule W7. The question already asks which one is meant
            no_zip=no_zip, not_read="" if asked or found_sites.sites_known else wording.LOCATIONS_NOT_READ,   # under the question no location adds a company
            search_order=wording.page_order_text(labels, moved_up=bool(alone) and in_order[0][1] is not listed[0]),   # rule S12: said once, in the fold, when a company that agrees with less stands above one that agrees with more
            you_typed=wording.YOU_TYPED.format(fields=wording.joined(typed)),
            not_shown_line=wording.more_namesakes_text(short.tied_not_shown, short.city_given),
            not_shown=[explained(labelled(candidate_for_page(found, "Strong", short.city_given, with_street=False, on=on)), found) for found in short.not_shown],   # only a Strong candidate is ever in not_shown. No street: these cannot be picked (Q140)
        )

    @app.get("/results/{code}")
    def results(request: Request, code: str):
        """A list of companies that a search made less than an hour ago. No model call and no database: it is the page as it was made."""
        kept = picks.page(code)
        if not kept:                        # an hour has passed, the app was restarted, or there never was such a list
            return page(request, "message.html", status=404, heading=wording.SEARCH_HEADING, message=wording.RESULTS_GONE, form=True)
        return HTMLResponse(kept)

    @app.get("/company/{document_number}")
    def company(request: Request, document_number: str):
        """The report for one company. The `from` part of the address is a random token from a shortlist, or absent."""
        at = request.query_params.get("at")   # which location of an address page. Without one, the company itself was picked
        identification = picks.get(request.query_params.get("from"), f"{document_number}@{at}" if at else document_number)
        try:
            with open_backends() as (_, report_backend, places_backend):
                report = ReportBuilder(report_backend, today).build(document_number, identification)
                report = report.model_copy(update={"sites": or_else(lambda: sites_in_report(places_backend, report.document_number, identification), None)})

                def about():
                    on, trade_name = today(), report.head_trade_name
                    said = about_company(places_backend, report_backend.company(document_number), report_backend.trade_names(document_number, on),
                                         report_backend.licenses(document_number, on), on, trade_name.text if trade_name else "").get("about")
                    location, listed = report.location, report.sites
                    return {"about": about_beside(said, trade_name or location and location.trades_as,
                                                  [location.site.name] if location else (), [site.name for site in listed.first + listed.others] if listed else ())}
                report = report.model_copy(update=or_else(about, {}))
        except CompanyNotFound:             # not the shape of a document number, or no such company: a plain 404
            return page(request, "message.html", status=404, heading=wording.NOT_FOUND_HEADING, message=wording.NOT_FOUND, form=False)
        except Exception as error:          # the database cannot be reached, or no source may be shown
            log.warning("the report failed: %s", type(error).__name__)
            return page(request, "message.html", status=503, heading=wording.SEARCH_HEADING, message=wording.REPORT_UNAVAILABLE, form=False)
        return page(request, "report.html", report=report, day=wording.day_text, long_day=wording.long_day_text, from_results=identification is not None)

    @app.get("/location")
    def location(request: Request):
        """The page of one location of a list: where it is, and the companies on record for it (decision d70). It needs the list's token, so it opens no other location."""
        token, at = request.query_params.get("from"), request.query_params.get("at")
        picked = picks.location(token, at)
        if not picked:                      # an hour has passed, the app was restarted, or there never was such a list
            return page(request, "message.html", status=404, heading=wording.SEARCH_HEADING, message=wording.LOCATION_GONE, form=True)
        try:
            with open_backends() as (_, report_backend, _):
                builder = ReportBuilder(report_backend, today)
                companies = [(one, builder.build(one.document_number, None)) for one in picked.companies]
        except Exception as error:          # the database cannot be reached, or no source may be shown
            log.warning("the page of a location failed: %s", type(error).__name__)
            return page(request, "message.html", status=503, heading=wording.SEARCH_HEADING, message=wording.REPORT_UNAVAILABLE, form=False)
        return page(request, "location.html", picked=picked, companies=companies, token=token, long_day=wording.long_day_text)

    app.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")
    return app


def other_machines_allowed(setting: str | None) -> bool:
    """True only when the setting is exactly "yes". Anything else, a typing mistake included, keeps the app to this machine (rule W8: it fails closed)."""
    return setting == "yes"


def public_mode(setting: str | None) -> bool:
    """True only when APP_PUBLIC is exactly "yes" (decision d37). Anything else keeps the access code (rule W8: it fails closed)."""
    return setting == "yes"


def create_app_from_environment() -> FastAPI:
    """The real app: the Claude API for the extraction step, Postgres for the three backends, the access code from the environment.

    One more setting, for the day Andres opens the app on his phone: APP_ALLOW_OTHER_MACHINES.
    Unset, the app answers this Mac only. Set to exactly "yes", it also answers other machines,
    and uvicorn then has to be started with --host 0.0.0.0 as well. The access code still
    guards every page. Over plain http on a home network the code travels unencrypted, which is
    acceptable for a few minutes of testing and is not a way to host the app.
    """
    import os                               # reads APP_ACCESS_CODE and the optional DATUM_PG_DSN

    import anthropic                        # the Claude API client
    import psycopg                          # the Postgres driver

    from datum.extract_two import extract_note   # importing it loads the local secrets file into the environment, so it comes BEFORE the code is read

    access_code = os.environ.get("APP_ACCESS_CODE", "")
    dsn = os.environ.get("DATUM_PG_DSN", "dbname=datum_dev")
    claude = anthropic.Anthropic()          # reads ANTHROPIC_API_KEY

    # prepare_threshold: a question is planned for its own values each time. A plan kept for "any name" can be a slow one for this name.
    # tcp_user_timeout: when the database's machine is gone without a word, a kept connection says so after 5 seconds and not after 15 minutes.
    open_backends = Helpers(Connections(lambda: psycopg.connect(dsn, prepare_threshold=None, connect_timeout=5, tcp_user_timeout=5000))).open_backends

    local_only = not other_machines_allowed(os.environ.get("APP_ALLOW_OTHER_MACHINES"))
    caps = limits.caps_from(limits.settings_from_environment(os.environ))   # read before the app is built, so a bad setting stops the start
    public = public_mode(os.environ.get("APP_PUBLIC"))
    return create_app(access_code, lambda note: extract_note(claude, note), open_backends,
                      local_only=local_only, caps=caps, public=public)


_app: FastAPI | None = None                 # the real app, built the first time something asks for it


def __getattr__(name: str):
    """Python calls this when code asks this module for a name it does not have.

    `uvicorn datum.web.app:app` asks for `app`. Building it only then, and not when the file
    is imported, means a test can import create_app without an access code or an API key,
    while the real start still fails at once when APP_ACCESS_CODE is missing.
    """
    global _app
    if name == "app":
        if _app is None:
            _app = create_app_from_environment()
        return _app
    raise AttributeError(name)
