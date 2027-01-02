"""test_web_sites.py: what the pages say about the locations two public records list (leg N2).

The search behind them has its own tests, tests/test_places.py. These send a note to the app and read
the page: which location stands on a card, what it is called, which record each line cites, and what a
page does when the stores table is missing. Every company, store and record is invented.

Run from ~/datum:  pytest
"""

import logging
import re
import sys
import types
from dataclasses import replace
from itertools import count

import pytest

import datum.web.app as web
import report_fixtures as fx
from datum import wording
from datum.places import AT_THE_ADDRESS, IN_THE_PLACE, FakePlaces, Found, PostgresPlaces, Site, has_typed_street, on_second_line, only_fit, stands_alone, what_fits
from datum.report_builder import MOST_IN_FOLD, ZIP_REACH, FakeReportBackend, businesses_here, candidate_for_page, is_nearest, shown_zip, site_for_page, with_difference, with_locations
from datum.search import MOST_BY_ONE_NAME, FakeBackend, TradeName, evidence, everyone_by_that_name, name_key, rank, same_city
from datum.web.limits import TimeLimited
from test_web import client_for, make, nobody_by_name, always

CHAIN = fx.LIEN_COMPANY                     # INVENTED AIR CONDITIONING, LLC, active, principal address in Boynton Beach
MIDDLES = {"33426": (26.53, -80.08), "33101": (25.77, -80.20), "MIAMI": (25.77, -80.20)}


def nowhere(zip_codes, city):
    raise LookupError("no distance is needed here")


def page_for(places, companies=None, middles=MIDDLES, app_places=None, by_name=None, **fields):
    """The page the app answers a note with, when the extraction step reads these fields from it."""
    companies = fx.load_companies() if companies is None else companies
    note = {"business_name": "Invented Air", "city": "", "street": "", "is_specific": bool(fields.get("business_name", "x")), **fields}
    app, _ = make(extract=lambda typed: dict(note), companies=companies, by_name=by_name, places=app_places or FakePlaces(places, companies, middles))
    return client_for(app).post("/search", data={"note": "a note"})


def words(html: str) -> str:
    """The page's text on one line, without what is only read aloud."""
    html = re.sub(r'<span class="unseen">.*?</span>', "", html, flags=re.DOTALL)
    return " ".join(re.sub(r"<[^>]+>", " ", html).replace("&#39;", "'").replace("&#34;", '"').replace("&amp;", "&").split())


def cards(html: str) -> list[str]:
    return re.findall(r"<article>.*?</article>", html, flags=re.DOTALL)


def elsewhere(**changes):
    """The chain's company alone, with a principal address far from every location here: what a page says about a ZIP code then comes from its locations."""
    return [replace(next(company for company in fx.load_companies() if company.document_number == CHAIN), principal_zip="10001", principal_city="ALBANY", **changes)]


MORE_SOURCES = r'<details class="fold more-sources">.*?</details>'      # the closed fold of a card with more records than it shows
STORE = fx.a_location("9001", "INVENTED AIR #1", CHAIN, unit="8")
ACCOUNT = fx.a_location("tax-1", "INVENTED AIR CONDITIONING INC", CHAIN, unit="8")
MIAMI = fx.a_location("9002", "INVENTED AIR #2", CHAIN, "7 INVENTED AVE", zip5="33101", city="MIAMI", at=(25.77, -80.20))


# --- A company's card ---------------------------------------------------------------------------

def test_a_card_shows_the_principal_address_and_the_nearest_location_with_every_record_that_lists_it():
    page = page_for([MIAMI, STORE, ACCOUNT], zip_code="33426")
    card = cards(page.text)[0]
    text = words(card)
    # The local one first, for whoever knows the place and not the head office (Andres, Dec 24, 2026). Its name is in the pill, and not a second time under it.
    assert "Trades as INVENTED AIR #1 In ZIP code 33426 100 Invented Plaza Unit 8 Boynton Beach, FL 33426 Principal address 1 Invented Way" in text
    assert "1 other Florida location found on record INVENTED AIR #2 7 Invented Ave Miami, FL 33101" in text
    assert 'href="https://gis.fdacs.gov/9001"' in card and "Florida food store permit 9001" in text and "fetched 2026-12-24" in text
    in_view, fold = card.split('<details class="fold more-sources">')
    assert "Sources Florida Division of Corporations (Sunbiz) record, document number T26000000001" in words(in_view) and "Fetched about Oct 22, 2026" in words(in_view)   # the company's own record, in view with its day (Dec 24, 2026)
    assert words(fold).startswith("2 more sources Florida food store permit 9001")                                       # and the two records of its location one tap away
    # An account outside Jacksonville has no page of its own: the citation is text, and the link says what it opens.
    assert "Invented County business property tax account tax-1, 2026 roll the state's tax roll page" in text and "Fetched about Dec 24, 2026" in text
    assert "query=100+INVENTED+PLAZA+UNIT+8%2C+BOYNTON+BEACH%2C+FL+33426" in card
    assert wording.SITES_NOTE in words(page.text) and "No address on this page" not in words(page.text)
    assert " mile" not in text and not re.search(r"\bopen\b", text)            # no distance, and no word on whether the store is open


def test_a_company_listed_under_the_question_is_compared_with_its_locations_and_nobody_joins_through_one():
    # Decision d50. The first version read no location there, so a card said that the town may be different for a company with a location in it.
    asked = page_for([MIAMI, STORE], business_name="Invented Air Conditioning", is_specific=False, city="Miami")
    text = words(asked.text)
    assert wording.MAYBE_ITS_NAME_HEADING in text and "7 Invented Ave Miami, FL 33101" in text and "may be different" not in text
    assert "/company/" not in page_for([STORE], business_name="Invented Air #1", is_specific=False).text   # only a location has that name, so it is asked about
    base = next(c for c in fx.load_companies() if c.document_number == CHAIN)
    painter, other = (replace(base, document_number=number, entity_name=name, name_key=name_key(name)) for number, name in (("T26000000501", "ZENTRIQ PAINTER LLC"), ("T26000000502", "QUILL HOLDINGS LLC")))
    signs = [fx.a_location("9101", "ZENTRIQ PAINTER #1", "T26000000502"), fx.a_location("9102", "ZENTRIQ PAINTER", None)]   # one location of another company, and one of no company
    def listed(is_specific):
        return page_for(signs, companies=[painter, other], by_name=[painter], business_name="Zentriq painter", is_specific=is_specific).text
    assert "T26000000502" in listed(True) and wording.SITE_WITHOUT_A_COMPANY in words(listed(True))      # an ordinary search shows both
    assert "T26000000501" in listed(False) and "T26000000502" not in listed(False) and wording.SITE_WITHOUT_A_COMPANY not in words(listed(False))


def test_a_question_never_puts_one_company_forward_as_the_one_that_was_meant():
    # Decision d42 shows the one company that fits name and place alone. Under the question of decision d50 nobody is that sure, so everybody is in view.
    base = next(c for c in fx.load_companies() if c.document_number == CHAIN)
    two = [replace(base, document_number=f"T2600000060{n}", entity_name="ZENTRIQ PAINTER LLC", name_key="ZENTRIQ PAINTER LLC", principal_city=city, principal_zip=zip_code) for n, city, zip_code in ((1, "MIAMI", "33101"), (2, "TAMPA", "33602"))]
    def folded(is_specific):
        return '<details class="fold more">' in page_for([], companies=two, by_name=two, business_name="Zentriq painter", city="Miami", is_specific=is_specific).text
    assert folded(True) and not folded(False)


def test_an_address_is_labelled_once_for_the_eye_or_for_the_ear():
    with_sites, without = page_for([STORE], zip_code="33426").text, page_for([], zip_code="33426").text
    assert '<span class="unseen">Principal address: </span>' in without and '<p class="where-label">Principal address</p>' not in without
    assert '<span class="unseen">Principal address: </span>' not in cards(with_sites)[0] and '<p class="where-label">Principal address</p>' in cards(with_sites)[0]


def test_the_real_app_reads_the_locations_from_postgres(monkeypatch):
    class Connection:
        def execute(self, *asked):
            return self

        def rollback(self):
            pass

    opened = []
    monkeypatch.setitem(sys.modules, "datum.extract_two", types.SimpleNamespace(extract_note=None))   # the real one reads the local secrets file
    monkeypatch.setattr("anthropic.Anthropic", lambda **options: object())
    monkeypatch.setattr("psycopg.connect", always(Connection()))
    monkeypatch.setattr(web, "create_app", lambda code, extract, open_backends, **settings: opened.append(open_backends))
    web.create_app_from_environment()
    with opened[0]() as (_, _, places_backend):
        assert isinstance(places_backend._backend, PostgresPlaces) and isinstance(places_backend.conn, TimeLimited)   # the locations share the search's 20 seconds


def test_with_no_place_typed_the_locations_stand_in_a_closed_fold_and_the_page_says_how_to_find_the_nearest():
    page = page_for([STORE, MIAMI])
    text = words(page.text)
    assert "2 Florida locations found on record" in text and wording.SITES_HINT in text
    assert "Nearest" not in text and "Trades as" not in text              # no one of them is the location that was meant
    assert '<details class="fold sites"><summary>' in page.text
    assert wording.PLACE_HINT not in text                                 # one request for a place is enough
    alone = page_for([STORE])                                             # the only one is said in the open
    assert "Trades as INVENTED AIR #1 Principal address 1 Invented Way Boynton Beach, FL Location on record INVENTED AIR #1 100 Invented Plaza Unit 8" in words(alone.text)
    assert wording.SITES_HINT not in words(alone.text) and '<details class="fold sites">' not in alone.text


def test_a_card_lists_twenty_five_other_locations_and_counts_the_rest():
    many = [fx.a_location(str(n), f"INVENTED AIR #{n}", CHAIN, f"{n} INVENTED AVE") for n in range(1, 31)]
    text = words(cards(page_for(many, city="Boynton Beach").text)[0])
    assert "29 other Florida locations found on record" in text and "4 more not listed here." in text
    assert text.count("Florida food store permit") == 26                   # the first and the 25 in the fold


def test_a_zip_code_nothing_is_on_record_in_is_said_above_the_list():
    text = words(page_for([MIAMI], zip_code="33409", middles={"33409": (26.70, -80.09)}).text)
    assert "No address on this page has the ZIP code 33409 on record. A company with locations on record is shown with the nearest one Datum could place." in text
    assert "Principal address 1 Invented Way Boynton Beach, FL Location on record INVENTED AIR #2 7 Invented Ave" in text   # it stands second, so its name is said again: the pill is above another address
    without = words(page_for([], zip_code="33999").text)
    assert "No company on this list has the ZIP code 33999 in its principal address" in without and wording.SITES_NOTE not in without


def test_a_company_found_through_its_store_says_why_it_is_on_the_list_and_cites_that_store():
    owner = replace(next(c for c in fx.load_companies() if c.document_number == CHAIN), document_number="T26000000099", entity_name="LEGAL NAME HOLDINGS INC", name_key="LEGAL NAME HOLDINGS INC")
    store = fx.a_location("9001", "QUILL & FERN #4", owner.document_number)
    companies = [owner]
    app, _ = make(extract=lambda typed: {"business_name": "quill and fern", "city": "", "street": "", "is_specific": True, "zip_code": "33426"},
                  companies=companies, by_name=[], places=FakePlaces([store], companies, MIDDLES))
    page = client_for(app).post("/search", data={"note": "a note"})
    card, text = cards(page.text)[0], words(page.text)
    assert "LEGAL NAME HOLDINGS INC" in text and "Trades as QUILL & FERN #4" in text and "Name and place match" in text and "Is this the company you mean?" in text
    assert '<p class="reason' not in card                                     # the pill and the address on the card explain the label already
    why = page.text[page.text.index('<p class="why">'):].split("</p>")[0]
    assert words(why).startswith("The name QUILL & FERN #4, on record for one of its locations, holds every word you typed. (Source:")
    assert why.count('href="https://gis.fdacs.gov/9001"') == 1               # the store record's statement, so it cites that record
    assert "Its principal address is in Boynton Beach, ZIP code 33426." in words(why)   # and the company's own record, whose source is on the card


@pytest.mark.parametrize("sign, zip_code, label, caution", [
    ("QUILL & FERN #4", "33426", "Name and place match", ""),              # the location's name holds every typed word
    ("QUILL SUPPLIES", "33426", "Similar name, place matches", "The place matches, and the name is only similar"),              # another name, in the typed ZIP code
    ("QUILL SUPPLIES", "32399", "Similar name only", "The name is only similar to the one you typed, and nothing Datum compared puts this company in the place you typed."),   # another name in another town: nothing on the card agrees
])
def test_neither_the_card_nor_its_report_denies_a_location_that_agrees(sign, zip_code, label, caution):
    owner = replace(next(c for c in fx.load_companies() if c.document_number == CHAIN), entity_name="QUILL FARMS HOLDINGS LLC", name_key="QUILL FARMS HOLDINGS LLC", principal_zip="10001")
    app, _ = make(extract=lambda typed: {"business_name": "quill and fern", "city": "", "street": "", "is_specific": True, "zip_code": zip_code},
                  companies=[owner], places=FakePlaces([fx.a_location("9001", sign, CHAIN)], [owner], {**MIDDLES, "32399": (30.44, -84.28)}))
    browser = client_for(app)
    page = browser.post("/search", data={"note": "a note"}).text
    assert f'<span class="tag">{label}</span>' in cards(page)[0]
    report = words(browser.get(re.search(r'href="(/company/[^"]+)"', page).group(1)).text)
    assert caution in report and ("Check that this is" in report) is bool(caution)


def test_a_location_at_the_typed_street_address_agrees_though_its_name_does_not_and_in_another_town_it_does_not():
    owner = replace(next(c for c in fx.load_companies() if c.document_number == CHAIN), entity_name="QUILL FARMS HOLDINGS LLC", name_key="QUILL FARMS HOLDINGS LLC", principal_zip="10001")
    store = replace(MIAMI, place_name="QUILL SUPPLIES", name_key="QUILL SUPPLIES")
    for zip_code, label in (("33101", "Similar name, place matches"), ("33426", "Similar name only")):      # 7 Invented Ave stands in many towns
        text = words(page_for([store], companies=[owner], business_name="quill and fern", street="7 invented ave", zip_code=zip_code).text)
        assert wording.SITE_HERE in text and label in text


def test_a_report_shows_the_location_that_decided_what_the_card_said():
    note = {"business_name": "Invented Air", "city": "", "street": "", "is_specific": True, "zip_code": "33426"}

    def report_for(companies, places):
        browser = client_for(make(extract=lambda typed: dict(note), companies=companies, places=FakePlaces(places, companies, MIDDLES))[0])
        page = browser.post("/search", data={"note": "a note"}).text
        return browser.get(re.search(r'href="(/company/[^"]+)"', page).group(1)).text

    by_the_store = report_for(elsewhere(), [STORE])
    shown = words(by_the_store)
    assert "name and place match" in shown and f"{wording.LABEL_MATCHED_AT}: INVENTED AIR #1" in shown
    assert STORE.source_url in by_the_store and STORE.citation in shown[shown.index(wording.LABEL_MATCHED_AT):]   # the claim and its record on one page
    home = [replace(elsewhere()[0], principal_zip="33426")]
    assert wording.LABEL_MATCHED_AT not in report_for(home, [STORE])                      # its own record has the ZIP code, and that record is on the report already


@pytest.mark.parametrize("typed, said", [({"zip_code": "33426"}, "mailing address in ZIP code 33426"), ({"city": "Boynton Beach"}, "mailing address in BOYNTON BEACH"),
                                         ({"city": "Palm Beach"}, "PALM BEACH as its county")])
def test_a_report_shows_the_registration_whose_place_decided_what_the_card_said(typed, said):
    owner = elsewhere(entity_name="LEGAL HOLDINGS LLC", name_key="LEGAL HOLDINGS LLC")[0]
    trade = TradeName(document_number=CHAIN, trade_name="QUILLIX", registration_number="X26000900009", status="active", filed_date=fx.BUILT_ON, expiration_date=fx.BUILT_ON.replace(year=2031),
                      source_url="https://dos.sunbiz.org/ficinam.html", fetched_at=owner.fetched_at, fetched_at_is_approximate=False,
                      mailing_zip="33426", mailing_city="BOYNTON BEACH", registration_county="PALM BEACH")
    note = {"business_name": "quillix", "city": "", "street": "", "is_specific": True, "zip_code": "", **typed}
    app, _ = make(extract=lambda note_text: dict(note), companies=[owner], by_name=[], trade_names=[(owner, trade)], places=FakePlaces([], [owner], MIDDLES))
    browser = client_for(app)
    page = browser.post("/search", data={"note": "a note"}).text
    report = words(browser.get(re.search(r'href="(/company/[^"]+)"', page).group(1)).text)
    assert "name and place match" in report
    shown = report[report.index(wording.LABEL_MATCHED_BY):]
    assert said in shown and "X26000900009" in shown and "fetched" in shown


def test_a_card_says_what_the_registration_says_when_its_name_is_only_similar():
    owner = elsewhere(entity_name="LEGAL HOLDINGS LLC", name_key="LEGAL HOLDINGS LLC")[0]
    trade = TradeName(document_number=CHAIN, trade_name="ZENTRIQ PLUMBING", registration_number="X26000900009", status="active", filed_date=fx.BUILT_ON, expiration_date=fx.BUILT_ON.replace(year=2031),
                      source_url="https://dos.sunbiz.org/ficinam.html", fetched_at=owner.fetched_at, fetched_at_is_approximate=False, mailing_zip="33426", mailing_city="BOYNTON BEACH", registration_county="PALM BEACH")
    note = {"business_name": "Zentriq Plumbng", "city": "Palm Beach", "street": "", "is_specific": True}
    page = client_for(make(extract=lambda typed: dict(note), companies=[owner], by_name=[], trade_names=[(owner, trade)], places=FakePlaces([], [owner], MIDDLES))[0]).post("/search", data={"note": "a note"}).text
    card = words(cards(page)[0])
    assert "Similar name, place matches" in card and "The place matches through its trade name, which was registered with Palm Beach as its county." in card


