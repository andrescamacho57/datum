"""preview_pages.py: every page state of the web app, rendered from stand-ins and saved as screenshots (leg E1).

Why it exists: a page's look can only be judged by looking at it, and most page states are
hard to reach by hand (a tie, an address with fifty companies, a search that is down). This
script builds each state from the same invented fixture companies the tests use, so it needs
no API key, no database and no network, and then photographs each one at the widths of a phone
zoomed to 150%, a phone, a tablet and a laptop, in the light and in the dark theme.

    python scripts/preview_pages.py                 # screenshots under data/screens/e1/after/
    python scripts/preview_pages.py --label round1  # ... under data/screens/e1/round1/
    python scripts/preview_pages.py --no-shots      # render and check the pages, take no screenshot

Run it from the repo's root with the virtual environment active. The screenshots need
Playwright (a library that drives a real browser), which is a development tool and is NOT in
requirements.txt: `pip install playwright`. It drives the Google Chrome already on the Mac,
so nothing else is downloaded. Without Playwright the script still renders every page, saves
the HTML and says that no screenshot was taken.

It has two halves, and tests/test_preview_pages.py imports the first one:
    page_states()   every state as (name, what it shows, status, html). Pure Python, no browser.
    main()          the browser half: screenshots, seven measurements of each page (sideways
                    overflow, a word of the header cut in two, a header that takes two rows
                    where one has room, a header or a landscape that stops short of an edge of
                    the window, tap targets under 44 pixels, requests to another site, and
                    whether every match level and inactive mark is drawn the same way), the
                    Search button while a search waits for its answer, with scripts on and off,
                    and each report as a PDF, to count the sheets of paper it prints on.

data/ is git-ignored, so no screenshot is ever committed.
"""

import argparse                             # reads --label, --out and --no-shots from the command line
import json                                 # the measurements are saved as one JSON file beside the screenshots
import re                                   # finds a report's link on a shortlist, and the colors in the style sheet
import sys                                  # the import path, and the exit status
from contextlib import contextmanager       # turns a function with one `yield` into something to open with `with`
from dataclasses import dataclass, replace  # one small record per page state, and a copy of a company with fields changed
from datetime import date                   # the date on record of one invented company
from pathlib import Path                    # file paths

ROOT = Path(__file__).resolve().parent.parent
for folder in (ROOT / "src", ROOT / "tests"):   # the app lives in src/, and the fixture reader in tests/
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

from fastapi.testclient import TestClient   # noqa: E402  calls the app in this process: no server, no port

import report_fixtures as fx                # noqa: E402  tests/report_fixtures.py: the invented companies, flags and sources
from datum.places import FakePlaces   # noqa: E402
from datum.report_builder import FakeReportBackend   # noqa: E402
from datum.search import FakeBackend        # noqa: E402
from datum.web.app import create_app        # noqa: E402

STATIC = ROOT / "src" / "datum" / "web" / "static"
CODE = "a-throwaway-code-for-previews"      # not a secret: the app is never served, it is only called inside this process
WIDTHS = (240, 390, 768, 1280)              # a phone zoomed to 150%, a phone, a tablet held upright and a laptop, in CSS pixels
SCHEMES = ("light", "dark")
THREE_SHEETS = ("17b_report_with_locations", "21c_report_the_one_picked")     # the reports with flags and a list of locations. Every other report has to fit on two sheets, as the brief asks
MIN_TAP = 44                                # the smallest side of something a thumb is meant to tap, in CSS pixels
PREVIEW_HOST = "https://datum.preview"      # a made-up address. The browser's requests for it are answered from memory, never sent


@dataclass(frozen=True)
class State:
    name: str                               # also the screenshot's file name
    shows: str                              # one line for the leg report and the index page
    status: int
    html: str


def client(companies=None, fields=None, failing_extract=False, places=None):
    """A signed-in browser stand-in for an app built from fakes. `fields` is what the extraction step returns for any note."""
    companies = fx.load_companies() if companies is None else companies
    fields = fields or {"business_name": "Invented Air Conditioning", "city": "Boynton Beach", "street": "", "is_specific": True}
    search_backend = FakeBackend(companies)

    def extract(note):
        if failing_extract:
            raise ConnectionError("the extraction step cannot be reached")
        return dict(fields)

    @contextmanager
    def open_backends():
        yield search_backend, FakeReportBackend(companies, fx.load_flags(), fx.load_sources()), places or FakePlaces()

    browser = TestClient(create_app(CODE, extract, open_backends, today=lambda: fx.BUILT_ON), client=("127.0.0.1", 50000))   # it follows a search to its list, as a browser does
    browser.auth = ("preview", CODE)
    return browser


