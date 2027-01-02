"""test_preview_pages.py: offline tests for scripts/preview_pages.py, which renders every page state of the web app from fixtures.

The script has two halves. The first builds each page state in plain Python, and this file
tests it. The second drives a browser to photograph the pages, and no test runs it, because
the suite starts no browser and makes no network call (CLAUDE.md rule 4).

Run from ~/datum:  pytest
"""

import re                                   # the banned words, as the start of a word
import sys                                  # the import path
from html.parser import HTMLParser          # reads a page the way a browser would, to get the text a person sees
from pathlib import Path                    # where the script is

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS) not in sys.path:            # scripts/ is not a package, so its folder goes on the import path
    sys.path.insert(0, str(SCRIPTS))

import preview_pages                        # noqa: E402  scripts/preview_pages.py

W4_WORDS = ("clean", "safe", "risky", "trustworthy", "reliable", "credit", "score", "recommend")   # typed out, not read from wording.py
BANNED = re.compile(r"\b(" + "|".join(W4_WORDS) + ")", re.IGNORECASE)

# The page states the leg E1 brief lists, each with the status its page answers with. A state the app
# answers with an empty 500 would be an error nobody foresaw, and this table would not hold it.
EXPECTED = {
    "01_home": 200, "02_shortlist_tie": 200, "03_shortlist_rank_order": 200, "04_shortlist_mixed": 200, "04b_shortlist_another_street": 200,
    "05_address_results": 200, "06_address_only_inactive": 200, "07_address_too_many": 200, "08_address_not_found": 200,
    "09_ask_for_more": 200, "09b_license_number": 200, "10_search_unavailable": 503, "11_not_found": 404,
    "12_report_federal_lien": 200, "13_report_inactive_license": 200, "14_report_inactive_company": 200,
    "15_report_new_company": 200, "15b_report_new_company_dated_ahead": 200, "16_report_no_flags": 200, "17_report_from_shortlist": 200, "17b_report_with_locations": 200, "17c_report_another_street": 200, "18_report_possible_match": 200,
    "19_terms": 200, "20_privacy": 200,
    "21_shortlist_locations": 200, "21b_shortlist_which_one": 200, "21c_report_the_one_picked": 200, "21d_shortlist_some_nearby": 200, "22_shortlist_no_place": 200, "23_address_with_a_unit": 200, "23b_address_with_locations_only": 200, "24_locations_without_a_company": 200, "26_chain_box": 200, "27_brand_box": 200, "28_location": 200, "29_location_open": 200,   # leg N2
    "25_matching": 200,
}


class Text(HTMLParser):
    """Collects the text a person would read on a page: everything between the tags."""

    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def seen(html: str) -> str:
    reader = Text()
    reader.feed(html)
    return " ".join(" ".join(reader.parts).split())


def test_every_page_state_renders_with_the_status_its_page_should_have_and_holds_no_banned_word():
    states = {state.name: state for state in preview_pages.page_states()}
    assert {name: state.status for name, state in states.items()} == EXPECTED   # an unforeseen error would answer 500, and a missing state is a missing key
    for name, state in states.items():
        text = seen(state.html)
        assert "</html>" in state.html and len(text) > 40, name            # a whole page, not the empty body of an error
        assert BANNED.findall(text) == [], (name, BANNED.findall(text))   # rule W4, on every state