def test_a_company_whose_store_in_the_typed_place_has_another_name_says_so_and_is_not_called_similar():
    owner = elsewhere(entity_name="LEGAL HOLDINGS LLC", name_key="LEGAL HOLDINGS LLC")[0]
    stores = [replace(MIAMI, place_name="QUILL & FERN #4", name_key="QUILL FERN"), replace(STORE, place_name="NAIL BAR", name_key="NAIL BAR")]
    note = {"business_name": "quill and fern", "city": "", "street": "", "is_specific": True, "zip_code": "33426"}
    browser = client_for(make(extract=lambda typed: dict(note), companies=[owner], places=FakePlaces(stores, [owner], MIDDLES))[0])
    page = browser.post("/search", data={"note": "a note"}).text
    report = words(browser.get(re.search(r'href="(/company/[^"]+)"', page).group(1)).text)
    assert "Which company do you mean?" in page and "Name and place match different records" in page
    assert wording.MATCH_CAUTIONS[True, "apart"].format(in_town="").startswith("The name you typed is on record for this company, and a location of this company is on record under another name.")   # with no town on its record
    assert "a location of this company in Boynton Beach, FL 33426 is on record under another name" in report and f"{wording.LABEL_MATCHED_AT}: NAIL BAR" in report


def test_nobody_stands_alone_when_the_register_has_another_with_the_typed_words_in_the_typed_place():
    """The lookup hands back the first company only, as the real one does for a name with a word between the typed ones. The register is asked for the words themselves."""
    here = replace(elsewhere(entity_name="QUILL BUILDERS LLC", name_key="QUILL BUILDERS LLC")[0], principal_zip="33426", principal_city="MIAMI", principal_address_1="7 INVENTED AVE")

    def other(name="QUILL BREEZE BUILDERS LLC", **changes):
        return replace(here, **({"document_number": "T9", "entity_name": name, "name_key": name} | changes))

    def trading(name="QUILL BREEZE BUILDERS", mailing_zip="33426", status="active", mailing_city=None):
        return (other("LEGAL HOLDINGS LLC", principal_zip="33101", principal_city="TAMPA"), TradeName(
            document_number="T9", trade_name=name, registration_number="X26000900001", status=status, filed_date=fx.BUILT_ON, expiration_date=fx.BUILT_ON.replace(year=2031), mailing_zip=mailing_zip, mailing_city=mailing_city,
            source_url="https://dos.sunbiz.org/ficinam.html", fetched_at=here.fetched_at, fetched_at_is_approximate=False))

    def stands_open(companies, trade_names, down=False, **typed):
        app, _ = make(extract=lambda note: {"business_name": "Quill Builders", "city": "", "street": "", "is_specific": True, **typed}, companies=[here, *companies], trade_names=trade_names)
        backend = app.state.search_backend
        backend.nearest, backend.by_trade_name = lambda key, limit: [here], lambda key, limit: []
        if down:
            backend.trading_with = lambda *asked: 1 / 0
        return "Is this the company you mean?" in client_for(app).post("/search", data={"note": "a note"}).text

    zip_code, city = {"zip_code": "33426"}, {"city": "Miami"}
    street = {**zip_code, "street": "7 Invented Ave"}
    for typed, companies, trade_names, alone in (
            (zip_code, [], [], True), (zip_code, [other()], [], False), (city, [other()], [], False), (zip_code, [other(principal_zip="33101")], [], True), (city, [other(principal_city="TAMPA", principal_zip="33601")], [], True),
            (street, [other()], [], False), (street, [other(principal_address_1="9 QUARTZ RD")], [], True), (city, [], [trading(mailing_city="MIAMI")], False), (city, [], [trading(mailing_city="TAMPA")], True),
            (zip_code, [other(status_code="I")], [], True), (zip_code, [other("QUILL BREEZE LLC")], [], True), (zip_code, [], [trading()], False), (zip_code, [], [trading(mailing_zip="33101")], True),
            (zip_code, [], [trading(status="expired")], True), (zip_code, [], [trading(mailing_zip="33101"), trading()], False),          # one company, and its second trade name is the one here
            (zip_code, [other(document_number=f"T{n}", principal_zip="33101") for n in range(10, 9 + MOST_BY_ONE_NAME)], [], False)):       # too many to read, so nobody can say
        assert stands_open(companies, trade_names, **typed) == alone, (typed, companies[:1], trade_names)
    assert not stands_open([], [], down=True, **zip_code)


@pytest.mark.parametrize("typed, other", [("quills builders", "QUILL'S BREEZE BUILDERS LLC"), ("dangles menders", "DANGLE'S BREEZE MENDERS LLC"), ("quills menders", "QUILL'S BREEZE MENDER'S LLC"), ("quills menders", "QUILL'S BREEZE MENDERS LLC"), ("quill's builders", "QUILLS BREEZE BUILDERS LLC"), ("quill and builders", "QUILL & BREEZE BUILDERS LLC"),
                                          ("oquill builders", "O'QUILL BREEZE BUILDERS LLC"), ("o'quill builders", "OQUILL BREEZE BUILDERS LLC"), ("oquills builders", "O'QUILL'S BREEZE BUILDERS LLC"), ("dangle builders", "D'ANGLE BREEZE BUILDERS LLC")])
def test_the_register_is_asked_for_every_spelling_of_the_typed_words(typed, other):
    companies = [replace(elsewhere()[0], document_number=f"T{at}", entity_name=name, name_key=name_key(name), principal_zip="33426") for at, name in enumerate((typed.upper(), other))]
    everyone = everyone_by_that_name(FakeBackend(companies), typed)
    assert {company.document_number for company, _ in everyone} == {"T0", "T1"}
    pool = rank(companies[:1], typed, zip_code="33426")
    fits = what_fits(Found(pool), typed, zip_code="33426")
    assert only_fit(pool, fits) == "T0"
    assert not stands_alone("T0", Found(pool), fits, everyone, nowhere, typed, zip_code="33426") and stands_alone("T0", Found(pool), fits, everyone[:1], nowhere, typed, zip_code="33426")
    trade = TradeName(document_number="T0", trade_name=other, registration_number="X26000900001", status="active", filed_date=fx.BUILT_ON, expiration_date=fx.BUILT_ON.replace(year=2031),
                      source_url="https://dos.sunbiz.org/ficinam.html", fetched_at=companies[0].fetched_at, fetched_at_is_approximate=False)
    under_it = rank([], typed, trade_names=[(replace(companies[0], entity_name="LEGAL HOLDINGS LLC", name_key="LEGAL HOLDINGS LLC"), trade)])
    assert what_fits(Found(under_it), typed)["T0"].name and what_fits(Found(rank(companies[1:], typed)), typed)["T1"].name   # a trade name is read like a registered one


def searched_for_quill(companies, typed):
    app, _ = make(extract=lambda note: {"business_name": "Quill Builders", "city": "", "street": "", "is_specific": True, **typed}, companies=companies)
    return words(client_for(app).post("/search", data={"note": "a note"}).text)


def test_the_state_s_short_form_of_a_city_is_the_city():
    for typed, on_record in (("Fort Pierce", "FT PIERCE"), ("Ft. Pierce", "FORT  PIERCE"), ("West Palm Beach", "W PALM BCH"), ("North Miami", "N. MIAMI"), ("Mount Dora", "MT DORA"), ("Miami", "MIAMI, FL")):
        assert same_city(typed, on_record), (typed, on_record)
    assert not same_city("Miami", "N MIAMI") and not same_city("Fort Pierce", "FT MYERS") and not same_city("", "FT PIERCE") and not same_city("Miami", None)
    here = replace(elsewhere(entity_name="QUILL BUILDERS LLC", name_key="QUILL BUILDERS LLC")[0], principal_city="FT PIERCE")
    trade = TradeName(document_number="T2", trade_name="QUILL BUILDERS", registration_number="X26000900001", status="active", filed_date=fx.BUILT_ON, expiration_date=fx.BUILT_ON.replace(year=2031), mailing_city="FT PIERCE",
                      source_url="https://dos.sunbiz.org/ficinam.html", fetched_at=here.fetched_at, fetched_at_is_approximate=False)
    signed = replace(here, document_number="T2", entity_name="LEGAL HOLDINGS LLC", name_key="LEGAL HOLDINGS LLC", principal_city="TAMPA")
    fits = what_fits(Found(rank([here], "quill builders", "Fort Pierce", trade_names=[(signed, trade)])), "quill builders", "Fort Pierce")
    assert fits[here.document_number].both and fits["T2"].both
    in_words = searched_for_quill([here], {"city": "Fort Pierce"})
    assert "Name and place match" in in_words and "The name you typed, and its principal address is in Ft Pierce." in in_words
    assert "Name and place match" not in searched_for_quill([replace(here, principal_city="FT MYERS")], {"city": "Fort Pierce"})
    assert wording.EVIDENCE_CITY_IN_SHORT.format(city="FT PIERCE") in evidence(rank([here], "quill builders", "Fort Pierce")[0], city_given=True)
    store = Site((replace(STORE, city="FT PIERCE", zip5=None),))
    away = replace(here, principal_city="TAMPA")
    assert what_fits(Found(rank([away], "quill builders", "Fort Pierce"), {here.document_number: (store,)}), "quill builders", "Fort Pierce")[here.document_number].both
    at_it = replace(here, principal_address_1="9 QUARTZ RD")
    assert what_fits(Found(rank([at_it], "quill builders", "Fort Pierce")), "quill builders", "Fort Pierce", street="9 Quartz Rd")[here.document_number].place == AT_THE_ADDRESS
    nowhere_on_record = rank([replace(signed, principal_city=None)], "quill builders", trade_names=[(signed, replace(trade, mailing_city=None))], zip_code="33601")
    assert not what_fits(Found(nowhere_on_record), "quill builders", zip_code="33601")["T2"].both                    # no city typed and none on record agree on nothing


@pytest.mark.parametrize("typed, other, middles, alone", [
    ({"city": "Fort Pierce"}, {"principal_city": "TAMPA", "principal_zip": "33601"}, None, True),
    ({"city": "Fort Pierce"}, {"principal_city": "FORT PIERC", "principal_zip": "33601"}, None, False),        # a slip in the state's file
    ({"city": "Fort Pierce"}, {"principal_city": "WHITE CITY", "principal_zip": "34982-0001"}, None, False),   # the post office's name for one part of the same ZIP code
    ({"city": "Fort Pierce", "street": "7 Invented Ave"}, {"principal_city": "TAMPA", "principal_zip": "33601", "principal_address_1": "7 INVENTED AVE STE 4"}, None, False),
    ({"city": "Fort Pierce", "zip_code": "34950"}, {"principal_zip": "34981"}, {"34950": (27.4, -80.3), "34981": (27.3, -80.3)}, False),   # the first company is only near the typed ZIP code, and so is the other
    ({"city": "Fort Pierce", "zip_code": "34950"}, {"principal_zip": "33601"}, {"34950": (27.4, -80.3), "33601": (27.9, -82.4)}, True),
    ({"city": "Fort Pierce", "zip_code": "34950"}, {"principal_zip": "34979"}, {"34950": (27.4, -80.3)}, False),   # a ZIP code of post office boxes
    ({"city": "Fort Pierce", "zip_code": "34950"}, {"principal_zip": "33601"}, {"": (27.4, -80.3), "33601": (27.9, -82.4)}, True),
    ({"city": "Fort Pierce", "zip_code": "34950"}, {"principal_zip": "33401-0001"}, {"34950": (27.4, -80.3), "33401": (27.3, -80.3)}, False),
    ({"city": "Fort Pierce", "zip_code": "34982"}, {"principal_city": "FORT PIERCE", "principal_zip": "34981"}, None, True),   # the first one is in the typed ZIP code itself, so nobody near it matters
    ({"city": "Fort Pierce", "zip_code": "34950"}, {"principal_zip": "33601"}, {}, False),                    # nobody can measure
])
def test_a_company_that_is_only_near_or_only_in_the_city_does_not_stand_alone_over_one_that_may_be_as_close(typed, other, middles, alone):
    first = replace(elsewhere(entity_name="QUILL BUILDERS LLC", name_key="QUILL BUILDERS LLC")[0], principal_city="FT PIERCE", principal_zip="34982", principal_address_1="9 QUARTZ RD")
    second = replace(first, **{"document_number": "T2", "entity_name": "QUILL BREEZE BUILDERS LLC", "principal_city": "TAMPA", **other})
    found = Found(rank([first], "quill builders", **{key: value for key, value in typed.items() if key != "street"}))
    fits = what_fits(found, "quill builders", **typed)
    assert only_fit(found.pool, fits) == first.document_number
    asked = nowhere if middles is None else lambda zip_codes, city: {key: value for key, value in middles.items() if key in zip_codes or not key}
    assert stands_alone(first.document_number, found, fits, [(first, None), (second, None)], asked, "quill builders", **typed) == alone
    assert stands_alone(first.document_number, found, fits, [(first, None)], nowhere, "quill builders", **typed)       # with nobody else, nothing is measured
    if middles and "34981" in middles:
        trade = TradeName(document_number="T2", trade_name="QUILL BUILDERS", registration_number="X26000900001", status="active", filed_date=fx.BUILT_ON, expiration_date=fx.BUILT_ON.replace(year=2031), mailing_zip="34981",
                          source_url="https://dos.sunbiz.org/ficinam.html", fetched_at=first.fetched_at, fetched_at_is_approximate=False)
        assert not stands_alone(first.document_number, found, fits, [(replace(second, principal_zip="33601"), trade)], asked, "quill builders", **typed)


def test_a_letter_typed_twice_stands_twice_in_the_name():
    companies = [replace(elsewhere()[0], document_number=f"T{at}", entity_name=name, name_key=name_key(name)) for at, name in enumerate(("L.C.G. CABINETS LLC", "L & L CABINETS LLC", "L AND L CABINETS LLC"))]
    fits = what_fits(Found(rank(companies, "l&l cabinets")), "l&l cabinets")
    assert [fits[f"T{at}"].name for at in range(3)] == [False, True, True]
    store = Site((replace(STORE, place_name="L.C.G. CABINETS", name_key="L C G CABINETS"),))
    signed = Found(rank([replace(companies[0], entity_name="LEGAL HOLDINGS LLC", name_key="LEGAL HOLDINGS LLC")], "l&l cabinets"), {"T0": (store,)}, by_name={"T0": (store,)})
    assert not what_fits(signed, "l&l cabinets")["T0"].name
    both = replace(companies[0], entity_name="QUILL'S & FERN'S LLC", name_key="QUILL S FERN S LLC")
    assert what_fits(Found(rank([both], "quills and ferns")), "quills and ferns")["T0"].name and what_fits(Found(rank([both], "quill's & fern's")), "quill's & fern's")["T0"].name


def test_nobody_can_say_who_else_has_a_name_too_short_for_the_index():
    assert everyone_by_that_name(FakeBackend(elsewhere()), "A 1") is None


def test_the_companies_with_the_typed_name_that_did_not_fit_on_the_list_wait_in_the_fold_too():
    chain = elsewhere(entity_name="QUILLIX LLC", name_key="QUILLIX LLC")[0]
    companies = [chain] + [replace(chain, document_number=f"T2700000000{n}", status_code="I") for n in range(8)]
    app, _ = make(extract=lambda typed: {"business_name": "quillix", "city": "", "street": "", "is_specific": True, "zip_code": "33426"},
                  companies=companies, places=FakePlaces([STORE], companies, MIDDLES))
    page = client_for(app).post("/search", data={"note": "a note"}).text
    assert "<h1>Is this the company you mean?</h1>" in page and "<summary>No, show 8 other companies</summary>" in page
    before, fold = page.split('<details class="fold more">')
    assert before.count("<article>") == 1 and fold.count("<article>") == 8                # nothing but the one company stands open


def test_a_page_that_moved_the_one_company_up_does_not_call_its_list_search_order():
    chain = elsewhere(entity_name="QUILLIX LLC", name_key="QUILLIX LLC")[0]
    there = replace(chain, document_number="T27000000001", entity_name="QUILLIX ZULU PARTNERS LLC", name_key="QUILLIX ZULU PARTNERS LLC", principal_address_1="100 INVENTED ST")
    text = words(page_for([], companies=[chain, there], business_name="quillix", street="100 invented st").text)
    in_the_zip = words(page_for([], companies=[replace(chain, principal_zip="33426"), replace(there, principal_zip="33426")], business_name="quillix", street="100 invented st", zip_code="33426").text)
    assert in_the_zip.count("Name and place match") == 1 and in_the_zip.count("Name and area match") == 1 and wording.PAGE_FIT_FIRST in in_the_zip and "The one company that fits" not in in_the_zip   # both fit, and one is closest
    assert text.index("QUILLIX ZULU PARTNERS LLC") < text.index("QUILLIX LLC") and wording.PAGE_FIT_FIRST in text and wording.PAGE_SEARCH_ORDER not in text
    closed_at_it = replace(there, document_number="T27000000002", entity_name="QUILLIX PAINT LLC", name_key="QUILLIX PAINT LLC", principal_zip="33426", status_code="I")
    in_it = replace(there, principal_address_1="9 OTHER RD", principal_zip="33426")
    text = words(page_for([], companies=[chain, closed_at_it, in_it], business_name="quillix", street="100 invented st", zip_code="33426").text)
    assert text.index("QUILLIX ZULU PARTNERS LLC") < text.index("QUILLIX PAINT LLC") and "The active company with a matching name that comes closest" in text   # a closed one is closer


# --- The typed address beside the one on record (decision d47) ----------------------------------

def at(street="1 INVENTED WAY", city="BOYNTON BEACH", **changes):
    """The chain's company alone, with this principal address."""
    return [replace(next(company for company in fx.load_companies() if company.document_number == CHAIN), principal_address_1=street, principal_city=city, **changes)]


def difference(page):
    """The line on the first card, and the card's label."""
    card = cards(page.text)[0]
    line = re.search(r'<p class="different">(.*?)</p>', card, flags=re.DOTALL)
    return words(line.group(1)) if line else "", re.findall(r'<span class="tag">([^<]*)</span>', card)[-1]