def company(document_number):
    return next(c for c in fx.load_companies() if c.document_number == document_number)


def at_one_address(active, inactive):
    """Invented companies whose principal address is 8586 Palm Pkwy, an address already in pipeline/seeds/test_set.csv."""
    base = company(fx.NO_FLAG_COMPANY)
    spellings = ("8586 PALM PKWY", "8586 PALM PARKWAY", "8586 Palm Pkwy.")
    rows = [replace(base, document_number=f"T260000002{n:02d}", entity_name=f"INVENTED PIZZA {n} LLC", name_key=f"INVENTED PIZZA {n} LLC",
                    status_code="A", principal_address_1=spellings[n % 3], principal_city="ORLANDO", principal_zip="32836") for n in range(active)]
    rows += [replace(base, document_number=f"T260000003{n:02d}", entity_name=f"INVENTED TILE {n} INC", name_key=f"INVENTED TILE {n} INC",
                     status_code="I", principal_address_1=spellings[(n + 1) % 3], principal_city="ORLANDO", principal_zip="32836") for n in range(inactive)]
    return fx.load_companies() + rows


BY_ADDRESS = {"business_name": "<UNKNOWN>", "city": "", "street": "8586 palm pwwy", "is_specific": False}
ANOTHER_STREET = {"business_name": "Invented Air Conditioning", "city": "Boynton Beach", "street": "950 Palm Rd", "is_specific": True}
ACME = {"business_name": "Acme Roofing", "city": "Jacksonville", "street": "", "is_specific": True}


def out_of_level_order():
    """Five invented companies whose levels come out Possible, Possible, Likely, Possible, Likely in rank order (the fixture of rule S12's test)."""
    rows = (("ACME ROOFING AND SIDING INC", "TAMPA"), ("ACME ROOFERS INC", "JACKSONVILLE"), ("ACME RAFTERS INC", "JACKSONVILLE"),
            ("ACME ROOFINGS JACKSONVILLE", "TAMPA"), ("ACME ROOFING OF TAMPA INC", "TAMPA"))
    return [replace(company(fx.NO_FLAG_COMPANY), document_number=f"T2600000020{n}", entity_name=name, name_key=name, principal_city=city)
            for n, (name, city) in enumerate(rows, start=1)]


def locations(number):
    """Thirty invented locations of one company: a store that two records list, and the others farther and farther south of it."""
    return [fx.a_location("9001", "INVENTED AIR #1", number, unit="8"), fx.a_location("tax-1", "INVENTED AIR CONDITIONING INC", number, unit="8")] + [
        fx.a_location(str(9001 + n), f"INVENTED AIR #{n + 1}", number, f"{100 + n} INVENTED AVE", zip5="33101", city="MIAMI", at=(26.5 - n / 100, -80.07)) for n in range(1, 30)]


MIDDLES = {"33426": (26.53, -80.08)}        # the middle of the one ZIP code the invented notes give


def tied_pair():
    """Two invented companies with one name in one city, which the search rates Strong and calls a tie (rule W7)."""
    twin = replace(company(fx.NO_FLAG_COMPANY), entity_name="INVENTED AIR CONDITIONING INC", name_key="INVENTED AIR CONDITIONING INC", principal_city="BOYNTON BEACH")
    return [company(fx.LIEN_COMPANY), twin]


def search(browser, note="a note"):
    return browser.post("/search", data={"note": note})


def report_from_shortlist(browser, document_number):
    """The report as a contractor reaches it: from a shortlist's link, so its last lines say how the company was identified."""
    link = re.search(rf'href="(/company/{document_number}\?from=[^"]+)"', search(browser).text).group(1)
    return browser.get(link)