def test_each_state_shows_the_thing_it_is_named_for():
    # A state that silently rendered some other page would still pass the test above, so each is read for the sentence that makes it that state.
    states = {state.name: state for state in preview_pages.page_states()}
    text = {name: seen(state.html) for name, state in states.items()}
    assert "<h1>Know who you're working for <span>before you take the job</span></h1>" in states["01_home"].html.replace("&#39;", "'")   # the home page of leg H1
    assert "<article" not in states["01_home"].html and "I read that as" not in text["01_home"]   # it shows no result, sample or real, and nothing read from a note
    assert 'class="callout"' not in states["01_home"].html and '<section class="hero" id="search">' in states["01_home"].html   # and no message box
    assert states["01_home"].html.count('<form method="post" action="/search">') == 1            # the search box in the hero is the real one, and the only one
    for page_name in ("09_ask_for_more", "10_search_unavailable"):
        assert "<h1>Check a company</h1>" in states[page_name].html and "Know who you" not in text[page_name]   # a message page keeps the plain heading and gets no home section
    assert "2 companies on this list match the name and the place you typed." in text["02_shortlist_tie"]
    assert "The list is in search order." in text["03_shortlist_rank_order"]
    assert "The street may be different. You typed 950 Palm Rd. The state has 1 Invented Way." in text["04b_shortlist_another_street"] and "Name and city match" in text["04b_shortlist_another_street"]
    assert "Inactive with the state" in text["04_shortlist_mixed"] and "Similar name" in text["04_shortlist_mixed"]
    assert "3 active companies match." in text["05_address_results"] and "1 inactive company also matches and is not listed." in text["05_address_results"]
    assert "No active company matches." in text["06_address_only_inactive"] and "Type the business's name to look for it" in text["06_address_only_inactive"]
    assert "too many companies to list them" in text["07_address_too_many"]
    assert "No company matches." in text["08_address_not_found"]
    assert "That describes a business but doesn't name one." in text["09_ask_for_more"]
    assert "That looks like a license number." in text["09b_license_number"] and '<p class="action"><a href="https://www.myfloridalicense.com/' in states["09b_license_number"].html
    assert "The search is unavailable right now, so no company is shown." in text["10_search_unavailable"]
    assert "Nothing was found at this address." in text["11_not_found"]
    assert "1 flag found in 3 sources checked. 1 closed lien is shown below." in text["12_report_federal_lien"]   # one open lien is counted, and the closed one is named (questions Q36 and Q101)
    assert states["12_report_federal_lien"].html.count("<article>") == 2 and states["12_report_federal_lien"].html.count("<h3>Florida Department of State federal lien filing") == 2
    assert "Florida DBPR license" not in text["12_report_federal_lien"]    # two liens and no license: state 13 is the one with a license
    assert "Florida DBPR license" in text["13_report_inactive_license"]
    assert "Inactive, on record since" in text["14_report_inactive_company"]
    assert "New company" in text["15_report_new_company"]
    assert "new company. The state lists Jan 1, 2027 as its date." in text["15b_report_new_company_dated_ahead"]
    assert "No flags found in the sources checked." in text["16_report_no_flags"]
    assert "The street may be different." in text["17c_report_another_street"]
    assert "chosen by the user from a shortlist." in text["17_report_from_shortlist"]
    assert "Trades as INVENTED AIR #1 In ZIP code 33426 100 Invented Plaza Unit 8" in text["21_shortlist_locations"] and "29 other Florida locations found on record" in text["21_shortlist_locations"]
    assert "30 Florida locations found on record" in text["22_shortlist_no_place"] and "Add a city or a ZIP code" in text["22_shortlist_no_place"]
    assert "Matches in unit 8 INVENTED AIR #1" in text["23_address_with_a_unit"] and "Other matching locations on record INVENTED NAILS" in text["23_address_with_a_unit"]
    assert "on record under" in text["24_locations_without_a_company"] and "under this name with no company named INVENTED NAILS" in text["24_locations_without_a_company"]
    assert "similar name" in text["18_report_possible_match"] and "Check that this is the company you mean." in text["18_report_possible_match"]


def test_the_contrast_ratio_is_the_one_wcag_defines():
    # Black on white is 21 to 1 and a color on itself is 1 to 1, by the definition in WCAG 2.1. #767676 on white is the well-known
    # color that just passes AA, at 4.54 to 1.
    assert round(preview_pages.contrast("#000000", "#ffffff"), 2) == 21.0
    assert preview_pages.contrast("#1c2b36", "#1c2b36") == 1.0
    assert round(preview_pages.contrast("#767676", "#ffffff"), 2) == 4.54


def test_a_cut_word_a_second_row_and_a_band_that_stops_short_are_problems_and_the_widths_where_they_showed_are_looked_at():
    # Until Dec 23, 2026 the home page's header cut its words in two in a window 640 to 887 pixels wide, as in "Conta" over "ct". Nobody
    # saw it, because the script looked at a phone's and a laptop's width only. The first repair kept every word whole and pushed a very
    # narrow page sideways, so a width where each of the two went wrong is looked at now. The browser half measures the pages and no
    # test runs it, so problems() is given a measurement here in the form that half returns.
    page = {"scrollWidth": 768, "innerWidth": 768, "wide": [], "small": [], "labelLooks": [], "cut": [], "under": False, "short": []}

    def found(**changed) -> list[str]:
        return preview_pages.problems({"outside_requests": [], "pages": {"01_home.png": page | changed}, "search_button": {}, "sheets": {}})

    assert found() == []
    assert found(cut=["Contact"]) == ["01_home.png: the header cuts a word in two: Contact"]
    assert found(under=True) == found(under=True, scrollWidth=390, innerWidth=390) == ["01_home.png: the header takes two rows"]
    assert found(under=True, scrollWidth=240, innerWidth=240) == []         # on a zoomed phone the name and the button have no room on one row
    assert found(short=[".land"]) == ["01_home.png: this stops short of an edge of the window: .land"]
    widths = preview_pages.WIDTHS
    assert min(widths) <= 240 and any(640 <= width < 888 for width in widths) and max(widths) > 1120   # the home page's header and landscape stood in a column 1,120 pixels wide


def test_only_a_report_with_a_list_of_locations_may_print_on_three_sheets():
    """The exception never matched, because the measured name ends in .pdf and the check looked for "_locations" at its end (ChatGPT's finding N02, Jan 2, 2027)."""
    def found(name: str, sheets: int) -> list[str]:
        return preview_pages.problems({"outside_requests": [], "pages": {}, "search_button": {}, "sheets": {f"{name}.pdf": sheets}})

    assert set(preview_pages.THREE_SHEETS) <= set(EXPECTED)
    for name in preview_pages.THREE_SHEETS:
        assert found(name, 3) == [] and found(name, 4) == [f"{name}.pdf: the report prints on 4 sheets of paper"]
    assert found("12_report_federal_lien", 2) == [] and found("12_report_federal_lien", 3) == ["12_report_federal_lien.pdf: the report prints on 3 sheets of paper"]