@pytest.mark.parametrize("record, typed, line, label", [
    ({}, {"street": "950 palm rd", "city": "boynton beach"}, "The street may be different. You typed 950 Palm Rd. The state has 1 Invented Way.", "Name and city match"),
    ({"principal_zip": "33426"}, {"street": "950 palm rd", "zip_code": "33426"}, "The street may be different. You typed 950 Palm Rd. The state has 1 Invented Way.", "Name and area match"),
    ({}, {"street": "950 palm rd", "city": "tampa"}, "The address may be different. You typed 950 Palm Rd, Tampa. The state has 1 Invented Way, Boynton Beach, FL.", "Only the name matches"),
    ({}, {"city": "tampa"}, "The city may be different. You typed Tampa. The state has Boynton Beach, FL.", "Only the name matches"),
    ({}, {"street": "1 invented way", "city": "tampa"}, "The city may be different. You typed Tampa. The state has Boynton Beach, FL.", "Only the name matches"),          # that street in another town is no match
    ({}, {"street": "palm blvd", "city": "boynton beach"}, "The street may be different. You typed Palm Blvd. The state has 1 Invented Way.", "Name and city match"),
    ({"street": "ONE TOWER CT"}, {"street": "1 tower ct", "city": "boynton beach"}, "Check the street. You typed 1 Tower Ct. The principal address is in the report.", "Name and city match"),   # a line with no digit is on no card (Q140)
    ({"street": "1 INVNTED WAY"}, {"street": "1 invented way", "city": "boynton beach"}, "The street may be different. You typed 1 Invented Way. The state has 1 Invnted Way.", "Name and city match"),
    ({"street": "5840-5850 PALM RD"}, {"street": "5850 palm rd", "city": "boynton beach"}, "The street may be different. You typed 5850 Palm Rd. The state has 5840-5850 Palm Rd.", "Name and city match"),
    ({"street": "5840-5850 PALM RD"}, {"street": "5844 palm rd", "city": "boynton beach"}, "The street may be different. You typed 5844 Palm Rd. The state has 5840-5850 Palm Rd.", "Name and city match"),
    ({"street": "100 5TH AVE"}, {"street": "104 5th ave", "city": "boynton beach"}, "The street may be different. You typed 104 5th Ave. The state has 100 5th Ave.", "Name and city match"),
    # the street on the second address line, which only a report shows
    ({"street": "100 PALM PLAZA", "principal_address_2": "950 PALM RD"}, {"street": "950 palm rd", "city": "boynton beach"}, None, "Name and place match"),
    ({"street": "100 PALM PLAZA", "principal_address_2": "950 PALM RD"}, {"street": "950 palm rd"}, None, "Name and place match"),
    ({"street": "100 PALM PLAZA", "principal_address_2": "940-960 PALM RD"}, {"street": "950 palm rd", "city": "boynton beach"}, "The street may be different. You typed 950 Palm Rd. The state has 100 Palm Plaza, 940-960 Palm Rd.", "Name and city match"),
    ({"street": "100 PALM PLAZA", "principal_address_2": "NORTH TOWER 950 PALM RD"}, {"street": "950 palm rd", "city": "boynton beach"}, "The street may be different. You typed 950 Palm Rd. The state has 100 Palm Plaza.", "Name and city match"),
    ({"principal_address_2": "STE 5 JANE INVENTED"}, {"street": "950 palm rd", "city": "boynton beach"}, "The street may be different. You typed 950 Palm Rd. The state has 1 Invented Way.", "Name and city match"),
    ({"street": "700 INVENTED BLVD."}, {"street": "950 palm rd.", "city": "boynton beach"}, "The street may be different. You typed 950 Palm Rd. The state has 700 Invented Blvd.", "Name and city match"),
    ({"principal_address_2": "SUITE 5"}, {"street": "950 palm rd", "city": "boynton beach"}, "The street may be different. You typed 950 Palm Rd. The state has 1 Invented Way.", "Name and city match"),
    ({"street": "950 PALM BLVD", "principal_address_2": "SUITE 5", "principal_zip": "33426"}, {"street": "palm blvd", "zip_code": "33499"}, None, "Only the name matches"),   # no house number was typed
    ({"street": "SUITE 5", "principal_address_2": "950 PALM RD"}, {"street": "12 palm rd", "city": "boynton beach"}, "The street may be different. You typed 12 Palm Rd. The state has Suite 5, 950 Palm Rd.", "Name and city match"),
    ({"city": "PLAM BEACH"}, {"city": "palm beach"}, "The city may be different. You typed Palm Beach. The state has Plam Beach, FL.", "Only the name matches"),
    ({"street": "C/O INVENTED AGENT 1 PALM RD"}, {"street": "950 palm rd.", "city": "boynton beach"}, "Check the street. You typed 950 Palm Rd. The principal address in the report leaves out a \"care of\" line. The state's own record has it whole.", "Name and city match"),
    ({"street": "C/O INVENTED AGENT", "principal_address_2": "1 PALM RD"}, {"street": "950 palm rd.", "city": "boynton beach"}, "Check the street. You typed 950 Palm Rd. The principal address in the report leaves out a \"care of\" line. The state's own record has it whole.", "Name and city match"),
    ({"street": "1 ELM ST C/O INVENTED AGENT", "principal_address_2": "7TH FL"}, {"street": "950 palm rd.", "city": "boynton beach"}, "Check the street. You typed 950 Palm Rd. The principal address in the report leaves out a \"care of\" line. The state's own record has it whole.", "Name and city match"),
    ({"street": "1 ELM ST % AGENT", "principal_address_2": "400"}, {"street": "950 palm rd.", "city": "boynton beach"}, "Check the street. You typed 950 Palm Rd. The principal address in the report leaves out a \"care of\" line. The state's own record has it whole.", "Name and city match"),
    ({"street": "ELM TOWER", "principal_address_2": "C/O INVENTED AGENT 1 ELM ST"}, {"street": "950 palm rd.", "city": "boynton beach"}, "Check the street. You typed 950 Palm Rd. The principal address in the report leaves out a \"care of\" line. The state's own record has it whole.", "Name and city match"),
    ({"street": "C/O INVENTED AGENT"}, {"street": "950 palm rd", "city": "tampa"}, "The city may be different. You typed Tampa. The state has Boynton Beach, FL.", "Only the name matches"),
    ({"street": "C/O INVENTED AGENT", "principal_zip": "33426"}, {"street": "950 palm rd", "city": "tampa", "zip_code": "33426"}, "The city may be different. You typed Tampa. The state has Boynton Beach, FL.", "Name and area match"),
    ({"principal_address_2": "C/O JANE INVENTED"}, {"street": "950 palm rd", "city": "boynton beach"}, "The street may be different. You typed 950 Palm Rd. The state has 1 Invented Way.", "Name and city match"),
    ({"street": None}, {"street": "950 palm rd", "city": "boynton beach"}, None, "Name and city match"),             # no address line on record: the report has none to look at
    # nothing differs, or nothing can be compared
    ({}, {"street": "1 invented way suite 4", "city": "boynton beach"}, None, "Name and place match"),
    ({}, {"street": "invented way", "city": "boynton beach"}, None, "Name and place match"),
    ({}, {"street": "off invented way", "city": "boynton beach"}, None, "Name and place match"),
    ({}, {"street": "invented plaza mall", "city": "boynton beach"}, "", "Name and place match"),
    ({}, {"street": "1 invented way"}, None, "Name and place match"),
    ({}, {"street": "palm blvd"}, None, "Name matches"),
    ({}, {"city": "boynton beach"}, None, "Name and place match"),
    ({}, {"city": "duval county"}, None, "Only the name matches"),
    ({"city": "LAKELAND"}, {"street": "1 invented way", "city": "polk"}, None, "Only the name matches"),              # a county typed without the word, a region, and a county that is a city too
    ({}, {"city": "south florida"}, None, "Only the name matches"),
    ({"city": "VENICE"}, {"city": "sarasota"}, "The city may be different. You typed Sarasota. The state has Venice, FL.", "Only the name matches"),
    ({"city": "FLORIDA CITY"}, {"city": "st. johns"}, None, "Only the name matches"),
    ({}, {"zip_code": "32259"}, None, "Only the name matches"),
    ({}, {}, None, "Name matches"),
])
def test_a_card_and_its_report_say_that_the_typed_street_or_city_is_not_the_one_on_record(record, typed, line, label):
    companies = at(**record)
    note = {"business_name": "Invented Air Conditioning", "city": "", "street": "", "is_specific": True, **typed}
    app, _ = make(extract=lambda text: dict(note), companies=companies)
    browser = client_for(app)
    page = browser.post("/search", data={"note": "a note"})
    assert difference(page) == (line or "", label)
    report = words(browser.get(re.search(r'href="(/company/[^"]+)"', page.text).group(1)).text)
    line = line and line.replace("is in the report.", "is further down this page.").replace("address in the report", "address further down this page")     # the report points to its own row
    assert report.count(line) == 1 if line else "different" not in report and "Check the street" not in report
    if line:
        assert report.index(line) < report.index("Florida registration") and "Check that this is" not in report   # above the four facts, and in place of the longer caution


def test_a_card_that_cannot_print_the_street_on_record_keeps_the_name_beside_it_back_and_the_caution_stays():
    note = {"business_name": "Invented Air Conditioning", "city": "", "street": "950 palm rd", "is_specific": True}
    app, _ = make(extract=lambda text: dict(note), companies=at(street="C/O JANE INVENTED"))
    browser = client_for(app)
    page = browser.post("/search", data={"note": "a note"})
    assert difference(page)[0].startswith("Check the street.") and "jane" not in page.text.lower()
    report = words(browser.get(re.search(r'href="(/company/[^"]+)"', page.text).group(1)).text)
    assert "Check the street. You typed 950 Palm Rd. The principal address further down this page leaves out a \"care of\" line. The state's own record has it whole." in report and "jane" not in report.lower() and "Check that this is the company you mean." in report   # the line shows no two addresses, so it can't stand in for the caution


def test_a_location_on_record_at_the_typed_street_leaves_the_card_with_no_line_about_the_street():
    typed = {"business_name": "Invented Air Conditioning", "city": "boynton beach", "street": "100 invented plaza"}
    assert difference(page_for([], companies=at(), **typed)) == ("The street may be different. You typed 100 Invented Plaza. The state has 1 Invented Way.", "Name and city match")
    assert difference(page_for([STORE], companies=at(), **typed)) == ("", "Name and place match")
    # Under another name too: whatever stands there, the address the reader typed is on the company's record.
    assert difference(page_for([replace(STORE, place_name="QUILL NAILS", name_key="QUILL NAILS")], companies=at(), **typed))[0] == ""


def test_the_line_names_the_location_that_leads_the_card_and_cites_its_record():
    typed = {"business_name": "Invented Air Conditioning", "city": "miami", "street": "9 other ave"}
    page = page_for([MIAMI], companies=at(), **typed)
    assert difference(page) == ("The street may be different. You typed 9 Other Ave. Its location on record is at 7 Invented Ave.", "Name and city match")
    companies = at()
    found = Found(rank(companies, "Invented Air Conditioning", "miami", limit=None), {CHAIN: (replace(Site((MIAMI,)), near=True),)})
    fit = what_fits(found, "Invented Air Conditioning", "miami", "", "9 other ave")[CHAIN]
    card = with_locations(candidate_for_page(found.pool[0], "Likely", True), found.sites[CHAIN], "Invented Air Conditioning", "", True)
    made = with_difference(card, found, found.pool[0], fit, "miami", "", "9 other ave")
    assert made.different.detail.source_url == MIAMI.source_url != companies[0].source_url


def test_no_line_says_that_the_city_differs_when_the_label_says_that_it_matches():
    typed = {"business_name": "Invented Air Conditioning", "city": "boynton beach", "street": "7 invented ave"}
    assert difference(page_for([MIAMI], companies=at(), **typed)) == ("The street may be different. You typed 7 Invented Ave. The state has 1 Invented Way.", "Name and city match")
    two_towns = [replace(MIAMI, city="DELRAY BEACH"), replace(MIAMI, place_id="9003", city="BOYNTON BEACH")]
    for places in (two_towns, two_towns[::-1]):
        line, label = difference(page_for(places, companies=at(city="ALBANY"), **{**typed, "street": "9 other ave"}))
        assert label == "Name and city match" and line.startswith("The street") and "Delray" not in line
    trade = TradeName(document_number=CHAIN, trade_name="ZENTRIQ PLUMBING", registration_number="X26000900009", status="active", filed_date=fx.BUILT_ON, expiration_date=fx.BUILT_ON.replace(year=2031),
                      source_url="https://dos.sunbiz.org/ficinam.html", fetched_at=STORE.fetched_at, fetched_at_is_approximate=False, mailing_city="BOYNTON BEACH")
    owner = at(city="ALBANY")
    app, _ = make(extract=lambda text: {**typed, "business_name": "Zentriq Plumbing", "is_specific": True}, companies=owner, trade_names=[(owner[0], trade)], by_name=[])
    assert difference(client_for(app).post("/search", data={"note": "a note"})) == ("The street may be different. You typed 7 Invented Ave. The state has 1 Invented Way.", "Name and city match")


def test_a_location_near_the_typed_zip_code_and_on_the_typed_street_counts_as_on_it():
    near = replace(STORE, zip5="34000", city="NORTH LAUDERDALE", street="7 INVENTED AVE")
    page = page_for([near], companies=at(), business_name="Invented Air Conditioning", street="7 invented ave", zip_code="33426")
    assert difference(page) == ("", "Name and place match")


def test_a_second_line_that_is_no_street_moves_no_label():
    # The location is on the typed street, and the company's second line is only a suite.
    away = replace(MIAMI, zip5="33401", city="LAKE WORTH", street="9 PALM BLVD")
    page = page_for([away], companies=at(city="ALBANY", principal_zip="10001", principal_address_2="SUITE 5"), business_name="Invented Air Conditioning", street="palm blvd", zip_code="33499")
    assert "house number and street you typed" not in words(page.text).split("Search again")[0] and difference(page)[0] == ""


@pytest.mark.parametrize("lines, typed, moved", [
    (("100 PALM PLAZA", "950 PALM RD"), "950 palm rd", True),
    (("950 PALM RD", "SUITE 5"), "950 palm rd", False),              # the first line has it, and what_fits() has judged that one
    (("100 PALM PLAZA", "950 PALM RD"), "palm rd", False),           # no house number was typed, and the reason speaks of one
])
def test_only_a_second_line_at_the_typed_house_number_puts_a_company_at_the_typed_street(lines, typed, moved):
    company = at(street=lines[0], principal_address_2=lines[1])
    candidate = rank(company, "Invented Air Conditioning", "", limit=None)[0]
    apart = replace(what_fits(Found([candidate]), "Invented Air Conditioning", street="1 nowhere st")[CHAIN])
    fit = on_second_line(apart, candidate, "", "", typed)
    assert apart.agrees is False and (fit.agrees, fit.at_street) == (moved, moved)
    already = replace(apart, place=IN_THE_PLACE)
    assert on_second_line(already, candidate, "", "", typed) is already     # a company whose place agrees keeps what decided it


@pytest.mark.parametrize("typed", [{"zip_code": "33426"}, {"zip_code": "33426", "city": "boynton beach"}])
def test_a_company_does_not_stand_alone_before_another_active_one_whose_second_line_is_the_typed_street(typed):
    first = at(principal_zip="33426", entity_name="QUILLIX LLC", name_key="QUILLIX LLC")[0]
    other = replace(first, document_number="T27000000009", entity_name="QUILLIX PAINT LLC", name_key="QUILLIX PAINT LLC", principal_zip="33499", principal_address_1="100 PALM PLAZA")
    there = replace(other, principal_address_2="950 PALM RD")

    def alone(*companies, street="950 palm rd"):
        return "Is this the company you mean?" in page_for([], companies=list(companies), business_name="quillix", street=street, **typed).text

    assert alone(first, other) and not alone(first, there)
    assert alone(first, replace(there, status_code="I"))                    # a closed company hides nobody
    assert alone(replace(first, principal_address_1="950 PALM RD"), there)   # the lone one is at the typed street itself


def test_the_line_about_a_city_cites_the_record_that_names_it():
    no_town = replace(MIAMI, city=None, zip5=None, zip_from=None)
    named = replace(MIAMI, place_id="tax-5", source="tax_roll", source_url="https://floridarevenue.com/property/Pages/invented", citation="Invented County business property tax account tax-5, 2026 roll")
    companies = at()
    found = Found(rank(companies, "Invented Air Conditioning", "tampa", limit=None), {CHAIN: (Site((no_town, named)),)})
    fit = what_fits(found, "Invented Air Conditioning", "tampa", "", "9 other ave")[CHAIN]
    card = with_locations(candidate_for_page(found.pool[0], "Likely", True), found.sites[CHAIN], "Invented Air Conditioning", "", True)
    card = card.model_copy(update={"sites": card.sites.model_copy(update={"leads": True})})
    line = with_difference(card, found, found.pool[0], fit, "tampa", "", "9 other ave").different.detail
    assert "Miami" in line.text and line.source_url == named.source_url


def test_a_location_too_far_down_the_list_still_counts_and_a_tie_names_what_matched():
    companies = at()
    found = Found(rank(companies, "Invented Air Conditioning", "boynton beach", limit=None), unlisted={CHAIN: (Site((STORE,)),)})
    assert has_typed_street(found, found.pool[0], "boynton beach", "", "100 invented plaza") is True
    twin = replace(companies[0], document_number="T27000000009")
    for place, said in (({"city": "boynton beach"}, "the city you typed"), ({"zip_code": "33426"}, "the area you typed")):
        both = [replace(company, principal_zip="33426") for company in (*companies, twin)]
        assert f"2 companies on this list match the name and {said}" in words(page_for([], companies=both, business_name="Invented Air Conditioning", street="950 palm rd", **place).text)