def page_states() -> list[State]:
    """Every page state the app can show, built from the fixtures. No API call and no database."""
    made = []

    def add(name, shows, answer):
        made.append(State(name, shows, answer.status_code, answer.text))

    add("01_home", "The home page: the search box in its hero, and the sections that say what Datum is", client().get("/"))
    add("02_shortlist_tie", "A shortlist whose two companies tie at the level Strong", search(client(companies=tied_pair())))
    add("03_shortlist_rank_order", "A shortlist in search order, with the sentence of rule S12 under it", search(client(companies=out_of_level_order(), fields=ACME)))
    add("04_shortlist_mixed", "A shortlist of five: one that fits the name and the city, and an inactive company and three others behind the tap", search(client()))
    add("04b_shortlist_another_street", "A company whose street on record is not the typed one: the card shows both", search(client(fields=ANOTHER_STREET)))
    add("05_address_results", "An address search that lists three active companies and counts one inactive one", search(client(companies=at_one_address(3, 1), fields=BY_ADDRESS)))
    add("06_address_only_inactive", "An address where only inactive companies match", search(client(companies=at_one_address(0, 2), fields=BY_ADDRESS)))
    add("07_address_too_many", "An address with too many companies to list", search(client(companies=at_one_address(40, 11), fields=BY_ADDRESS)))
    add("08_address_not_found", "An address that no company matches", search(client(fields=BY_ADDRESS)))
    add("09_ask_for_more", "A note that names no business", search(client(fields={"business_name": "", "city": "", "street": "race track rd", "is_specific": False})))
    add("09b_license_number", "A license number typed alone, with a link to the state's own search", search(client(), "CFC1234567"))
    add("10_search_unavailable", "The extraction step is down", search(client(failing_extract=True)))
    add("11_not_found", "An address of the app that names no page", client().get("/company/nonsense"))
    add("12_report_federal_lien", "A report with two federal lien flags", client().get("/company/" + fx.LIEN_COMPANY))
    add("13_report_inactive_license", "A report with an inactive license and a lien", client().get("/company/" + fx.LICENSE_COMPANY))
    add("14_report_inactive_company", "A report on a company that is inactive with the state", client().get("/company/" + fx.INACTIVE_COMPANY))
    add("15_report_new_company", "A report on a new company", client().get("/company/" + fx.NEW_COMPANY))
    add("15b_report_new_company_dated_ahead", "A new company whose date is later than the state's file",
        client(companies=[replace(c, file_date=date(2027, 1, 1)) if c.document_number == fx.NEW_COMPANY else c for c in fx.load_companies()]).get("/company/" + fx.NEW_COMPANY))
    add("16_report_no_flags", "A report with no flags", client().get("/company/" + fx.NO_FLAG_COMPANY))
    browser = client()
    add("17_report_from_shortlist", "A report opened from a shortlist, which says how its company was identified", report_from_shortlist(browser, fx.LIEN_COMPANY))
    add("17c_report_another_street", "A report whose street on record is not the typed one", report_from_shortlist(client(fields=ANOTHER_STREET), fx.LIEN_COMPANY))
    browser = client(fields={"business_name": "Invented Air Cooling", "city": "", "street": "", "is_specific": True})
    add("17b_report_with_locations", "A report opened from a card with thirty locations on record, the ones in the typed ZIP code first",
        report_from_shortlist(client(fields={"business_name": "Invented Air", "city": "", "street": "", "zip_code": "33426", "is_specific": True},
                                     places=FakePlaces(locations(fx.LIEN_COMPANY), fx.load_companies(), MIDDLES)), fx.LIEN_COMPANY))
    add("18_report_possible_match", "A report on a company whose name is only similar, with its caution", report_from_shortlist(browser, fx.LIEN_COMPANY))
    add("19_terms", "The terms of use, with Beta at the top", client().get("/terms"))
    add("20_privacy", "What the app keeps about a visit, and for how long", client().get("/privacy"))
    in_a_zip = {"business_name": "Invented Air", "city": "", "street": "", "is_specific": True, "zip_code": "33426"}
    companies = fx.load_companies()
    stores = FakePlaces(locations(fx.LIEN_COMPANY), companies, MIDDLES)
    add("21_shortlist_locations", "A company with its nearest location on record, for a typed ZIP code", search(client(fields=in_a_zip, places=stores)))
    several = FakePlaces(locations(fx.LIEN_COMPANY) + [fx.a_location(str(9200 + n), f"INVENTED AIR #{40 + n}", fx.LIEN_COMPANY, f"{n}00 INVENTED RD") for n in range(2, 7)], companies, MIDDLES)
    browser = client(fields=in_a_zip, places=several)
    add("21b_shortlist_which_one", "A company with six locations in the typed ZIP code: the card asks which one is meant", search(browser))
    link = re.search(r'<li><a href="([^"]+)"', search(browser).text).group(1).replace("&amp;", "&")
    add("21c_report_the_one_picked", "The report after one of those six was picked", browser.get(link))
    around = [fx.a_location("9301", "INVENTED AIR #51", fx.LIEN_COMPANY, "900 PALM BLVD UNIT 101", at=(26.53, -80.08)),
              fx.a_location("9302", "INVENTED AIR #52", fx.LIEN_COMPANY, "10490 ORANGE BLVD", zip5="33462", city="LANTANA", at=(26.58, -80.05)),
              fx.a_location("9303", "INVENTED AIR #53", fx.LIEN_COMPANY, "1490 COUNTY ROAD 220", zip5="33483", city="DELRAY BEACH", at=(26.46, -80.07))]
    far_away = [replace(place, latitude=25.77) for place in locations(fx.LIEN_COMPANY) if place.zip5 == "33101"]
    nearby = FakePlaces(around + far_away, companies, {"33435": (26.53, -80.06)})
    add("21d_shortlist_some_nearby", "A company with no location in the typed ZIP code: the card lists three nearby", search(client(fields={**in_a_zip, "zip_code": "33435"}, places=nearby)))
    add("22_shortlist_no_place", "A company's locations on record, all in a fold, when no place was typed", search(client(fields={**in_a_zip, "zip_code": ""}, places=stores)))
    plaza = {"business_name": "", "city": "", "street": "100 invented plaza #8", "is_specific": False}
    add("23_address_with_a_unit", "The businesses on record at a typed address, the typed unit first",
        search(client(fields=plaza, places=FakePlaces(locations(fx.LIEN_COMPANY) + [fx.a_location("9100", "INVENTED NAILS", unit="2")], companies))))
    gone = [replace(one, principal_address_1="100 INVENTED PLAZA", status_code="I") if one.document_number == fx.NO_FLAG_COMPANY else one for one in companies]
    add("23b_address_with_locations_only", "A typed address where no active company has its principal address: the business there first, and what was not found under it",
        search(client(companies=gone, fields={**plaza, "street": "100 invented plaza"}, places=FakePlaces([fx.a_location("tax-1", "INVENTED AIR CONDITIONING INC", fx.LIEN_COMPANY)], gone))))
    add("24_locations_without_a_company", "A name that no company has and a location on record does",
        search(client(companies=[], fields={**in_a_zip, "business_name": "Invented Nails"}, places=FakePlaces([fx.a_location("9100", "INVENTED NAILS")], [], MIDDLES))))
    chain = [replace(companies[0], document_number="F26000000001", entity_name="QUILLIX CORPORATION", name_key="QUILLIX CORPORATION", status_code="A", principal_city="BOSTON", principal_state="MA", principal_address_1="1 INVENTED SQ"),
             replace(companies[0], document_number="L26000000002", entity_name="TEAM QUILLIX FERN LLC", name_key="TEAM QUILLIX FERN LLC", status_code="A", principal_city="OCALA")]
    shops = [fx.a_location("9401", "THE QUILLIX CORPORATION", None, "970 INVENTED AVE", city="OCALA", zip5="34471"), fx.a_location("9402", "QUILLIX", None, "1770 INVENTED RD", city="OCALA", zip5="34474")]
    add("26_chain_box", "A chain whose locations in the typed city name no company: a box above the list",
        search(client(companies=chain, fields={"business_name": "Quillix", "city": "Ocala", "street": "", "is_specific": True}, places=FakePlaces(shops, chain, MIDDLES))))
    several = [replace(chain[0], document_number=number, entity_name=name, name_key=name, principal_city=town, principal_state="FL")
               for number, name, town in (("L26000000011", "TEAM FERNIX PAPER LLC", "ST JOHNS"), ("L26000000012", "FERNIX NORTH LLC", "JACKSONVILLE"), ("L26000000013", "FERNIX BEACH LLC", "JACKSONVILLE"))]
    shops = [fx.a_location("9501", "FERNIX #2", "L26000000013", "20 INVENTED AVE", city="PONTE VEDRA BEACH", zip5="32082", at=(30.11, -81.41)), fx.a_location("9502", "FERNIX", "L26000000012", "10 INVENTED RD", city="JACKSONVILLE", zip5="32223", at=(30.16, -81.63)),
             fx.a_location("9503", "FERNIX", None, "30 INVENTED RD", city="JACKSONVILLE", zip5="32223", at=(30.16, -81.63))]
    add("27_brand_box", "A brand that several companies run: its locations near the typed ZIP code in a box above the list",
        search(client(companies=several, fields={"business_name": "Fernix", "city": "", "zip_code": "32259", "street": "", "is_specific": True}, places=FakePlaces(shops, several, {"32259": (30.08, -81.58)}))))
    boxed = client(companies=several, fields={"business_name": "Fernix", "city": "", "zip_code": "32259", "street": "", "is_specific": True}, places=FakePlaces(shops, several, {"32259": (30.08, -81.58)}))
    rows = re.findall(r'href="(/location[^"]+)"', search(boxed).text)
    for name, what, link in (("28_location", "The page of one location of that box, with the company on record for it", rows[0]), ("29_location_open", "The same page when the record does not settle the company", rows[-1])):
        add(name, what, boxed.get(link.replace("&amp;", "&")))
    add("25_matching", "How Datum matches companies, the page behind the link in a list's fold", client().get("/matching"))
    return made


# --- Contrast: the numbers the leg report quotes ----------------------------------------------------

def luminance(color: str) -> float:
    """The relative luminance of a #rrggbb color, as WCAG 2.1 defines it (0 is black, 1 is white)."""
    parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [part / 12.92 if part <= 0.03928 else ((part + 0.055) / 1.055) ** 2.4 for part in parts]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(one: str, other: str) -> float:
    """The WCAG contrast ratio of two colors, from 1 (the same) to 21 (black on white). AA asks 4.5 for text."""
    light, dark = sorted((luminance(one), luminance(other)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def theme_colors(css: str) -> dict[str, dict[str, str]]:
    """The color variables of the style sheet, per theme: {"light": {"--ink": "#1c2b36", ...}, "dark": {...}}.

    The light theme is the first `:root` block, and the dark theme is the `:root` block inside
    `@media (prefers-color-scheme: dark)`. A variable the dark block does not set keeps its light value.
    """
    def colors(block: str) -> dict[str, str]:
        return {name: value.lower() for name, value in re.findall(r"(--[a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{6})\s*;", block)}

    light_block = re.search(r":root\s*\{(.*?)\}", css, flags=re.DOTALL)
    if not light_block:
        return {}
    light = colors(light_block.group(1))
    own_dark = dark_colors(css)
    if not own_dark:                        # no dark block was found. Returning the light colors as "dark" would report contrast that nobody measured
        return {"light": light}
    return {"light": light, "dark": {**light, **own_dark}}


def dark_colors(css: str) -> dict[str, str]:
    """The color variables the dark theme sets ITSELF, in the six-digit form. Empty when the sheet has no dark block this function can read."""
    dark_block = re.search(r"@media\s*\(prefers-color-scheme:\s*dark\)\s*\{\s*:root\s*\{(.*?)\}", css, flags=re.DOTALL)
    if not dark_block:
        return {}
    return {name: value.lower() for name, value in re.findall(r"(--[a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{6})\s*;", dark_block.group(1))}


TEXT_PAIRS = (                              # (what it is, the text's variable, the background's variable)
    ("main text on the page", "--ink", "--paper"),
    ("main text on a card", "--ink", "--surface"),
    ("text in the search box", "--ink", "--field"),   # since leg H1 the box has a color of its own, so what is typed into it is measured too
    ("quiet text on the page", "--muted", "--paper"),
    ("quiet text on a card", "--muted", "--surface"),
    ("a link on the page", "--link", "--paper"),
    ("a link on a card", "--link", "--surface"),
    ("a trade name in its pill, and the tag of an active company", "--ink", "--chip"),   # the soft teal behind text (Dec 18, 2026)
    ("the small label in the pill", "--chip-muted", "--chip"),
    ("the button's label", "--on-accent", "--accent"),
    ("text on the summary panel", "--panel-ink", "--panel"),
    ("quiet text on the summary panel", "--panel-muted", "--panel"),
    ("a link on the summary panel", "--panel-link", "--panel"),
)


def contrast_table(css: str) -> list[tuple[str, str, str, str, float]]:
    """Each text and background pair of the style sheet with its contrast ratio: (theme, what, text, background, ratio)."""
    rows = []
    for theme, colors in theme_colors(css).items():
        for what, text, background in TEXT_PAIRS:
            if text in colors and background in colors:
                rows.append((theme, what, colors[text], colors[background], round(contrast(colors[text], colors[background]), 2)))
    return rows


# --- The browser half ---------------------------------------------------------------------------------

MEASURE = """
() => {
  const visible = (el) => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const small = [...document.querySelectorAll('a, button, input, summary')].filter(visible)
    .map((el) => { const r = el.getBoundingClientRect(); return {tag: el.tagName.toLowerCase(), text: (el.innerText || el.name || '').trim().slice(0, 60), width: Math.round(r.width), height: Math.round(r.height)}; })
    .filter((item) => item.height < MIN_TAP || item.width < MIN_TAP);
  const wide = [...document.querySelectorAll('body *')].filter(visible)
    .filter((el) => el.getBoundingClientRect().right > window.innerWidth + 0.5)
    .map((el) => el.tagName.toLowerCase() + (el.className ? '.' + el.className : '')).slice(0, 8);
  const look = (el) => { const s = getComputedStyle(el); return LOOK.map((name) => s[name]).join(' | '); };
  const labels = [...document.querySelectorAll('.tag:not(.soft)')].filter(visible).map(look);
  const cut = [];
  const texts = document.createTreeWalker(document.querySelector('.site-header'), NodeFilter.SHOW_TEXT);
  while (texts.nextNode()) {
    for (const word of texts.currentNode.data.matchAll(/[^ \\n]+/g)) {
      const range = document.createRange();
      range.setStart(texts.currentNode, word.index);
      range.setEnd(texts.currentNode, word.index + word[0].length);
      if (new Set([...range.getClientRects()].map((r) => Math.round(r.top))).size > 1) { cut.push(word[0]); }
    }
  }
  const box = (name) => document.querySelector(name)?.getBoundingClientRect();
  const under = box('.site-nav').top >= box('.brand-line').bottom;
  const short = ['.site-header .wrap', '.land'].filter((name) => box(name) && (box(name).left > 0 || box(name).right < document.documentElement.clientWidth));
  return {scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth, height: document.documentElement.scrollHeight, small, wide, cut, under, short,
          labels: labels.length, labelLooks: [...new Set(labels)]};
}
""".replace("MIN_TAP", str(MIN_TAP)).replace("LOOK", json.dumps([
    # 31 of the properties that make a label look the way it does, as the browser has worked each out for one element, whichever
    # rule it came from. It is a list and not everything: font-variant, transform and a background picture are not on it.
    "color", "backgroundColor", "borderTopColor", "borderRightColor", "borderBottomColor", "borderLeftColor", "borderTopWidth", "borderRightWidth",
    "borderBottomWidth", "borderLeftWidth", "borderTopStyle", "borderLeftStyle", "borderTopLeftRadius", "outlineStyle", "outlineColor", "outlineWidth",
    "boxShadow", "opacity", "filter", "fontFamily", "fontSize", "fontWeight", "fontStyle", "fontStretch", "textTransform", "letterSpacing",
    "textDecorationLine", "textShadow", "paddingTop", "paddingLeft", "lineHeight"]))

CONTENT_TYPES = {".css": "text/css", ".js": "text/javascript", ".woff2": "font/woff2", ".svg": "image/svg+xml", ".md": "text/markdown", ".txt": "text/plain"}


def shoot(states: list[State], out: Path) -> dict:
    """Photograph every state at each width and in each theme, and measure each page. Returns the measurements."""
    from playwright.sync_api import sync_playwright   # imported here, so the first half works without Playwright installed

    pages = {state.name: state for state in states}
    outside: list[str] = []                 # every request a page made to anything but the app itself. It must stay empty

    def answer(route):
        url = route.request.url
        if url.startswith(PREVIEW_HOST + "/state/"):
            state = pages[url.rsplit("/", 1)[1]]
            route.fulfill(status=state.status, content_type="text/html; charset=utf-8", body=state.html)
        elif url.startswith(PREVIEW_HOST + "/static/"):
            path = (STATIC / url[len(PREVIEW_HOST + "/static/"):]).resolve()
            if STATIC in path.parents and path.is_file():
                route.fulfill(status=200, content_type=CONTENT_TYPES.get(path.suffix, "application/octet-stream"), body=path.read_bytes())
            else:
                route.fulfill(status=404, body="")
        else:
            if not url.startswith(PREVIEW_HOST):
                outside.append(url)
            route.abort()                   # nothing ever leaves the machine

    searches: list[str] = []                # every search form a page really sent

    def answer_search(route):
        if route.request.method == "POST":  # the search form: answered with a shortlist, as the app would
            searches.append(route.request.url)
            route.fulfill(status=200, content_type="text/html; charset=utf-8", body=pages["04_shortlist_mixed"].html)
        else:
            route.abort()

    measured: dict = {"pages": {}, "sheets": {}, "search_button": {}, "outside_requests": outside}
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(channel="chrome")   # the Google Chrome that is already installed
        except Exception:
            browser = playwright.chromium.launch()                  # or Playwright's own browser, when `playwright install chromium` was run
        for width in WIDTHS:
            for scheme in SCHEMES:
                # Less motion is asked for, so the home page of leg H1 is photographed whole: with motion on, a section below the first
                # screen stays faded out until it is scrolled to, and a still picture of the full page would show it blank.
                context = browser.new_context(viewport={"width": width, "height": 844 if width < 600 else 800}, color_scheme=scheme, device_scale_factor=2 if width < 600 else 1,
                                              reduced_motion="reduce")
                context.route("**/*", answer)
                page = context.new_page()
                for state in states:
                    page.goto(f"{PREVIEW_HOST}/state/{state.name}")
                    page.evaluate("() => document.fonts.ready")   # wait for the fonts, so the picture is of the finished page
                    file = out / f"{state.name}_{width}_{scheme}.png"
                    page.screenshot(path=str(file), full_page=True)
                    measured["pages"][file.name] = page.evaluate(MEASURE)
                context.close()
        for scripts_on in (True, False):        # the Search button, with the app's script and with scripts switched off
            context = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, java_script_enabled=scripts_on)
            context.route("**/*", answer)
            context.route(PREVIEW_HOST + "/search", answer_search)
            page = context.new_page()
            seen = {}
            if scripts_on:
                # First the waiting state. A listener added here, after the app's own, stops the form from really leaving, so the page
                # stays as it is between the tap and the answer. It counts a tap only when the app's script let that tap through,
                # and the script must let every tap through: stopping a tap is not its job.
                page.goto(f"{PREVIEW_HOST}/state/01_home")
                page.evaluate("() => { window.taps = 0; window.addEventListener('submit', (e) => { if (!e.defaultPrevented) { window.taps += 1; } e.preventDefault(); }); }")
                page.locator("#note").fill("acme roofing jacksonville")
                page.locator("button").click()
                seen["label_while_waiting"] = page.locator("button").inner_text()
                seen["aria_busy_while_waiting"] = page.locator("button").get_attribute("aria-busy")
                page.screenshot(path=str(out / "01_home_searching_390_light.png"))
                page.locator("button").click()  # a second tap, as after a search that was stopped in the browser: the script must not block it
                seen["taps_let_through_of_two"] = page.evaluate("() => window.taps")
                seen["label_after_the_second_tap"] = page.locator("button").inner_text()
            page.goto(f"{PREVIEW_HOST}/state/01_home")   # then a real search, sent by the browser itself
            page.locator("#note").fill("acme roofing jacksonville")
            sent_before = len(searches)
            page.locator("button").click()
            page.wait_for_selector("article")   # the shortlist arrived
            seen["searches_sent"] = len(searches) - sent_before
            seen["page_after_the_answer"] = page.locator("h1").inner_text()
            measured["search_button"]["scripts on" if scripts_on else "scripts off"] = seen
            context.close()
        context = browser.new_context()         # paper: each report as a PDF on US Letter, to count the sheets the print layout needs
        context.route("**/*", answer)
        page = context.new_page()
        for state in states:
            if "_report_" in state.name:
                page.goto(f"{PREVIEW_HOST}/state/{state.name}")
                page.evaluate("() => document.fonts.ready")
                pdf = page.pdf(path=str(out / f"{state.name}.pdf"), format="Letter", print_background=False)
                measured["sheets"][f"{state.name}.pdf"] = len(re.findall(rb"/Type\s*/Page\b", pdf))   # one such mark per sheet in the file
        context.close()
        browser.close()
    return measured


def problems(measured: dict) -> list[str]:
    """What the measurements found, one line each. An empty list means nothing was found."""
    found = [f"a page asked for an address outside the app: {url}" for url in measured["outside_requests"]]
    for name, page in measured["pages"].items():
        if page["scrollWidth"] > page["innerWidth"]:
            found.append(f"{name}: the page is {page['scrollWidth']} pixels wide on a {page['innerWidth']}-pixel screen, past the edge: {', '.join(page['wide'])}")
        if page["cut"]:                     # one word of the header drawn on two lines, as "Conta" over "ct"
            found.append(f"{name}: the header cuts a word in two: {', '.join(page['cut'])}")
        if page["under"] and page["innerWidth"] >= 390:   # at 390 pixels and wider there is room for the name and the button on one row
            found.append(f"{name}: the header takes two rows")
        if page["short"]:                   # both are meant to run from edge to edge at every width
            found.append(f"{name}: this stops short of an edge of the window: {', '.join(page['short'])}")
        if len(page["labelLooks"]) > 1:     # a match level or "Inactive with the state" drawn differently from another outlined tag on the same page.
                                            # "Active with the state" is not read: it alone has the soft teal behind it (question Q146)
            found.append(f"{name}: the labels on this page are drawn in {len(page['labelLooks'])} different ways: {page['labelLooks']}")
        if "_390_" in name:                 # tap targets are a phone's concern. A mouse pointer needs no 44 pixels
            for item in page["small"]:
                found.append(f"{name}: a tap target of {item['width']} by {item['height']} pixels: <{item['tag']}> {item['text']!r}")
    on, off = measured["search_button"].get("scripts on"), measured["search_button"].get("scripts off")
    if on and (on["aria_busy_while_waiting"] != "true" or on["label_while_waiting"] == "Search" or on["taps_let_through_of_two"] != 2
               or on["label_after_the_second_tap"] != on["label_while_waiting"]):
        found.append(f"the Search button does not show that a search is running, or the script stopped a tap from sending the form: {on}")
    for mode, seen in (("on", on), ("off", off)):
        if seen and (seen["searches_sent"] != 1 or seen["page_after_the_answer"] not in ("Which company do you mean?", "Is this the company you mean?")):
            found.append(f"with scripts switched {mode}, a search did not go through: {seen}")
    for scheme in SCHEMES:                  # and the same look on every page of a theme, whatever the page and the width
        looks = {look for name, page in measured["pages"].items() if name.endswith(f"_{scheme}.png") for look in page["labelLooks"]}
        if len(looks) > 1:
            found.append(f"the labels are drawn in {len(looks)} different ways across the {scheme} pages: {sorted(looks)}")
    for name, sheets in measured["sheets"].items():
        if sheets > (3 if name.removesuffix(".pdf") in THREE_SHEETS else 2):
            found.append(f"{name}: the report prints on {sheets} sheets of paper")
    return found


def write_index(states: list[State], out: Path) -> None:
    """One page that shows every screenshot, so the whole set can be scrolled through in a browser."""
    rows = []
    for state in states:
        shots = "".join(f'<a href="{state.name}_{width}_{scheme}.png"><img loading="lazy" src="{state.name}_{width}_{scheme}.png" width="{180 if width < 600 else 420}"></a>'
                        for width in WIDTHS for scheme in SCHEMES)
        rows.append(f"<h2>{state.name}</h2><p>{state.shows} (status {state.status})</p><div>{shots}</div>")
    (out / "index.html").write_text("<!doctype html><meta charset=utf-8><title>Datum page previews</title>"
                                    "<style>body{font-family:system-ui;margin:2rem}img{border:1px solid #ccc;margin:0 .5rem .5rem 0;vertical-align:top}</style>"
                                    + "".join(rows))


def main() -> int:
    parser = argparse.ArgumentParser(description="Render every page state of the web app from fixtures and photograph each one.")
    parser.add_argument("--label", default="after", help="the folder under data/screens/e1/ to write to (default: after)")
    parser.add_argument("--out", default=None, help="another folder to write to, in place of data/screens/e1/<label>")
    parser.add_argument("--no-shots", action="store_true", help="render the pages and save their HTML, and take no screenshot")
    args = parser.parse_args()
    out = Path(args.out) if args.out else ROOT / "data" / "screens" / "e1" / args.label
    out.mkdir(parents=True, exist_ok=True)

    states = page_states()
    for state in states:
        (out / f"{state.name}.html").write_text(state.html)
    print(f"{len(states)} page states rendered to {out}")

    css = (STATIC / "datum.css").read_text()
    print(f"datum.css is {len(css.encode('utf-8'))} bytes")
    for theme, what, text, background, ratio in contrast_table(css):
        print(f"  contrast, {theme}: {what}: {text} on {background} = {ratio}:1 {'(AA)' if ratio >= 4.5 else '(BELOW AA)'}")

    if args.no_shots:
        return 0
    try:
        measured = shoot(states, out)
    except ImportError:
        print("🟡 Playwright is not installed, so no screenshot was taken. Install it with: pip install playwright")
        return 0
    (out / "checks.json").write_text(json.dumps(measured, indent=1))
    write_index(states, out)
    found = problems(measured)
    print(f"{len(measured['pages'])} screenshots saved. Open {out / 'index.html'} to see them all.")
    for scheme in SCHEMES:
        pages = [page for name, page in measured["pages"].items() if name.endswith(f"_{scheme}.png")]
        looks = {look for page in pages for look in page["labelLooks"]}
        print(f"  labels, {scheme}: {sum(page['labels'] for page in pages)} match levels and inactive marks compared, drawn in {len(looks)} way{'s' if len(looks) != 1 else ''}")
    for mode, seen in measured["search_button"].items():
        print(f"  the Search button, {mode}: {seen}")
    for name, sheets in measured["sheets"].items():
        print(f"  printed: {name} is {sheets} sheet{'s' if sheets != 1 else ''} of US Letter paper")
    print(f"{len(found)} problems measured" + (":" if found else "."))
    for line in found:
        print("  " + line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