def test_the_longer_caution_stays_when_the_line_says_nothing_of_the_typed_zip_code():
    note = {"business_name": "Invented Air Conditioning", "city": "", "street": "950 palm rd", "zip_code": "32259", "is_specific": True}
    app, _ = make(extract=lambda text: dict(note), companies=at(principal_zip="33426"))
    browser = client_for(app)
    page = browser.post("/search", data={"note": "a note"})
    report = words(browser.get(re.search(r'href="(/company/[^"]+)"', page.text).group(1)).text)
    assert "The street may be different." in report and wording.MATCH_CAUTIONS[True, False] in report


def test_a_failed_read_of_the_second_address_line_costs_nothing_else(monkeypatch):
    monkeypatch.setattr(FakeReportBackend, "company", lambda self, number: 1 / 0)
    assert difference(page_for([], companies=at(), business_name="Invented Air Conditioning", city="boynton beach", street="950 palm rd")) == (
        "The street may be different. You typed 950 Palm Rd. The state has 1 Invented Way.", "Name and city match")


def test_what_was_typed_is_escaped_in_the_line():
    page = page_for([], companies=at(), business_name="Invented Air Conditioning", city="boynton beach", street="950 <b>palm</b> rd")
    assert "<b>" not in page.text.lower() and "&lt;" in re.search(r'<p class="different">(.*?)</p>', page.text, flags=re.DOTALL).group(1)


def test_the_name_of_a_location_stands_in_the_pill_only_when_it_is_not_the_companys_own():
    companies = fx.load_companies()
    found = rank([next(c for c in companies if c.document_number == CHAIN)], "Invented Air", "", limit=None)[0]
    card = with_locations(candidate_for_page(found, "Possible", False), (Site((STORE,)),), "Invented Air")
    assert card.sites.trades_as.text == "INVENTED AIR #1" and card.sites.trades_as.citation == "Florida food store permit 9001"
    for own_name, key in (("invented air conditioning, llc", "INVENTED AIR CONDITIONING"), ("INVENTED AIR CONDITIONING INC #4", "INVENTED AIR CONDITIONING"), ("THE INVENTED AIR CONDITIONING LLC", "THE INVENTED AIR CONDITIONING")):   # the company's own name, on its tax account, says nothing new and confirms nothing
        same = with_locations(candidate_for_page(found, "Possible", False), (Site((replace(STORE, place_name=own_name, name_key=key),)),), "Invented Air")
        assert same.sites.trades_as is None and same.why == candidate_for_page(found, "Possible", False).why
    inactive = replace(found, company=replace(found.company, status_code="I"))
    gone = with_locations(candidate_for_page(inactive, "Possible", False), (Site((STORE,)),), "Invented Air")
    assert gone.sites.trades_as is None and gone.sites.first.name.text == "INVENTED AIR #1"   # a company that is not active trades as nothing today
    assert with_locations(card, (), "Invented Air") is card
    other = with_locations(candidate_for_page(found, "Possible", False), (Site((replace(STORE, name_key="OTHER NAME"),)),), "Invented Air")
    assert other.sites.trades_as is None and other.why == candidate_for_page(found, "Possible", False).why   # a location under another name is no reason


@pytest.mark.parametrize("legal_name, key, typed", [("OSCAR'S MARKET, INC.", "OSCARS MARKET", "oscars market"), ("SUNNY SUBS #4 LLC", "SUNNY SUBS", "sunny subs"), ("QUILL AND FERN CO", "QUILL FERN", "quill fern")])
def test_a_companys_own_name_is_read_as_the_mart_reads_a_locations_name(legal_name, key, typed):
    """key is what the mart makes of that name on a tax account."""
    found = rank(elsewhere(entity_name=legal_name, name_key=" ".join(re.sub("[^A-Z0-9]", " ", legal_name).split())), typed, "", limit=None)[0]
    card = with_locations(candidate_for_page(found, "Possible", False), (Site((replace(ACCOUNT, place_name=legal_name, name_key=key),)),), typed)
    assert card.sites.trades_as is None and not any("on record for one of" in reason.text for reason in card.why)
    sign = with_locations(candidate_for_page(found, "Possible", False), (Site((replace(STORE, place_name=f"{key} EXPRESS", name_key=f"{key} EXPRESS"),)),), typed)
    assert sign.sites.trades_as.text == f"{key} EXPRESS"


def test_a_registered_trade_name_stands_in_the_pill_before_the_name_of_a_location():
    owner = next(c for c in fx.load_companies() if c.document_number == CHAIN)
    registered = TradeName(document_number=CHAIN, trade_name="SUNNY SUBS", registration_number="T26000000777", status="active", filed_date=fx.BUILT_ON,
                           expiration_date=fx.BUILT_ON.replace(year=fx.BUILT_ON.year + 5), source_url="https://dos.fl.gov/sunbiz/search/", fetched_at=owner.fetched_at, fetched_at_is_approximate=False)
    app, _ = make(extract=lambda typed: {"business_name": "sunny subs", "city": "", "street": "", "is_specific": True, "zip_code": "33426"}, companies=[owner], by_name=[],
                  trade_names=[(owner, registered)], places=FakePlaces([replace(STORE, place_name="SUNNY SUBS #1", name_key="SUNNY SUBS")], [owner], MIDDLES))
    text = words(client_for(app).post("/search", data={"note": "a note"}).text)
    assert "Trades as SUNNY SUBS In ZIP code 33426 SUNNY SUBS #1 100 Invented Plaza" in text


@pytest.mark.parametrize("registered, on_record, name_shown", [
    ("", "Invented Air Conditioning LLC", False), ("INVENTED AIR SUPPLY", "Invented Air Conditioning LLC", True),
    ("", "INVENTED AIR CONDITIONING INC", True), ("", "INVENTED AIR CONDITIONING, LLC #1234", True)])              # another ending or a store's number is not on the card yet
def test_a_location_under_the_companys_own_name_is_named_unless_the_line_above_says_just_that(registered, on_record, name_shown):
    """"Cinemark 32259", Dec 24, 2026: a trade name registered for another theater stood right above this one's address."""
    companies = fx.load_companies()
    found = rank([next(c for c in companies if c.document_number == CHAIN)], "Invented Air", "", limit=None)[0]
    card = candidate_for_page(found, "Possible", False)
    card = card.model_copy(update={"trade_name": card.name.model_copy(update={"text": registered})}) if registered else card
    first = with_locations(card, (Site((replace(ACCOUNT, place_name=on_record, name_key="INVENTED AIR CONDITIONING"),)),), "Invented Air", "33426", place_given=True).sites.first
    assert first.name_above is not name_shown and first.name.text == on_record


def test_the_location_at_the_typed_street_address_is_the_one_shown_even_with_no_city():
    text = words(page_for([MIAMI, STORE], street="7 invented ave").text)
    assert "Trades as INVENTED AIR #2 On record at the house number and street you typed 7 Invented Ave" in text and "1 other Florida location found on record" in text
    far = words(page_for([MIAMI], companies=elsewhere(), street="7 invented ave", zip_code="33426").text)      # that street, 53 miles from the typed ZIP code
    assert "On record at the house number and street you typed 7 Invented Ave Miami, FL 33101" in far and "No address on this page has the ZIP code 33426 on record." in far


def test_a_location_in_the_typed_zip_code_answers_for_it_though_no_company_has_it():
    text = words(page_for([MIAMI], zip_code="33101").text)
    assert "Trades as INVENTED AIR #2 In ZIP code 33101 7 Invented Ave" in text and "has the ZIP code" not in text and "No address on this page" not in text


def test_the_hint_is_for_a_note_with_no_place_and_the_note_under_the_list_for_any_location():
    assert wording.SITES_HINT not in words(page_for([STORE, MIAMI], zip_code="33426").text)
    apart = words(page_for([fx.a_location("9100", "INVENTED AIR 7")], zip_code="33426").text)   # no card has a location, and the page still shows one
    assert "INVENTED AIR 7" in apart and wording.SITES_NOTE in apart


def test_the_address_is_not_read_when_the_name_found_a_company():
    asked = []

    class Counts(FakePlaces):
        def at_house_number(self, house_number, words):
            asked.append(house_number)
            return []

    for by_name, times in ((None, 0), ([], 1)):                            # every company found by the name, and then nobody
        page_for([], app_places=Counts([], fx.load_companies(), MIDDLES), by_name=by_name, street="100 invented plaza")
        assert len(asked) == times


# --- One location -------------------------------------------------------------------------------

def test_each_line_of_a_location_cites_the_record_it_came_from():
    permit = replace(STORE, unit=None, city=None, zip5=None, zip_from=None)
    account = replace(ACCOUNT, street="100 INVENTED PLZ")
    shown = site_for_page(Site((permit, account)))
    assert (shown.name.text, shown.name.citation) == ("INVENTED AIR #1", permit.citation)
    assert (shown.street.text, shown.street.citation) == ("100 INVENTED PLAZA UNIT 8", account.citation)
    assert (shown.place.text, shown.place.citation) == ("BOYNTON BEACH, FL 33426", account.citation)
    assert [(record.text, record.citation, record.fetched_at_is_approximate) for record in shown.records] == [
        (permit.citation, permit.citation, False), ("the state's tax roll page", account.citation, True)]
    assert shown.company is None and shown.status is None and shown.document_number == ""


@pytest.mark.parametrize("city, zip5, place", [("MIAMI", "33101", "MIAMI, FL 33101"), ("MIAMI", None, "MIAMI, FL"), (None, "33101", "FLORIDA 33101"), (None, None, None)])
def test_a_city_or_a_zip_code_the_record_lacks_is_left_out_and_never_made_up(city, zip5, place):
    shown = site_for_page(Site((replace(STORE, city=city, zip5=zip5),)))
    assert (shown.place.text if shown.place else None) == place


def report_for(places, companies=None, failing=False, **fields):
    """The report as a contractor reaches it, from the first card. With no fields it is opened by its number."""
    companies = elsewhere() if companies is None else companies
    held = FakePlaces(places, companies, MIDDLES)
    app, _ = make(extract=lambda typed: {"business_name": "Invented Air", "city": "", "street": "", "is_specific": True, **fields}, companies=companies, places=held)
    browser = client_for(app)
    link = re.search(r'href="(/company/[^"]+)"', browser.post("/search", data={"note": "a note"}).text).group(1) if fields else f"/company/{CHAIN}"
    if failing:
        held.of_companies = lambda *asked: 1 / 0
    answer = browser.get(link)
    assert answer.status_code == 200
    return answer.text


def section(report):
    found = re.search(r'<section class="locations">.*?</section>', report, flags=re.DOTALL)
    return found.group() if found else ""


def test_a_report_lists_the_company_s_locations_each_with_its_record():
    many = [replace(MIAMI, place_id=str(n), place_name=f"INVENTED AIR #{n}", street=f"{n} INVENTED AVE", house_number=str(n), citation=f"Florida food store permit {n}", latitude=25.77 - n / 1000) for n in range(100, 131)]
    listed = section(report_for([*many, STORE, ACCOUNT], zip_code="33426"))
    text = words(listed)
    assert "<h2>32 Florida locations found on record</h2>" in listed
    before, fold = listed.split('<details class="fold sites">')
    assert before.count('<div class="site">') == 3 and fold.count('<div class="site">') == MOST_IN_FOLD
    assert "<summary>29 more locations</summary>" in fold and "4 more not listed here." in words(fold)
    first = words(before.split('<div class="site">')[1])
    assert "INVENTED AIR #1 " in first and "100 Invented Plaza Unit 8" in first and "Boynton Beach, FL 33426" in first            # one location, and both of its records
    assert "Florida food store permit 9001" in first and "Invented County business property tax account tax-1, 2026 roll" in first and first.count("fetched") == 2
    assert STORE.source_url in before and text.count(wording.SITES_NOTE) == 1
    assert "INVENTED AIR #100" in words(before.split('<div class="site">')[2])


@pytest.mark.parametrize("fields, first", [
    ({"zip_code": "33101"}, "INVENTED AIR #2"), ({"city": "miami"}, "INVENTED AIR #2"), ({"zip_code": "33426"}, "INVENTED AIR #1"),
    ({"business_name": "Invented Air #2", "zip_code": "33426"}, "INVENTED AIR #2"),              # the typed store number wins over the place
    ({"street": "8 Invented Ave", "zip_code": "33426"}, "QUARTZ GRILL"),                         # and the typed address over the name
])
def test_a_report_s_locations_are_sorted_by_what_was_typed(fields, first):
    other = replace(MIAMI, place_id="1", place_name="QUARTZ GRILL", name_key="QUARTZ GRILL", street="8 INVENTED AVE", house_number="8", city="AVENTURA")
    listed = section(report_for([other, STORE, MIAMI], **fields))
    assert first in words(listed.split('<div class="site">')[1])
    if first != "QUARTZ GRILL":
        assert "QUARTZ GRILL" in words(listed.split('<div class="site">')[3])                    # the ones under another name are last
    assert not re.search("nearest|come first|sorted", words(listed), flags=re.IGNORECASE)            # reviews found every such sentence untrue in rare cases (question Q163)


def test_a_report_opened_from_a_search_by_address_keeps_the_typed_zip_code_for_its_order():
    # Behind the typed address stood a town earlier in the alphabet, before the store in the typed ZIP code (question Q163).
    own = [company for company in fx.load_companies() if company.document_number == CHAIN]
    office, far = replace(STORE, place_id="3", street="1 INVENTED WAY", house_number="1", unit=None), replace(MIAMI, city="AVENTURA")
    listed = section(report_for([far, STORE, office], own, business_name="", is_specific=False, street="1 Invented Way", zip_code="33426"))
    assert [re.search(r"\d+ Invented \w+", words(part)).group() for part in listed.split('<div class="site">')[1:]] == ["1 Invented Way", "100 Invented Plaza", "7 Invented Ave"]


def test_a_report_with_one_location_has_no_fold():
    listed = section(report_for([STORE], zip_code="33426"))
    assert "<h2>1 Florida location found on record</h2>" in listed and "<details" not in listed
    assert "<summary>1 more location</summary>" in section(report_for([STORE, MIAMI, *(replace(MIAMI, place_id=str(n), street=f"{n} INVENTED AVE", house_number=str(n)) for n in (50, 60))], zip_code="33426"))


def test_a_report_never_counts_locations_that_were_not_all_read(monkeypatch):
    monkeypatch.setattr("datum.report_builder.MOST_SITES", 40)
    many = [replace(MIAMI, place_id=str(n), street=f"{n} INVENTED AVE", house_number=str(n)) for n in range(100, 140)]
    listed = section(report_for(many, zip_code="33426"))
    assert "<h2>Florida locations found on record</h2>" in listed and "<summary>More locations</summary>" in listed and wording.SITES_NOT_LISTED_SOME in words(listed)
    assert not re.search(r"\b(40|37|12) (more|Florida)", words(listed))


def test_the_typed_place_reaches_every_step_of_a_report_s_locations(monkeypatch):
    at_the_door = section(report_for([STORE, MIAMI], street="7 Invented Ave", city=""))
    assert words(at_the_door).index("7 Invented Ave") < words(at_the_door).index("100 Invented Plaza")
    both_zips = [replace(STORE, zip5="33437"), ACCOUNT]                                  # two records of one store give two ZIP codes, and the page shows the typed one
    assert "Boynton Beach, FL 33426" in words(section(report_for(both_zips, zip_code="33426"))) and "Boynton Beach, FL 33437" in words(section(report_for(both_zips, zip_code="33437")))
    monkeypatch.setattr("datum.places.MOST_SITES", 1)                                    # a chain with more records than one question brings back: the ones in the typed place come first
    monkeypatch.setattr("datum.report_builder.MOST_SITES", 1)
    assert "7 Invented Ave" in section(report_for([STORE, MIAMI], zip_code="33101")) and "100 Invented Plaza" in section(report_for([MIAMI, STORE], zip_code="33426"))


def test_a_report_without_locations_is_the_report_it_was():
    assert section(report_for([])) == "" == section(report_for([replace(STORE, document_number="T26000000009")], zip_code="33426"))
    failed = report_for([STORE], failing=True, zip_code="33426")
    assert section(failed) == "" and wording.HEADING_RECORDS in failed


@pytest.mark.parametrize("here, in_zip, near, placed, zip_code, measured_from, label", [
    (True, True, True, True, "33426", "33426", "On record at the house number and street you typed"),
    (False, True, True, True, "33426", "33426", "In ZIP code 33426"),
    (False, False, True, True, "33426", "33426", "This company's nearest location on record to ZIP code 33426"),
    (False, False, False, True, "33426", "33426", "This company's nearest location on record to ZIP code 33426"),
    (False, False, True, False, "33426", "33426", "In or near ZIP code 33426"),      # one location could not be placed, so no "nearest"
    (False, False, False, False, "33426", "33426", "Location on record"),
    (False, False, False, True, "33999", "saint johns", "This company's nearest location on record to Saint Johns"),    # measured from the city, so the city is named
    (False, False, True, True, "", "miami", "In or near Miami"),                      # one of several there
    (False, False, False, True, "", "miami", "This company's nearest location on record to Miami"),
    (False, False, True, True, "33426", "", "Location on record"),
])
def test_a_location_is_called_the_nearest_only_when_it_is(here, in_zip, near, placed, zip_code, measured_from, label):
    assert wording.site_label(here, in_zip, near, placed, zip_code, measured_from) == label


def test_a_card_says_nearest_only_when_every_location_could_be_placed():
    nowhere = fx.a_location("9009", "INVENTED AIR #9", CHAIN, "9 INVENTED AVE", zip5=None, city="ELSEWHERE", at=(None, None))
    farther = replace(MIAMI, place_id="9003", place_name="INVENTED AIR #3", street="9 INVENTED AVE", latitude=25.60)
    assert "This company's nearest location on record to ZIP code 33426 INVENTED AIR #2" in words(page_for([MIAMI, farther], companies=elsewhere(), zip_code="33426").text)
    text = words(page_for([MIAMI, nowhere], companies=elsewhere(), zip_code="33426").text)
    assert "nearest location" not in text and "Location on record INVENTED AIR #2 7 Invented Ave" in text and "No address on this page has the ZIP code 33426 on record. A company with locations on record is shown with the nearest one Datum could place." in text


def test_nothing_is_the_nearest_when_another_location_could_be_as_near():
    def says_nearest(*places):
        text = words(page_for(list(places), companies=elsewhere(), zip_code="33426").text)
        assert "shown with the nearest one" not in text                                                                  # the label says it, and a location near the typed place needs no sentence about the ZIP code
        return "This company's nearest location on record" in text
    near = fx.a_location("1", "INVENTED AIR #1", CHAIN, "1 INVENTED AVE", zip5="33427", at=(26.60, -80.08))                # 4.8 miles from the middle of 33426
    another_name = {"place_name": "SUNNY SUBS", "name_key": "SUNNY SUBS"}                                                # two nearby by the typed name would be listed, and neither called the nearest (decision d66)
    farther = replace(near, place_id="2", street="2 INVENTED AVE", latitude=26.62, **another_name)                       # 6.2 miles
    by_zip = replace(MIAMI, latitude=None, longitude=None)                                                               # 53 miles, less the ten that a ZIP code can hide
    close_by_zip = replace(by_zip, zip5="33428", **another_name)                                                         # in the middle of 33428, 14 miles away
    middles = {**MIDDLES, "33428": (26.33, -80.08)}
    assert says_nearest(near, farther) and says_nearest(near, by_zip)
    assert not says_nearest(near) and "In or near ZIP code 33426 1 Invented Ave" in words(page_for([near], companies=elsewhere(), zip_code="33426").text)      # the only one is the nearest of nothing
    assert not says_nearest(near, replace(near, place_id="3", street="3 INVENTED AVE", **another_name))                  # two in one plaza
    text = words(page_for([near, close_by_zip], companies=elsewhere(), zip_code="33426", middles=middles).text)
    assert "nearest" not in text and "In or near ZIP code 33426 1 Invented Ave" in text


def test_a_location_outside_the_typed_place_is_not_the_nearest_while_another_is_in_it():
    outside = fx.a_location("1", "INVENTED AIR #1", CHAIN, "1 INVENTED AVE", zip5="33427", city="LANTANA", at=(26.54, -80.08))      # under a mile from the middle of 33426
    inside = fx.a_location("2", "SUNNY SUBS", CHAIN, "2 INVENTED AVE", at=(26.60, -80.08))                                       # in 33426, and farther from its middle
    text = words(page_for([outside, inside], companies=elsewhere(), zip_code="33426").text)
    assert "INVENTED AIR #1" in text and "earest" not in text
    first, other = Site((outside,), miles=0.7, has_position=True), Site((inside,), miles=4.8, has_position=True)
    assert not is_nearest(first, (other,), "33426", "33426") and is_nearest(other, (replace(first, miles=6.0),), "33426", "33426")
    assert is_nearest(replace(other, miles=0.5), (other,), "33426", "33426")                                                     # both are in it, and one is nearer
    assert not is_nearest(first, (replace(other, near=True),), "", "boynton beach") and is_nearest(first, (other,), "", "boynton")     # a typed city works the same way


def test_a_location_placed_by_its_zip_code_can_be_ten_miles_from_there():
    def nearest(first, by_position, second, second_by_position):
        return is_nearest(Site((MIAMI,), miles=first, has_position=by_position), (Site((MIAMI,), miles=second, has_position=second_by_position),))
    assert ZIP_REACH == 10
    assert nearest(5, False, 15.1, True) and not nearest(5, False, 14.9, True)                                                   # the first one's own place is the rough one
    assert nearest(5, True, 15.1, False) and not nearest(5, True, 14.9, False)
    assert nearest(5, False, 25.1, False) and not nearest(5, False, 24.9, False)


def test_a_location_placed_by_a_neighbor_is_near_and_its_zip_code_is_never_printed():
    lent = replace(MIAMI, zip5=None, zip_from=None, latitude=None, longitude=None, near_zip5="33101", document_number=CHAIN)
    text = words(page_for([lent], zip_code="33101").text)
    assert "7 Invented Ave Miami, FL" in text and "Miami, FL 33101" not in text and "In ZIP code" not in text and "In or near ZIP code 33101" in text
    # Dec 24, 2026: "Cinemark 32259" showed the right theater under a sentence that no address on the page has the ZIP code. The label says where it is, and the sentence is for a page with nothing near.
    assert "No address on this page" not in text and "No address on this page has the ZIP code 33426 on record." in words(page_for([lent], companies=elsewhere(), zip_code="33426").text)
    assert "No address on this page" not in words(page_for([replace(lent, document_number=None, place_name="INVENTED AIR #9", name_key="INVENTED AIR")], zip_code="33101").text)      # apart, with no company
    def nearest(miles):                                                                          # a neighbor's ZIP code puts it up to 20 miles off
        return is_nearest(Site((lent,), miles=0), (Site((STORE,), miles=miles, has_position=True),), "33101", "33101")
    assert nearest(2 * ZIP_REACH + 0.1) and not nearest(2 * ZIP_REACH)


def test_the_only_location_far_from_the_typed_place_is_not_called_the_nearest_there():
    # Dec 27, 2026: "Nearest location on record to Jacksonville" stood over a Miami address, and "to Orlando" over a shop in Gainesville while another company on the page had a closer one.
    far = words(page_for([MIAMI], companies=elsewhere(), zip_code="33426").text)
    assert "Location on record INVENTED AIR #2 7 Invented Ave Miami, FL 33101" in far and "nearest location" not in far.lower()


def test_the_sentence_about_the_nearest_needs_every_cards_first_location_to_be_that():
    other = replace(elsewhere()[0], document_number="T26000000098", entity_name="INVENTED AIR OF OCALA LLC", name_key="INVENTED AIR OF OCALA LLC")
    two = [fx.a_location(str(n), f"INVENTED AIR #{n}", other.document_number, f"{n} ELM ST", zip5="33101", city="MIAMI", at=(25.77, -80.20)) for n in (3, 4)]
    text = words(page_for([MIAMI, *two], companies=[*elsewhere(), other], zip_code="33426").text)
    assert "Location on record INVENTED AIR #2 7 Invented Ave" in text and "earest location" not in text and "No address on this page has the ZIP code 33426 on record." in text and wording.NEAREST_IS_SHOWN not in text


def test_a_location_in_the_fold_is_printed_with_the_typed_zip_code_too():
    two = Site((replace(STORE, zip5="33427"), ACCOUNT))
    card = with_locations(candidate_for_page(rank(elsewhere(), "invented air", "", limit=None)[0], "Possible", False), (Site((MIAMI,)), two), "invented air", "33426", place_given=True)
    assert [site.place.text for site in card.sites.others] == ["BOYNTON BEACH, FL 33426"]
    assert shown_zip(two).zip5 == "33427" and shown_zip(two, "33426").zip5 == "33426"                                            # with no ZIP code typed, the first record's


def test_a_location_that_is_only_near_stands_under_a_principal_address_in_the_typed_zip_code():
    # The reader typed the ZIP code of the principal address, so that address is the one they know.
    near = replace(MIAMI, place_name="INVENTED AIR #3", name_key="INVENTED AIR", street="1 INVENTED AVE", zip5="33427", city="BOCA RATON", latitude=26.60, longitude=-80.08)
    text = words(cards(page_for([near], zip_code="33426").text)[0])
    assert "Name and place match" in text and text.index("Principal address 1 Invented Way") < text.index("1 Invented Ave")
    inside = words(cards(page_for([replace(near, zip5="33426")], zip_code="33426").text)[0])
    assert inside.index("1 Invented Ave") < inside.index("Principal address 1 Invented Way")   # one in that very ZIP code stands first, as before


def test_the_other_companies_wait_in_one_closed_fold_with_their_links_when_one_fits_alone():
    companies = fx.load_companies()
    note = {"business_name": "Invented Air", "city": "", "street": "", "is_specific": True, "zip_code": "33426"}
    app, _ = make(extract=lambda typed: dict(note), companies=companies, places=FakePlaces([STORE], companies, MIDDLES))
    page = client_for(app).post("/search", data={"note": "a note"}).text
    fold = page[page.index('<details class="fold more">'):]
    assert "<h1>Is this the company you mean?</h1>" in page and "Check which one you mean" not in page
    others = page.count("<article>") - 1
    assert f"<summary>No, show {others} other companies</summary>" in fold and others > 1
    assert page[:page.index(fold)].count("<article>") == 1 and CHAIN in page[:page.index(fold)]
    assert len(re.findall(r'<h2><a href="/company/T\d{11}\?from=', fold)) == others           # each can still be picked, with the same token
    one_other = [company for company in companies if company.document_number in (CHAIN, "T26000000005")]
    app, _ = make(extract=lambda typed: dict(note), companies=one_other, places=FakePlaces([STORE], one_other, MIDDLES))
    assert "<summary>No, show 1 other company</summary>" in client_for(app).post("/search", data={"note": "a note"}).text
    app, _ = make(extract=lambda typed: dict(note), companies=one_other[:1], places=FakePlaces([STORE], one_other[:1], MIDDLES))
    assert "No, show" not in client_for(app).post("/search", data={"note": "a note"}).text      # nobody else was found, so nothing is offered


def test_a_location_in_the_fold_with_the_typed_zip_code_answers_for_it():
    owner = elsewhere(entity_name="QUILL FERNS HOLDINGS LLC", name_key="QUILL FERNS HOLDINGS LLC")
    at_the_address = replace(MIAMI, place_name="QUILL SUPPLIES", name_key="QUILL SUPPLIES")
    in_the_zip = replace(STORE, place_name="QUILL NAILS", name_key="QUILL NAILS")
    card = with_locations(candidate_for_page(rank(owner, "quill and fern", "", limit=None)[0], "Possible", False), (Site((at_the_address,)), Site((in_the_zip,))), "quill and fern", "33426", place_given=True)
    assert card.sites.in_zip
    many = tuple(Site((replace(at_the_address, place_id=str(n)),)) for n in range(MOST_IN_FOLD + 1))
    hidden = with_locations(candidate_for_page(rank(owner, "quill and fern", "", limit=None)[0], "Possible", False), (*many, Site((in_the_zip,))), "quill and fern", "33426", place_given=True)
    just_full = with_locations(candidate_for_page(rank(owner, "quill and fern", "", limit=None)[0], "Possible", False), many, "quill and fern", "33426", place_given=True)
    assert not card.sites.not_listed and not just_full.sites.not_listed and hidden.sites.not_listed == "1 more not listed here."
    assert not hidden.sites.in_zip                                                           # what the card does not list answers for nothing


# --- What a sentence may not claim -----------------------------------------------------------------

def test_a_companys_other_brand_nearby_is_counted_and_the_farther_one_by_the_typed_name_is_not_called_the_nearest():
    other_brand = fx.a_location("9200", "SUNNY SUBS", CHAIN, "9 INVENTED AVE")                    # in the typed ZIP code, under another name
    text = words(page_for([MIAMI, other_brand], companies=elsewhere(), zip_code="33426").text)
    assert "Location on record INVENTED AIR #2 7 Invented Ave" in text and "1 other Florida location found on record SUNNY SUBS" in text
    assert "Nearest" not in text and "No address on this page" not in text                         # and an address in that ZIP code is on the page
    far_off = words(page_for([MIAMI, other_brand], zip_code="33409", middles={**MIDDLES, "33409": (26.70, -80.09)}).text)
    assert "No address on this page has the ZIP code 33409 on record." in far_off and wording.NEAREST_IS_SHOWN not in far_off


def test_a_location_with_no_company_in_the_typed_zip_code_answers_for_it():
    text = words(page_for([MIAMI, fx.a_location("9100", "INVENTED AIR 7")], companies=elsewhere(), zip_code="33426").text)
    assert "INVENTED AIR 7" in text and "No address on this page" not in text


def test_with_nothing_measured_the_page_calls_nothing_the_nearest():
    text = words(page_for([MIAMI], zip_code="33999").text)                                         # nothing is on record in that ZIP code, so it has no middle
    assert "No address on this page has the ZIP code 33999 on record." in text and "earest" not in text and "Location on record INVENTED AIR #2 7 Invented Ave" in text
    in_city = words(page_for([MIAMI], companies=elsewhere(), zip_code="33999", city="miami").text)       # near the city, and nowhere near a ZIP code that nobody has
    assert "Miami 7 Invented Ave" in in_city
    assert "No address on this page" not in in_city and "The ZIP code may be different. You typed ZIP code 33999. Its location on record is in ZIP code 33101." in in_city   # said once, on the one card


def test_with_more_locations_than_are_read_the_card_gives_no_count_and_calls_none_the_nearest(monkeypatch):
    monkeypatch.setattr("datum.places.MOST_SITES", 3)
    many = [fx.a_location(str(n), f"INVENTED AIR #{n}", CHAIN, f"{n} INVENTED AVE", zip5="33101", city="MIAMI", at=(25.77, -80.20)) for n in range(1, 31)]
    text = words(cards(page_for(many, zip_code="33426").text)[0])
    assert "Other Florida locations found on record" in text and "Nearest" not in text and not re.search(r"\d+ (other|more|Florida) (?!source)", text)
    unplaced = words(page_for(many).text)
    assert "Florida locations found on record" in unplaced and not re.search(r"\d+ (other|more|Florida locations)", unplaced)
    monkeypatch.setattr("datum.places.MOST_SITES", 30)
    assert wording.SITES_NOT_LISTED_SOME in words(page_for(many, zip_code="33426").text)


@pytest.mark.parametrize("zip_from", ["mailing_address", "company_address"])
def test_a_zip_code_from_another_record_says_which_one(zip_from):
    borrowed = replace(STORE, zip_from=zip_from)
    assert wording.SITE_ZIP_FROM[zip_from] in words(page_for([borrowed], zip_code="33426").text)
    alone = page_for([replace(borrowed, document_number=None)], companies=[], zip_code="33426").text                 # with no company named
    for html in (an_address([borrowed]).text, alone):
        assert wording.SITE_ZIP_FROM[zip_from] in words(re.sub(MORE_SOURCES, "", html, flags=re.DOTALL))      # in view, beside the record that lacks it
    both = site_for_page(Site((borrowed, replace(ACCOUNT, zip5="33427"))))
    assert (both.place.text, both.zip_note) == ("BOYNTON BEACH, FL 33427", "")                      # one of the location's own records has it
    assert not [line for line in wording.SITE_ZIP_FROM.values() if line in words(page_for([STORE], zip_code="33426").text)]


def test_a_zip_code_read_from_another_businesss_record_finds_a_location_and_is_not_shown():
    borrowed = replace(STORE, zip_from="same_address", latitude=None, longitude=None)
    text = words(page_for([borrowed], companies=elsewhere(), zip_code="33426").text)
    assert "In or near ZIP code 33426 100 Invented Plaza Unit 8 Boynton Beach, FL " in text
    assert "Boynton Beach, FL 33426" not in text and "in ZIP code 33426" not in text and "No address on this page" not in text       # nor may the page deny it: that record is official too
    alone = words(page_for([replace(borrowed, document_number=None)], companies=elsewhere(), zip_code="33426").text)
    assert "A location under this name with no company named" in alone and "No address on this page" not in alone


def test_a_city_and_a_zip_code_come_from_one_record_where_they_can():
    bare = replace(STORE, zip5="", city="LANTANA")
    assert site_for_page(Site((bare, replace(ACCOUNT, city="BOYNTON BEACH")))).place.text == "BOYNTON BEACH, FL 33426"
    assert site_for_page(Site((bare, replace(ACCOUNT, city="")))).place.text == "LANTANA, FL 33426"                      # the record with the ZIP code names no city


def test_nothing_is_the_nearest_when_not_every_location_was_read():
    owner = candidate_for_page(rank(elsewhere(), "invented air conditioning", "", limit=None)[0], "Strong", False)
    sites = (Site((STORE,), miles=1.0), Site((MIAMI,), miles=50.0))
    for all_read in (True, False):
        card = with_locations(owner, sites, "invented air", "33426", place_given=True, all_read=all_read)
        assert card.sites.nearest is all_read


def test_the_zip_code_a_label_names_is_the_one_printed_under_it():
    text = words(page_for([STORE, replace(ACCOUNT, zip5="33427")], companies=elsewhere(), zip_code="33427", middles={**MIDDLES, "33427": (26.4, -80.1)}).text)
    assert "In ZIP code 33427 100 Invented Plaza Unit 8 Boynton Beach, FL 33427" in text and "on record. A company" not in text


def test_the_note_about_a_city_names_the_city():
    assert "In or near Miami 7 Invented Ave" in words(page_for([MIAMI, STORE], city="miami").text)
    assert "Some locations on record in or near Miami:" in words(page_for([MIAMI, replace(MIAMI, place_id="9003", street="8 INVENTED AVE")], city="miami").text)


def test_one_bad_row_costs_a_page_its_locations_and_nothing_else(caplog):
    bad = replace(STORE, source_url="ftp://records.example.test/9001")                              # a Fact takes only a web address
    assert "INVENTED AIR CONDITIONING, LLC" in words(page_for([bad], zip_code="33426").text)
    for nobody in (page_for([bad], business_name="", street="100 invented plaza", is_specific=False), page_for([replace(bad, document_number=None)], companies=[], zip_code="33426")):
        assert nobody.status_code == 503 and "can't say whether a company matches" in words(nobody.text)      # the row is the only thing on record there, and it could not be shown
    assert "INVENTED" not in caplog.text


def reasons_on(page):
    """What the page's one fold says of its first company, and the lines on that company's own card."""
    fold = page[page.index('<p class="why">'):].split("</p>")[0]
    return words(fold), [words(line) for line in re.findall(r'<p class="reason as-recorded">.*?</p>', cards(page)[0], flags=re.DOTALL)]


def legal_holdings(**changes):
    """The invented chain of these tests under a legal name that no note types, in another town."""
    return replace(next(c for c in fx.load_companies() if c.document_number == CHAIN), **{"entity_name": "LEGAL HOLDINGS LLC", "name_key": "LEGAL HOLDINGS LLC", "principal_address_1": "9 QUARTZ RD", "principal_city": "TAMPA", "principal_zip": "33601"} | changes)


def test_a_reason_names_the_very_record_it_states():
    # The review of Dec 24, 2026 found each of these. A sentence about a name or a place cited a record that says something else.
    permit, account = fx.a_location("9001", "BURGER PALACE #14", CHAIN), fx.a_location("tax-1", "BURGER PALACE #12", CHAIN)
    # Only a location's name is close: "similar" is said of that name, and never of LEGAL HOLDINGS LLC.
    fold, _ = reasons_on(page_for([permit], companies=[legal_holdings()], business_name="Burger Palace #12", zip_code="33426").text)
    assert fold.startswith("The name BURGER PALACE #14, on record for one of its locations, is similar. (Source: Florida food store permit 9001")
    # Two records of one location: the one with the typed number is named and cited.
    fold, _ = reasons_on(page_for([replace(permit, place_name="BURGER PALACE"), account], companies=[legal_holdings()], business_name="Burger Palace #12", zip_code="33426").text)
    assert fold.startswith("The name BURGER PALACE #12, on record for one of its locations, is the name you typed. (Source: Invented County business property tax account tax-1")
    # Two records of one location with two ZIP codes: the one with the typed ZIP code is cited.
    in_miami = fx.a_location("9001", "QUILL PIZZA", CHAIN, zip5="33101", city="MIAMI")
    page = page_for([in_miami, fx.a_location("tax-1", "QUILL PIZZA", CHAIN, city="MIAMI")], companies=[legal_holdings()], business_name="Quill Pizza", zip_code="33426").text
    assert "It has a location on record in Miami, ZIP code 33426. (Source: Invented County business property tax account tax-1" in reasons_on(page)[0]


@pytest.mark.parametrize("name, city, said", [
    ("QUILLIX ROOFING LLC", "DELRAY BEACH", "The name you typed. Its principal address is at the house number and street you typed, in Delray Beach, ZIP code 33499."),
    ("QUILLIX ROOFING LLC", None, "The name you typed. Its principal address is at the house number and street you typed, in ZIP code 33499."),
    ("QUILLIX ROOFING PARTNERS LLC", None, "Its name holds every word you typed. Its principal address is at the house number and street you typed, in ZIP code 33499."),
])
def test_when_the_street_and_a_neighboring_zip_code_decide_the_place_the_reason_says_the_street(name, city, said):
    owner = legal_holdings(entity_name=name, name_key=name, principal_address_1="10 BEACH BLVD", principal_city=city, principal_zip="33499")
    page = page_for([], companies=[owner], business_name="Quillix Roofing", street="10 Beach Blvd", city="Boynton Beach", zip_code="33426").text
    assert "Name and place match" in words(page) and reasons_on(page) == (said, [])


def test_a_card_says_so_when_its_label_rests_on_a_location_that_it_does_not_show():
    # A trade name fills the pill, so the name of the location that matched is nowhere else on the card.
    trade = TradeName(document_number=CHAIN, trade_name="QUILL AND FERNS", registration_number="X26000900009", status="active", filed_date=fx.BUILT_ON, expiration_date=fx.BUILT_ON.replace(year=2031),
                      source_url="https://dos.fl.gov/sunbiz/search/", fetched_at=fx.load_companies()[0].fetched_at, fetched_at_is_approximate=False)
    stores = [fx.a_location("9001", "OTHER SIGN", CHAIN), fx.a_location("tax-1", "QUILL & FERN", CHAIN)]
    note = {"business_name": "Quill and Fern", "city": "", "street": "", "is_specific": True, "zip_code": "33426"}
    page = client_for(make(extract=lambda typed: dict(note), companies=[legal_holdings()], by_name=[], trade_names=[(legal_holdings(), trade)], places=FakePlaces(stores, [legal_holdings()], MIDDLES))[0]).post("/search", data={"note": "a note"}).text
    assert "Trades as QUILL AND FERNS" in words(page) and [line.split(" (Source")[0] for line in reasons_on(page)[1]] == ["The name matches through QUILL & FERN, a location on record."]
    # The company's own stores stand first on its card, and the one in the typed ZIP code has another name.
    pizza = legal_holdings(entity_name="QUILL PIZZA LLC", name_key="QUILL PIZZA LLC", principal_city="MIAMI", principal_zip="33101")
    stores = [fx.a_location(str(n), f"QUILL PIZZA #{n}", CHAIN, f"{n} INVENTED AVE", zip5="33101", city="MIAMI") for n in range(1, 30)] + [fx.a_location("9001", "OTHER SIGN", CHAIN)]
    page = page_for(stores, companies=[pizza], business_name="Quill Pizza", zip_code="33426").text
    assert "Name and place match" in words(page) and reasons_on(page)[1] == ["The place matches through another location on record. (Source: Florida food store permit 9001 ↗ · fetched 2026-12-24)"]
    # A company named under the list shows no location, so its card says where the place comes from.
    chain = legal_holdings(entity_name="QUILLIX LLC", name_key="QUILLIX LLC")
    alike = [replace(chain, document_number=f"T2700000000{n}", status_code="I" if n == 6 else "A") for n in range(7)]
    page = page_for([fx.a_location("9001", "QUILLIX", "T27000000006")], companies=alike, business_name="Quillix", zip_code="33426").text
    card = next(card for card in cards(page) if "Name and place match" in words(card) and "Inactive" in words(card))
    assert "The place matches through another location on record. (Source: Florida food store permit 9001" in words(card)


def test_a_reason_about_a_location_prints_its_town_and_claims_no_nearness():
    # "Orange" can mean Orange County, and the rules also find ORANGE PARK with it, 115 miles away. The reader sees which town it is.
    park = fx.a_location("9001", "QUILL & FERN", CHAIN, zip5="32073", city="ORANGE PARK")
    fold, _ = reasons_on(page_for([park], companies=[legal_holdings()], business_name="Quill and Fern", city="Orange").text)
    assert "It has a location on record in Orange Park. (Source" in fold and "near" not in fold
    fold, _ = reasons_on(page_for([replace(park, street="100 MAIN ST")], companies=[legal_holdings()], business_name="Quill and Fern", street="100 Main St").text)
    assert "It has a location on record at the house number and street you typed, in Orange Park. (Source" in fold
    # A ZIP code that another record gave is not said of this one, and a record with a position alone is near, which is all it shows.
    borrowed, position = replace(park, zip5="33426", zip_from="mailing_address"), replace(park, zip5=None, city="", latitude=26.53, longitude=-80.07)
    fold, _ = reasons_on(page_for([borrowed], companies=[legal_holdings()], business_name="Quill and Fern", zip_code="33426").text)
    assert "It has a location on record in Orange Park. (Source" in fold
    fold, _ = reasons_on(page_for([position], companies=[legal_holdings()], business_name="Quill and Fern", zip_code="33426").text)
    assert "It has a location on record near the place you typed. (Source" in fold


def test_a_bad_row_that_decides_the_place_costs_the_company_its_reasons_and_not_the_page():
    bad = replace(fx.a_location("9001", "QUILL PIZZA", CHAIN), source_url="ftp://records.example.test/9001")
    page = page_for([bad], companies=[legal_holdings(entity_name="QUILL PIZZA LLC", name_key="QUILL PIZZA LLC")], business_name="Quill Pizza", zip_code="33426")
    assert page.status_code == 200 and "QUILL PIZZA LLC" in words(cards(page.text)[0]) and '<p class="why">' not in page.text


# --- An address ---------------------------------------------------------------------------------

def an_address(places, street="100 invented plaza #8", companies=None, **fields):
    return page_for(places, companies=companies, business_name="", street=street, is_specific=False, **fields)


def test_an_address_lists_the_typed_unit_then_the_companies_there_and_then_the_other_businesses():
    companies = fx.load_companies()
    here = replace(next(c for c in companies if c.document_number == fx.NO_FLAG_COMPANY), principal_address_1="100 INVENTED PLAZA")
    companies = [here if c.document_number == here.document_number else c for c in companies]
    own = fx.a_location("9003", "INVENTED SIGN", here.document_number, unit="3")
    nails = fx.a_location("9100", "INVENTED NAILS", unit="2")
    page = an_address([nails, own, STORE, ACCOUNT], companies=companies)
    text = words(page.text)
    order = [text.index(part) for part in ("Businesses on record that match this address", "Matches in unit 8 INVENTED AIR #1", "By principal address", "1 active company matches.",
                                           f"{here.entity_name} Document number", "Location on record: INVENTED SIGN , 100 Invented Plaza Unit 3, Boynton Beach, FL 33426",
                                           "Other matching locations on record INVENTED NAILS")]
    assert order == sorted(order)
    card = next(card for card in cards(page.text) if "INVENTED SIGN" in card)
    in_view, fold = card.split('<details class="fold more-sources">')                # the company's own record in view, and the location's one tap away, as on the card of a name search
    assert f"Sources Florida Division of Corporations (Sunbiz) record, document number {here.document_number} ↗ Fetched about Oct 22, 2026" in words(in_view) and "gis.fdacs.gov" not in in_view
    assert words(fold).startswith("1 more source INVENTED SIGN Florida food store permit 9003 ↗ Fetched Dec 24, 2026") and 'href="https://gis.fdacs.gov/9003"' in fold   # each line cites its own record
    assert '<span class="unseen">Location on record: </span>' in page.text   # read aloud, an address says which kind it is
    assert words(re.sub(MORE_SOURCES, "", page.text, flags=re.DOTALL)).count("INVENTED SIGN") == 1    # said on its company's card, and not a second time below
    unit, *_, last = cards(page.text)
    link = re.search(rf'<a href="(/company/{CHAIN}\?at=0&amp;from=[^"]+)">INVENTED AIR CONDITIONING, LLC</a>', unit).group(1)
    assert "Active with the state" in unit
    assert f'<p class="open-report"><a href="{link}">Open the report<span class="unseen"> for INVENTED AIR CONDITIONING, LLC</span></a></p>' in unit and "open-report" not in last   # the company's name, and which location was picked
    assert 'form="sunbiz-unit-1"' in unit and 'id="sunbiz-unit-1"' in unit   # its own form, so two links to one company never share an id
    in_view, fold = unit.split('<details class="fold more-sources">')
    assert "Sources Florida food store permit 9001 ↗ Fetched Dec 24, 2026 Florida Division of Corporations (Sunbiz) record, document number T26000000001 ↗ Fetched about Oct 22, 2026" in words(in_view)
    assert words(fold).startswith("1 more source") and "tax-1" not in in_view and "tax-1" in fold
    assert "Source Florida food store permit 9100 ↗ Fetched Dec 24, 2026" in words(last) and "<details" not in last          # one record, and nothing behind a tap
    assert wording.SITE_WITHOUT_A_COMPANY in words(last) and "/company/" not in last
    ids = re.findall(r'id="([^"]+)"', page.text)
    assert len(ids) == len(set(ids))


def test_an_address_where_no_company_has_its_principal_address_still_lists_the_businesses_there():
    page = an_address([STORE], street="100 invented plaza")
    text = words(page.text)
    assert page.status_code == 200 and "No active company has a matching principal address." in text
    assert "Read as: 100 invented plaza Edit INVENTED AIR #1" in text and "By location on record" not in text   # one kind of result: a heading would repeat the title above it
    assert '<h2 class="as-recorded">INVENTED AIR #1</h2>' in page.text      # and the card takes the heading's level, so none is skipped
    assert "Other matching" not in text and "Why this company matched" not in text
    # The business comes first and the empty search under it: "No active company" at the top read as a search that found nothing (Andres, Dec 27, 2026).
    assert "By principal address" not in text and text.index("INVENTED AIR #1") < text.index("No active company has a matching principal address.")
    assert '<p class="callout">' not in page.text and "How we matched these" not in text and wording.PRINCIPAL_ADDRESS_NOTE in text
    # The rule for principal addresses is under its own name: no business on this page matched by it.
    assert re.search(r"<summary>How we compared principal addresses</summary>.*?its principal address on record begins with the house number 100</li>.*?</details>", page.text, flags=re.DOTALL)
    nothing = words(an_address([], street="100 invented plaza").text)
    assert "No company matches." in nothing and "location" not in nothing


def test_an_inactive_company_at_an_address_is_counted_with_its_source_under_the_businesses_there():
    gone = [replace(c, principal_address_1="100 INVENTED PLAZA", status_code="I") if c.document_number == fx.NO_FLAG_COMPANY else c for c in fx.load_companies()]
    nails = fx.a_location("9100", "INVENTED NAILS", unit="2")
    for street, order in (("100 invented plaza", ("Businesses on record that match this address",)), ("100 invented plaza #8", ("Matches in unit 8", "Other matching locations on record"))):
        page = an_address([STORE, nails], companies=gone, street=street)
        text = words(page.text)
        under = ("No active company has a matching principal address. 1 inactive company also matches and is not listed. Source: Florida Division of Corporations (Sunbiz) company records ↗ · "
                 "fetched about 2026-10-22 Type the business's name to look for it with the name search, which lists inactive companies too.")
        places = [text.index(part) for part in (*order, wording.SITES_NOTE, under)]
        assert places == sorted(places) and max(text.index("INVENTED AIR #1"), text.index("INVENTED NAILS")) < places[-2], text
        assert '<p class="callout">' not in page.text and text.count("1 inactive company") == 1
        assert ('<h3 class="as-recorded">INVENTED AIR #1</h3>' in page.text) == ("#8" in street)     # a card stands one level under the heading above it: the unit's, or the page's title
    assert '<h3 class="as-recorded">INVENTED AIR #1</h3>' in an_address([STORE]).text                # also when the typed unit is all there is
    unknown = [replace(c, principal_address_1="100 INVENTED PLAZA", status_code=None) if c.document_number == fx.INACTIVE_COMPANY else c for c in gone]
    both = an_address([STORE], companies=unknown, street="100 invented plaza").text
    assert len(re.findall(r'<p class="count">1 .*?Source: <a href=', both)) == 2          # each count on a line of its own, with its own source


def test_a_name_that_found_nobody_and_a_zip_code_say_nothing_of_principal_addresses_when_none_is_listed():
    companies = fx.load_companies()
    app = nobody_by_name(extract=lambda typed: {"business_name": "Zzqx", "city": "", "street": "100 Invented Plaza", "zip_code": "33426", "is_specific": True}, companies=companies, places=FakePlaces([STORE], companies, MIDDLES))
    text = words(client_for(app).post("/search", data={"note": "a note"}).text)
    assert wording.address_tried_text(False) in text and wording.ADDRESS_ZIP_NOT_COMPARED not in text       # "check the one in each address below" stood above a location, which was compared with it
    assert text.index("INVENTED AIR #1") < text.index("No active company has a matching principal address.")


def test_an_active_company_with_that_principal_address_still_stands_before_the_other_businesses():
    here = [replace(c, principal_address_1="100 INVENTED PLAZA") if c.document_number == fx.NO_FLAG_COMPANY else c for c in fx.load_companies()]
    text = words(an_address([STORE], companies=here, street="100 invented plaza").text)
    order = [text.index(part) for part in ("By principal address", "1 active company matches.", "By location on record", "INVENTED AIR #1")]
    assert order == sorted(order)
    alone = an_address([fx.a_location("9003", "INVENTED SIGN", fx.NO_FLAG_COMPANY, unit="3")], companies=here, street="100 invented plaza")   # its own location is said on its card, so the page has one kind of result
    assert "INVENTED SIGN" in alone.text and "By principal address" not in words(alone.text) and "By location on record" not in words(alone.text)


def test_a_business_with_the_name_of_its_company_says_that_name_once_and_links_it():
    company = next(c for c in fx.load_companies() if c.document_number == CHAIN)
    card, = cards(an_address([replace(STORE, place_name=company.entity_name)], street="100 invented plaza").text)
    assert re.search(rf'<h2 class="as-recorded"><a href="/company/{CHAIN}\?at=0&amp;from=[^"]+">{company.entity_name}</a></h2>', card)
    assert "Company:" not in words(card) and "Active with the state Open the report" in words(card)
    other, = cards(an_address([ACCOUNT], street="100 invented plaza").text)       # INC and LLC can be two companies, so the company is still named
    assert "INVENTED AIR CONDITIONING INC" in other and f"Company: {company.entity_name} Active with the state" in words(other)


def test_units_of_one_business_share_a_card_that_keeps_every_record():
    same = [fx.a_location(f"tax-{unit}", name, CHAIN, unit=unit) for unit, name in (("A", "INVENTED'S LIQUOR"), ("B", "INVENTEDS LIQUOR"), ("C", "INVENTEDS LIQUOR"))]
    page = an_address(same, street="100 invented plaza").text
    card, = cards(page)
    in_view, fold = card.split('<details class="fold more-sources">')
    assert "100 Invented Plaza Boynton Beach, FL 33426" in words(in_view).replace(" , ", " ") and "3 units on record: A, B and C" in words(in_view) and "Plaza Unit A" not in words(in_view)
    assert "tax-A" in in_view and words(fold).startswith("2 more sources Unit B") and "tax-B" in fold and "tax-C" in fold and fold.count("Fetched") == 2      # no record is lost
    assert len(set(re.findall(rf'/company/{CHAIN}\?at=(\d+)', card))) == 1


def test_units_with_another_name_company_or_town_keep_their_own_card():
    first = fx.a_location("1", "INVENTED LIQUOR", CHAIN, unit="1")
    for other in (fx.a_location("2", "INVENTED VAPE", CHAIN, unit="2"), fx.a_location("2", "INVENTED LIQUOR", fx.NO_FLAG_COMPANY, unit="2"), fx.a_location("2", "INVENTED LIQUOR", unit="2"),
                  fx.a_location("2", "INVENTED LIQUOR", CHAIN, unit="2", city="LANTANA")):
        page = an_address([first, other], street="100 invented plaza").text
        assert len(cards(page)) == 2 and "units on record" not in page, other
    nobody = [fx.a_location(str(n), "INVENTED LIQUOR", unit=str(n)) for n in (1, 2)]            # no record says that one company runs both
    assert len(cards(an_address(nobody, street="100 invented plaza").text)) == 2


def test_two_accounts_in_one_unit_are_one_unit_and_both_records_stay():
    a, twin = (fx.a_location(f"tax-{n}", name, CHAIN, unit="A") for n, name in ((1, "SMITH, INC."), (2, "SMITH INC")))
    b = fx.a_location("tax-3", "SMITH INC", CHAIN, unit="B")
    for typed in ("100 invented plaza", "100 invented plaza unit A"):
        card, = cards(an_address([a, twin], street=typed).text)
        assert "units on record" not in card and "100 Invented Plaza Unit A" in words(card) and "tax-1" in card and "tax-2" in card and "1 more source" in card
    card, = cards(an_address([a, twin, b], street="100 invented plaza").text)
    assert "2 units on record: A and B" in words(card) and "2 more sources" in card
    in_view, fold = card.split('<details class="fold more-sources">')
    assert "Sources Unit A" in words(in_view) and words(fold).count("Unit A") == 1 and words(fold).count("Unit B") == 1     # every county record says whose unit it is
    plus, plain = fx.a_location("tax-1", "A+ TUTORING", CHAIN, unit="A"), fx.a_location("tax-2", "A TUTORING", CHAIN, unit="B")
    assert len(cards(an_address([plus, plain], street="100 invented plaza").text)) == 2


def test_the_cards_left_out_are_counted_by_location_and_a_unit_can_come_from_the_second_record():
    pairs = [fx.a_location(f"tax-{n}-{unit}", f"SHOP {n}", CHAIN, unit=f"{n}{unit}") for n in range(1, 56) for unit in "AB"]
    page = an_address(pairs, street="100 invented plaza").text
    assert len(cards(page)) == 50 and "10 more not listed here." in words(page)
    permit, account = fx.a_location("9001", "INVENTED LIQUOR", CHAIN), fx.a_location("tax-1", "INVENTED LIQUOR", CHAIN, unit="1")
    other = fx.a_location("tax-2", "INVENTED LIQUOR", CHAIN, unit="2")
    text = words(an_address([permit, account, other], street="100 invented plaza").text)
    assert "2 units on record: 1 and 2" in text
    assert "Sources Florida food store permit 9001" in text and text.count("Unit 1") == text.count("Unit 2") == 1      # the permit names no unit, so the page names none beside it


def test_a_shared_card_reads_a_unit_as_the_search_does():
    first, second = fx.a_location("tax-1", "INVENTED LIQUOR", CHAIN, unit="A-1"), fx.a_location("tax-2", "INVENTED, LIQUOR", CHAIN, unit="A1")
    other = fx.a_location("tax-3", "INVENTED LIQUOR", CHAIN, unit="B")
    card, = cards(an_address([first, second, other], street="100 invented plaza").text)
    assert "2 units on record: A-1 and B" in words(card)                    # A-1 and A1 are one unit
    bare_unit = fx.a_location("tax-4", "INVENTED VAPE", CHAIN)
    assert len(cards(an_address([other, bare_unit], street="100 invented plaza").text)) == 2      # no unit on record, and another name
    plz = [fx.a_location(f"tax-{unit}", "INVENTED LIQUOR", CHAIN, street, unit=unit) for unit, street in (("1", "100 INVENTED PLAZA"), ("2", "100 INVENTED PLZ"))]
    assert len(cards(an_address(plz, street="100 invented").text)) == 2     # two street lines on record: the card prints one, so they stay apart


def test_a_location_whose_zip_code_is_from_another_record_keeps_a_card_with_its_note():
    own, borrowed = fx.a_location("tax-1", "INVENTED LIQUOR", CHAIN, unit="A"), replace(fx.a_location("tax-2", "INVENTED, LIQUOR", CHAIN, unit="A"), zip_from="mailing_address")
    note, other = wording.SITE_ZIP_FROM["mailing_address"], fx.a_location("tax-3", "INVENTED LIQUOR", CHAIN, unit="B")
    for places in ([own, borrowed, other], [borrowed, other, own]):
        page = cards(an_address(places, street="100 invented plaza").text)
        alone, = (card for card in page if note in words(card))
        shared, = (card for card in page if note not in words(card))
        assert "tax-2" in alone and "tax-1" not in alone and "tax-3" not in alone and "units on record" not in words(alone)
        assert "2 units on record: A and B" in words(shared) and "tax-2" not in shared


@pytest.mark.parametrize("one, two", [
    ({"city": None, "zip5": None}, {"city": None, "zip5": None}),                                                                                         # nothing says that it is one place
    ({"city": None}, {"city": None}),
    ({"zip5": None}, {"zip5": None}),
    ({"city": None, "zip_from": "same_address"}, {"city": None, "zip5": "33130", "zip_from": "same_address"}),                     # two ZIP codes that no page prints
    ({"zip_from": "same_address"}, {"zip5": "33435", "zip_from": "same_address"}),
    ({}, {"zip5": "33435"}),
])
def test_two_units_share_a_card_only_when_the_records_of_each_name_one_town_and_one_zip_code(one, two):
    places = [replace(fx.a_location(f"tax-{unit}", "INVENTED LIQUOR", CHAIN, unit=unit), **changed) for unit, changed in (("1", one), ("2", two))]
    page = an_address(places, street="100 invented plaza").text
    assert len(cards(page)) == 2 and "units on record" not in words(page)


@pytest.mark.parametrize("one, two, shared", [
    ({}, {}, True),
    ({"zip_from": "same_address"}, {}, True),                                             # the account beside it has the ZIP code itself
    ({"street": "100 N INVENTED PLAZA"}, {"street": "100 S INVENTED PLAZA"}, False),      # the permits leave the direction out, and the accounts show two places
    ({"zip5": "33435"}, {}, False),
    ({"city": "LANTANA"}, {}, False),
])
def test_every_record_of_two_units_must_name_one_address_for_them_to_share_a_card(one, two, shared):
    permits = [fx.a_location(f"910{unit}", "INVENTED LIQUOR", CHAIN, unit=unit) for unit in "12"]
    accounts = [fx.a_location(f"tax-{unit}", "INVENTED LIQUOR", CHAIN, unit=unit) for unit in "12"]
    if "zip_from" in one:
        permits[0] = replace(permits[0], **one)
    else:
        accounts = [replace(account, **changed) for account, changed in zip(accounts, (one, two))]
    sites = tuple(Site(pair) for pair in zip(permits, accounts))
    made = businesses_here(sites, {site: site_for_page(site) for site in sites})
    assert [business.locations for business in made] == ([2] if shared else [1, 1])
    assert sum(len(business.records) for business in made) == 4                           # and no record is lost


def test_a_location_with_no_unit_on_record_shares_no_card():
    named, bare = fx.a_location("tax-1", "INVENTED LIQUOR, INC", CHAIN, unit="1"), fx.a_location("tax-2", "INVENTED LIQUOR INC", CHAIN)
    sites = (Site((named,)), Site((bare,)))
    assert [(business.locations, business.units) for business in businesses_here(sites, {site: site_for_page(site) for site in sites})] == [(1, ""), (1, "")]


def test_a_point_inside_a_number_is_part_of_a_name():
    names = [fx.a_location(f"tax-{unit}", name, CHAIN, unit=unit) for unit, name in (("1", "CLUB 3.5"), ("2", "CLUB 35"), ("3", "CLUB 3.5."))]
    first, second = cards(an_address(names, street="100 invented plaza").text)
    assert "2 units on record: 1 and 3" in words(first) and "CLUB 35" in words(second)


def test_a_long_list_of_units_is_cut_and_counted_and_a_typed_unit_keeps_its_own_card():
    many = [fx.a_location(f"tax-{n}", "INVENTED OFFICES", CHAIN, unit=str(n)) for n in range(1, 13)]
    page = an_address(many, street="100 invented plaza").text
    assert "12 units on record: 1, 2, 3, 4, 5, 6, 7, 8 and 4 more" in words(page) and "11 more sources" in words(page) and "more not listed here" not in page
    typed = an_address(many, street="100 invented plaza #3").text
    assert len(cards(typed)) == 2 and "Matches in unit 3 INVENTED OFFICES" in words(typed) and "11 units on record: 1, 2, 4," in words(typed)


def test_an_address_says_nothing_of_a_typed_unit_it_did_not_find():
    # Three reviews showed that no sentence here is safe: a record can lack its unit ("BLDG 4 STE 200"), and a principal address is not compared by unit (question Q62).
    companies = [replace(c, principal_address_1="100 INVENTED PLAZA #9") if c.document_number == fx.NO_FLAG_COMPANY else c for c in fx.load_companies()]
    for fields in ({"street": "100 invented plaza #9"}, {"street": "100 invented plaza", "unit": "#9"}):
        text = words(an_address([STORE], companies=companies, **fields).text)
        assert "INVENTED AIR #1" in text and "in unit 9" not in text.lower() and "Read as: 100 invented plaza #9" in text


def test_a_unit_read_from_the_note_leads_the_address_page_and_is_no_word_of_the_street():
    # The model leaves the unit out of the street, so it arrives beside it. As a word of the street it made a company on SW 8 ST match (question Q62).
    companies = [replace(c, principal_address_1="100 SW 8 ST") if c.document_number == fx.NO_FLAG_COMPANY else c for c in fx.load_companies()]
    nails = fx.a_location("9100", "INVENTED NAILS", unit="2")
    for name, specific in (("", False), ("Qwxzv Center", True)):                        # a note without a name, and a name that finds nobody
        page = page_for([nails, STORE], companies=companies, by_name=[] if specific else None, business_name=name, street="100 invented plaza", unit="#8", is_specific=specific)
        text = words(page.text)
        assert text.index("Matches in unit 8 INVENTED AIR #1") < text.index("INVENTED NAILS") and "SW 8 ST" not in text.upper()
        assert f"{'Qwxzv Center, ' if name else ''}100 invented plaza #8" in text        # read back, so the same search can be typed again
    assert "in unit" not in words(an_address([nails, STORE], street="100 invented plaza").text)


def test_an_address_counts_the_locations_of_a_company_that_is_not_active_and_names_none():
    companies = [replace(company, status_code="I") if company.document_number == CHAIN else company for company in fx.load_companies()]
    second = fx.a_location("9002", "INVENTED ANNEX", CHAIN, unit="9")
    nails = fx.a_location("9100", "INVENTED NAILS", unit="2")
    text = words(an_address([STORE, second, nails], companies=companies, street="100 invented plaza").text)
    assert "2 locations that match belong to companies that are not active with the state, so they are not listed." in text
    assert "INVENTED NAILS" in text and "INVENTED AIR" not in text and "INVENTED ANNEX" not in text
    assert "so they are not listed. Source: Florida Division of Corporations (Sunbiz) company records" in text
    unit = words(an_address([STORE, nails], companies=companies).text)
    assert "in unit 8" not in unit and "1 location that matches belongs to a company that is not active" in unit
    app, _ = make(extract=lambda typed: {"business_name": "Zzqx", "city": "", "street": "100 Invented Plaza", "is_specific": True}, by_name=[], companies=companies, places=FakePlaces([STORE], companies, MIDDLES))
    assert "1 location that matches belongs to a company that is not active" in words(client_for(app).post("/search", data={"note": "a note"}).text)   # after a name that found nobody too
    alone = words(an_address([STORE], companies=companies, street="100 invented plaza").text)
    assert "No company matches." in alone and "1 location that matches belongs to a company that is not active with the state, so it is not listed." in alone and "INVENTED AIR" not in alone


def test_an_address_counts_what_it_leaves_out_beside_the_companies_it_lists():
    companies = [replace(company, principal_address_1="100 INVENTED PLAZA") if company.document_number == fx.NO_FLAG_COMPANY else replace(company, status_code="I") if company.document_number == CHAIN else company
                 for company in fx.load_companies()]
    counted = "1 location that matches belongs to a company that is not active"
    assert counted in words(an_address([STORE], companies=companies, street="100 invented plaza").text)
    app = nobody_by_name(extract=lambda typed: {"business_name": "Zzqx", "city": "", "street": "100 Invented Plaza", "is_specific": True}, companies=companies, places=FakePlaces([STORE], companies, MIDDLES))
    assert counted in words(client_for(app).post("/search", data={"note": "a note"}).text)


def test_the_count_of_more_sources_is_of_records_and_not_of_locations():
    companies = [replace(company, principal_address_1="100 INVENTED PLAZA") if company.document_number == fx.NO_FLAG_COMPANY else company for company in fx.load_companies()]
    sign = [fx.a_location(number, "INVENTED SIGN", fx.NO_FLAG_COMPANY, unit="3") for number in ("9003", "tax-3")]                   # one location, two records
    lamp = fx.a_location("9004", "INVENTED LAMP", fx.NO_FLAG_COMPANY, unit="4")
    page = an_address([STORE, *sign, lamp], companies=companies).text
    fold = next(card for card in cards(page) if "INVENTED SIGN" in card).split('<details class="fold more-sources">')[1]
    assert words(fold).startswith("3 more sources") and fold.count('<p class="source">') == fold.count("Fetched") == 3
    unit = next(card for card in cards(page) if "INVENTED AIR #1" in card)
    assert "Sources Florida food store permit 9001" in words(unit) and "<details" not in unit      # its own record and its company's are two sources, both in view


def test_an_address_page_says_only_what_its_lists_hold():
    companies = [replace(company, principal_address_1="100 INVENTED PLAZA") if company.document_number in (CHAIN, fx.NO_FLAG_COMPANY) else company for company in fx.load_companies()]
    sign = fx.a_location("9003", "INVENTED SIGN", fx.NO_FLAG_COMPANY, unit="3")
    page = an_address([STORE, sign], companies=companies, street="100 invented plaza")
    text = words(page.text)
    in_view = words(re.sub(MORE_SOURCES, "", page.text, flags=re.DOTALL))
    assert in_view.count("INVENTED SIGN") == 1 and in_view.count("INVENTED AIR #1") == 1                                      # each location on its own company's card, and on no other
    assert "more not listed here" not in text and '<p class="note"></p>' not in page.text
    alone = an_address([STORE]).text
    in_unit = words(alone)
    assert "Businesses on record that match this address" in in_unit and wording.SITES_NOTE in in_unit and "Other matching" not in in_unit and '<p class="note"></p>' not in alone
    app = nobody_by_name(extract=lambda typed: {"business_name": "Zzqx", "city": "", "street": "100 Invented Plaza", "zip_code": "33426", "is_specific": True}, companies=companies, places=FakePlaces([STORE], companies, MIDDLES))
    assert words(client_for(app).post("/search", data={"note": "a note"}).text).count(wording.ADDRESS_ZIP_NOT_COMPARED) == 1   # the sentence about the name has said it
    none = words(an_address([], companies=companies).text)                                                              # a unit was typed, and no location is on record at all
    assert "Companies by principal address" in none and "in unit 8" not in none and wording.SITES_NOTE not in none


def test_a_company_with_no_status_on_record_is_not_called_inactive():
    companies = [replace(company, status_code=None) if company.document_number == CHAIN else company for company in fx.load_companies()]
    nails, gone = fx.a_location("9100", "INVENTED NAILS", unit="2"), fx.a_location("9200", "INVENTED PAWN", "T26000000990", unit="4")
    text = words(an_address([STORE, nails, gone], companies=companies, street="100 invented plaza").text)
    assert "2 locations that match belong to companies with no status on record, so they are not listed. Source: Florida Division" in text and "not active" not in text
    closed = [replace(company, status_code="I") if company.document_number == CHAIN else company for company in fx.load_companies()]
    both = words(an_address([STORE, nails, gone], companies=closed, street="100 invented plaza").text)
    assert wording.SITE_NOT_ACTIVE_ONE in both and wording.SITE_NO_STATUS_ONE in both
    alone = words(an_address([gone], companies=companies, street="100 invented plaza").text)                             # a company the app does not hold: the location's own record is cited
    assert "1 location that matches belongs to a company with no status on record, so it is not listed. Source: Florida food store permit 9200" in alone


def test_an_address_with_a_zip_code_says_that_principal_addresses_were_not_compared_with_it():
    here = [replace(company, principal_address_1="100 INVENTED PLAZA") if company.document_number == CHAIN else company for company in fx.load_companies()]
    assert wording.ADDRESS_ZIP_NOT_COMPARED in words(an_address([], companies=here, street="100 invented plaza", zip_code="33426").text)
    assert wording.ADDRESS_ZIP_NOT_COMPARED not in words(an_address([], companies=here, street="100 invented plaza").text)
    assert wording.ADDRESS_ZIP_NOT_COMPARED not in words(an_address([STORE], street="100 invented plaza", zip_code="33426").text)   # no principal address is listed


def test_a_companys_card_at_an_address_lists_five_of_its_locations_and_a_unit_fifty():
    here = [replace(company, principal_address_1="100 INVENTED PLAZA") if company.document_number == CHAIN else company for company in fx.load_companies()]
    text = words(an_address([fx.a_location(str(n), f"SHOP {n}", CHAIN, unit=str(n)) for n in range(1, 8)], companies=here, street="100 invented plaza").text)
    assert text.count("Location on record:") == 5 and "2 more not listed here." in text and "SHOP 6" not in text
    numbers = count(1)
    crowd = words(an_address([fx.a_location(f"9{n}", f"SHOP{next(numbers)} INVENTED", unit="8") for n in range(53)]).text)
    assert crowd.count("Florida food store permit") == 50 and "3 more not listed here." in crowd


def test_an_address_with_too_many_companies_says_so_and_lists_the_businesses():
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    crowd = [replace(base, document_number=f"T260000{n:05d}", principal_address_1="100 INVENTED PLAZA") for n in range(60)]
    text = words(an_address([STORE], street="100 invented plaza", companies=crowd).text)
    assert "Too many companies have a matching principal address to list them. Add the business's name to find one." in text and "INVENTED AIR #1" in text
    assert text.index("Add the business's name to find one.") < text.index("INVENTED AIR #1")   # companies do match, and the way to one of them must not wait under fifty businesses
    app = nobody_by_name(extract=lambda typed: {"business_name": "Zzqx", "city": "", "street": "100 Invented Plaza", "is_specific": True}, companies=crowd, places=FakePlaces([STORE], crowd, MIDDLES))
    named = words(client_for(app).post("/search", data={"note": "a note"}).text)
    assert "Too many companies have a matching principal address to list them." in named and "Add the business's name" not in named   # a name was typed already
    gone = [replace(company, status_code="I") for company in fx.load_companies() if company.document_number == CHAIN]
    counted = words(client_for(make(extract=lambda typed: {"business_name": "", "city": "", "street": "100 Invented Plaza", "is_specific": False}, companies=[*crowd, *gone],
                                    places=FakePlaces([STORE], gone, MIDDLES))[0]).post("/search", data={"note": "a note"}).text)
    assert "too many companies to list them" in counted and "1 location that matches belongs to a company that is not active" in counted


def test_an_address_lists_fifty_businesses_and_counts_the_rest():
    text = words(an_address([fx.a_location(str(n), f"SHOP {n}", unit=str(n)) for n in range(1, 54)], street="100 invented plaza").text)
    assert "SHOP 50" in text and "SHOP 51" not in text and "3 more not listed here." in text


def test_the_zip_code_and_the_city_of_an_address_narrow_the_businesses_and_are_repeated_back():
    far = replace(STORE, place_id="9004", place_name="FAR SHOP", city="MIAMI", zip5="33101", latitude=25.77, longitude=-80.20)
    text = words(an_address([STORE, far], street="100 invented plaza", zip_code="33426").text)
    assert "INVENTED AIR #1" in text and "FAR SHOP" not in text and text.count('the ZIP code "33426"') == 1   # under "You typed", in the fold


def test_a_location_at_an_address_is_printed_with_the_typed_zip_code():
    text = words(an_address([replace(STORE, zip5="33427"), ACCOUNT], street="100 invented plaza", zip_code="33426").text)
    assert "Boynton Beach, FL 33426" in text and "33427" not in text


def test_what_an_address_leaves_out_is_counted_beside_the_locations_with_no_company():
    gone = [replace(company, status_code="I") for company in fx.load_companies() if company.document_number == CHAIN]
    app = nobody_by_name(extract=lambda typed: {"business_name": "Zzqx", "city": "", "street": "100 Invented Plaza", "zip_code": "33426", "is_specific": True}, companies=gone,
                         places=FakePlaces([STORE, fx.a_location("9100", "ZZQX", None, "9 INVENTED AVE")], gone, MIDDLES))
    text = words(client_for(app).post("/search", data={"note": "a note"}).text)
    assert "This location is on record under a name that holds" in text and "1 location that matches belongs to a company that is not active" in text


def test_a_name_that_finds_nobody_goes_on_to_the_businesses_at_the_address():
    app, _ = make(extract=lambda typed: {"business_name": "Claire Plaza Center", "city": "", "street": "100 Invented Plaza #8", "is_specific": True, "zip_code": "33426"},
                  by_name=[], places=FakePlaces([STORE], fx.load_companies(), MIDDLES))
    text = words(client_for(app).post("/search", data={"note": "a note"}).text)
    assert "No company with a name close to that was found, so Datum looked for the street address you gave." in text
    assert "Matches in unit 8 INVENTED AIR #1" in text and "INVENTED AIR CONDITIONING, LLC" in text


# --- A location that names no company -------------------------------------------------------------

def test_no_page_draws_an_empty_part_and_a_source_is_introduced_once():
    companies = [replace(company, principal_address_1="100 INVENTED PLAZA") if company.document_number == fx.NO_FLAG_COMPANY else company for company in fx.load_companies()]
    own, bare = fx.a_location("9003", "INVENTED SIGN", fx.NO_FLAG_COMPANY, unit="3"), fx.a_location("9004", "INVENTED DESK", fx.NO_FLAG_COMPANY, unit="4", zip5="", city="")
    borrowed, nails = replace(own, place_id="9005", place_name="INVENTED LAMP", unit="5", zip_from="mailing_address"), fx.a_location("9100", "INVENTED NAILS", unit="2")
    at_address = an_address([STORE, ACCOUNT, own, bare, borrowed, nails], companies=companies).text
    pages = [at_address, page_for([STORE, ACCOUNT], zip_code="33426").text, page_for([nails], companies=[], business_name="Invented Nails", zip_code="33426").text, page_for([]).text]
    for html in pages:
        assert not re.search(r"<(p|small|h1|h2|h3|section)[^>]*>\s*</\1>", html) and 'href="/company/"' not in html and '<span class="unseen">: </span>' not in html
    assert "INVENTED DESK Florida food store permit 9004" in words(at_address) and words(at_address).count(wording.SITE_ZIP_FROM["mailing_address"]) == 1
    card = cards(pages[1])[0]
    assert len(re.findall(r"\bSources?\b", words(card))) == 1                                                            # three records, one word before them


def test_a_location_with_no_company_shows_the_typed_zip_code_when_one_of_its_records_has_it():
    text = words(page_for([replace(STORE, document_number=None, zip5="33427"), replace(ACCOUNT, document_number=None)], companies=[], zip_code="33426").text)
    assert "Boynton Beach, FL 33426" in text and "33427" not in text


def test_no_number_is_given_for_the_locations_with_no_company_when_not_all_were_read(monkeypatch):
    shops = [fx.a_location(f"91{n}", f"INVENTED AIR {n}", None, f"{n} INVENTED AVE") for n in range(1, 9)]
    assert "3 more not listed here." in words(page_for(shops, companies=[], zip_code="33426").text)
    monkeypatch.setattr("datum.places.MOST_SITES", 7)
    text = words(page_for(shops, companies=[], zip_code="33426").text)
    assert wording.SITES_NOT_LISTED_SOME in text and "more not listed here." not in text


def test_a_location_whose_company_is_not_settled_is_shown_apart_and_at_most_five():
    shops = [fx.a_location(f"91{n}", f"INVENTED AIR {n}", None, f"{n} INVENTED AVE") for n in range(1, 8)]
    page = page_for([STORE, *shops], zip_code="33426")
    text = words(page.text)
    apart = text[text.index("Locations under this name with no company named"):]
    assert apart.count("Florida food store permit") == 5 and "2 more not listed here." in apart and wording.SITES_WITHOUT_A_COMPANY in apart
    alone = words(page_for(shops[:1], companies=[], zip_code="33426").text)
    assert 'value="Invented Air, 33426"' in page_for(shops[:1], companies=[], zip_code="33426").text   # the box holds what was read (decision d48)
    assert "No company with a name close to that was found. This location is on record under a name that holds every word of the business name you typed, apart from" in alone
    assert "A location under this name with no company named" in alone and "These locations" in words(page_for(shops[:2], companies=[], zip_code="33426").text)
    assert "INVENTED AIR 1" in alone and wording.SITES_NOTE in alone and wording.SITE_WITHOUT_A_COMPANY in alone and "more not listed" not in alone


@pytest.mark.parametrize("typed, sign, fits", [("Invented Air #54", "INVENTED AIR # 0054", True), ("Invented Air #0054", "INVENTED AIR #54", True), ("Invented Air 54", "INVENTED AIR # 0054", True),
                                               ("Invented Air #54", "INVENTED AIR # 0540", False), ("Invented Air #54", "INVENTED AIR # 5", False)])
def test_a_store_number_with_zeros_before_it_is_the_typed_one_on_the_card_too(typed, sign, fits):
    """Before, the card of the very store that was typed said that its name is only similar."""
    page = page_for([replace(STORE, place_name=sign)], companies=elsewhere(), zip_code="33426", business_name=typed)
    assert ("Name and place match" in words(page.text)) == ("Is this the company you mean?" in page.text) == fits


@pytest.mark.parametrize("state, alone", [("FL", True), (None, True), ("CA", False)])
def test_a_company_in_another_states_city_of_that_name_stands_in_the_list_and_says_so(state, alone):
    here = replace(elsewhere()[0], principal_city="HOLLYWOOD", principal_state=state)
    text = words(page_for([], companies=[here], city="Hollywood").text)
    assert ("Is this the company you mean?" in text) == ("Name and place match" in text) == alone
    reasons = evidence(rank([here], "invented air", "Hollywood")[0], city_given=True)
    assert (wording.EVIDENCE_CITY_IN_ANOTHER_STATE.format(city="HOLLYWOOD", state="CA") in reasons) == (wording.EVIDENCE_CITY_MATCHES not in reasons) == (not alone)
    assert ("Only the name matches" in text) == ("You typed Hollywood. The state has Hollywood, CA." in text) == (not alone)


def test_that_company_keeps_its_place_on_the_list_also_above_one_in_the_florida_city():
    first = replace(elsewhere()[0], entity_name="QUILLIX INC", name_key="QUILLIX INC", principal_city="HOLLYWOOD", principal_state="CA")
    shops = [replace(first, document_number=f"L2600000010{n}", entity_name=f"QUILLIX SALON {word} LLC", name_key=f"QUILLIX SALON {word} LLC", principal_state="FL") for n, word in enumerate(("ONE", "TWO", "SIX", "TEN", "ELM", "OAK"))]
    for street in ("", "9 Other Rd"):
        listed = {state: re.findall(r"QUILLIX[A-Z ]* (?:INC|LLC)", " ".join(re.findall(r"<h2.*?</h2>", page_for([], companies=[replace(first, principal_state=state), *shops], business_name="Quillix", city="Hollywood", street=street).text, flags=re.DOTALL)))
                  for state in ("FL", "CA")}
        assert listed["CA"] == listed["FL"] and listed["CA"][0] == "QUILLIX INC"
    # Its store in the Florida city is on another street than the typed one. It stood above the others with that street in California, and still does.
    store = fx.a_location("9001", "QUILLIX", CHAIN, "7 INVENTED AVE", zip5="33020", city="HOLLYWOOD")
    both = [first, replace(first, document_number="L26000000200", entity_name="QUILLIX SALON LLC", name_key="QUILLIX SALON LLC")]
    page = page_for([store], companies=both, business_name="Quillix", city="Hollywood", street=first.principal_address_1).text
    assert page.index("QUILLIX INC") < page.index("QUILLIX SALON LLC")


def test_the_only_company_in_the_florida_city_stands_alone_beside_one_in_another_states():
    away = replace(elsewhere()[0], entity_name="QUILLIX INC", name_key="QUILLIX INC", principal_city="HOLLYWOOD", principal_state="CA", status_code="I")
    here = replace(away, document_number="L26000000200", entity_name="QUILLIX LLC", name_key="QUILLIX LLC", principal_state="FL", status_code="A")
    page = page_for([], companies=[away, here], business_name="Quillix", city="Hollywood").text
    assert "Is this the company you mean?" in page and page.index("QUILLIX LLC") < page.index("QUILLIX INC")


# --- When the locations cannot be read --------------------------------------------------------------

class Missing(FakePlaces):
    """A database that answers about companies and fails at every question about a location, as the live one did between a merge and the load."""

    def named(self, *asked):
        raise LookupError('relation "company_places" does not exist, asked for INVENTED')

    of_companies = at_house_number = companies = middles = named


def test_no_company_stands_alone_when_the_locations_could_not_be_read(caplog):
    """Another company's store may be the one in the typed place, and nobody could look. So the page shows the list (decision d42), with the same companies and labels."""
    with caplog.at_level(logging.WARNING):
        broken = page_for([], app_places=Missing(), zip_code="33426").text
    read = page_for([], zip_code="33426").text
    assert "Is this the company you mean?" in read and "Is this the company you mean?" not in broken and "Which company do you mean?" in broken
    assert sorted(map(words, cards(broken))) == sorted(map(words, cards(read))) and "a read the page can do without failed: LookupError" in caplog.text and "INVENTED" not in caplog.text


NOT_READ = "Datum could not read the business locations on record just now, so a match can be missing here. Try again in a minute."


@pytest.mark.parametrize("fields", [{"zip_code": "33426"}, {"business_name": "", "street": "1 invented way", "is_specific": False}, {"business_name": "Zzqx", "street": "1 invented way"}])
def test_a_list_made_without_the_locations_says_so_and_is_otherwise_what_it_was(fields, caplog):
    with caplog.at_level(logging.WARNING):
        broken = page_for([], app_places=Missing(), **fields)
    empty = page_for([], **fields)
    assert broken.status_code == 200 and words(broken.text).count(NOT_READ) == 1 and NOT_READ not in words(empty.text)
    if "zip_code" not in fields:                                          # with a name, the page no longer lets one company stand alone (the test above)
        token = re.compile(r"from=[\w-]+")                                # a random token, new on every page
        assert token.sub("", broken.text).replace(f'<p class="callout">{NOT_READ}</p>', "") == token.sub("", empty.text)
    assert "a read the page can do without failed: LookupError" in caplog.text and "INVENTED" not in caplog.text and "company_places" not in caplog.text


@pytest.mark.parametrize("fields", [{"business_name": "", "street": "999 nowhere rd", "is_specific": False}, {"business_name": "Zzqx"}, {"business_name": "Zzqx", "street": "999 nowhere rd"}, {"business_name": "Zzqx", "zip_code": "33426"}])
def test_a_page_that_found_nobody_never_says_no_company_matches_when_the_locations_could_not_be_read(fields):
    """ChatGPT's finding I10 (Jan 2, 2027): the location was on record, its read failed, and the page said that no company matches."""
    broken, empty = page_for([], companies=[], app_places=Missing(), **fields), page_for([], companies=[], **fields)
    assert broken.status_code == 503 and "Datum could not finish this search, so it can't say whether a company matches." in words(broken.text)
    assert not re.search("No (active )?company (matches|with)", words(broken.text)) and re.search("No (active )?company (matches|with)", words(empty.text)) and empty.status_code == 200


class NameReadFails(FakePlaces):
    """Only the read of locations by name fails. The one by address works."""

    def named(self, *asked):
        raise LookupError("a question took too long")


@pytest.mark.parametrize("backend", [Missing, NameReadFails])
def test_no_page_and_no_report_says_that_a_name_found_nobody_when_that_search_was_not_finished(backend, monkeypatch):
    """The companies at the typed street would stand under "No company with a name close to that was found", and that company's report would say it too."""
    monkeypatch.setattr(FakeBackend, "nearest", lambda *asked: [])
    fields = {"business_name": "Zzqx", "street": "1 invented way"}
    whole, broken = page_for([], **fields), page_for([], app_places=backend([], fx.load_companies(), MIDDLES), **fields)
    assert "No company with a name close to that was found, so Datum looked for the street address you gave." in words(whole.text)
    assert broken.status_code == 503 and "No company" not in broken.text and "/company/" not in broken.text


def test_a_name_whose_road_could_not_be_looked_up_was_not_searched_whole(monkeypatch):
    def broken(*asked):
        raise LookupError("a question took too long")
    monkeypatch.setattr(FakeBackend, "nearest", lambda *asked: [])
    monkeypatch.setattr("datum.web.app.road_out_of_name", broken)
    page = page_for([], business_name="Zzqx")
    assert page.status_code == 503 and "No company" not in page.text


class AddressReadFails(FakePlaces):
    """Only the read of the locations at an address fails. The one by name works."""

    def at_house_number(self, *asked):
        raise LookupError("a question took too long")


def test_a_page_about_the_name_says_that_the_typed_address_could_not_be_read(monkeypatch):
    monkeypatch.setattr(FakeBackend, "nearest", lambda *asked: [])
    shop = replace(STORE, place_id="tax-77", place_name="ZZQX SHOP", name_key="ZZQX SHOP", document_number=None)
    there, crowd = replace(STORE, street="777 LONELY RD", house_number="777"), [replace(fx.load_companies()[0], document_number=f"L2600000{n:04}", principal_address_1="888 CROWD RD") for n in range(80)]
    lonely = {"business_name": "Zzqx", "street": "777 lonely rd"}
    assert "/company/" in page_for([shop, there], **lonely).text
    beside, crowded, nothing = (page_for([], companies=companies, app_places=AddressReadFails(places, companies, MIDDLES), business_name="Zzqx", street=street)
                                for places, companies, street in (([shop], fx.load_companies(), "777 lonely rd"), ([], crowd, "888 crowd rd"), ([there], fx.load_companies(), "777 lonely rd")))
    assert beside.status_code == crowded.status_code == 200 and NOT_READ in words(beside.text) and NOT_READ in words(crowded.text)
    assert "This location is on record under a name" in words(beside.text) and "too many companies to list" in words(crowded.text)
    assert nothing.status_code == 503 and "No company" not in nothing.text


def test_an_address_with_only_an_inactive_company_says_what_was_compared_when_the_locations_could_not_be_read():
    companies = [replace(company, status_code="I") for company in fx.load_companies()]
    fields = {"business_name": "", "street": "1 invented way", "is_specific": False}
    assert "No active company matches." in words(page_for([], companies=companies, **fields).text)
    broken = words(page_for([], companies=companies, app_places=Missing(), **fields).text)
    assert "No active company matches." not in broken and "No active company has a matching principal address." in broken and NOT_READ in broken


def test_the_new_sentences_hold_no_banned_word_and_never_say_that_a_business_is_open():
    names = ("SITE", "OTHER_SITES", "EVERY_WORD", "HEADING_SITES", "HEADING_SITE_", "HEADING_AT", "HEADING_IN", "HEADING_PRINCIPAL", "HEADING_OTHER", "NEAREST_IS", "NO_ACTIVE_PRINCIPAL", "TOO_MANY_PRINCIPAL", "NO_ZIP_BUT", "NO_COMPANY_FOUND_BUT", "MATCH_", "ONE_COMPANY", "PAGE_SEARCH", "MORE_NAMESAKES", "TIED_SAME", "LABEL_NAME", "TIE_BY", "ON_RECORD")
    texts = {name: value for name, value in vars(wording).items() if name.startswith(names) and isinstance(value, str)}
    assert len(texts) >= 38
    for name, text in texts.items():
        assert not [word for word in wording.BANNED_WORDS if re.search(rf"\b{word}", text, flags=re.I)], name
        assert name == "SITES_NOTE" or not re.search(r"\b(open|miles?|operates)\b", text, flags=re.I), name
    assert wording.SITES_NOTE == ("A location is on record when a state food store permit or a county's business property tax roll lists it. "
                                  "The record does not say whether the business is open there today.")
