"""test_store_at_the_address.py: a card and its report name the store at the typed place, and never another one's number.

A review of Dec 26, 2026 typed a chain and the address of one of its stores. The card read
"Trades as PUBLIX #1017" right above the address of store 1397, and the report began with
#1017 too, because the search had matched another store's registered trade name. Every
company and store here is invented.

Run from ~/datum:  pytest
"""

import re
from dataclasses import replace

import pytest

import report_fixtures as fx
from datum import wording
from datum.places import FakePlaces, Site
from datum.models import About
from datum.report_builder import TradeNameRow, about_beside, names_another_store
from datum.search import TradeName
from test_web import client_for, make
from test_web_sites import CHAIN, MIAMI, MIDDLES, STORE, an_address, cards, words

OWNER = next(company for company in fx.load_companies() if company.document_number == CHAIN)          # INVENTED AIR CONDITIONING, LLC
HOLDING = replace(OWNER, entity_name="LEGAL HOLDINGS LLC", name_key="LEGAL HOLDINGS LLC")


def registered(name, number="X26000900001"):
    return TradeName(document_number=CHAIN, trade_name=name, registration_number=number, status="active", filed_date=fx.BUILT_ON, expiration_date=fx.BUILT_ON.replace(year=2031),
                     source_url="https://dos.sunbiz.org/ficinam.html", fetched_at=OWNER.fetched_at, fetched_at_is_approximate=False)


def row(trade):
    return TradeNameRow(**{field: getattr(trade, field) for field in TradeNameRow.__dataclass_fields__})


def searched(trade, places=(STORE, MIAMI), company=OWNER, others=(), tax_records=None, **typed):
    """The one card and the report it opens, for a search that matched this registered trade name, or the company's own name when it is None."""
    note = {"business_name": "Invented Air", "city": "", "street": "", "is_specific": True, **typed}
    app, _ = make(extract=lambda text: dict(note), companies=[company], by_name=[] if trade else [company], trade_names=[(company, trade)] if trade else [],
                  places=FakePlaces(list(places), [company], MIDDLES, tax_records=tax_records), report_trade_names={"trade_names": {CHAIN: [row(name) for name in (trade, *others) if name]}})
    browser = client_for(app)
    card = cards(browser.post("/search", data={"note": "a note"}).text)[0]
    return words(card), browser.get(re.search(r'href="(/company/[^"]+)"', card).group(1).replace("&amp;", "&")).text


def head(report):
    """The report's text down to its first section."""
    return words(report[report.index("<h1"):report.index('<section class="summary">')])


# --- The number in the pill ----------------------------------------------------------------------

@pytest.mark.parametrize("typed", [{"street": "7 invented ave", "city": "miami"}, {"zip_code": "33101"}, {"business_name": "Invented Air #2", "zip_code": "33101"}])
def test_a_card_and_its_report_name_the_store_at_the_typed_place_and_not_another_one(typed):
    card, report = searched(registered("INVENTED AIR #1017"), **typed)
    assert "Trades as INVENTED AIR #2" in card and "1017" not in card
    assert head(report).startswith("INVENTED AIR CONDITIONING, LLC Trades as INVENTED AIR #2") and "1017" not in head(report)
    assert head(report).index("7 Invented Ave") < head(report).index("Principal address 1 Invented Way")
    assert "INVENTED AIR #1017" in words(report)                                                 # it stays in the list of the names the company is registered under


def test_the_report_begins_with_the_cards_location_its_label_and_its_source():
    _, report = searched(registered("INVENTED AIR #1017"), street="7 invented ave", city="miami")
    assert f"{wording.SITE_HERE} 7 Invented Ave Miami, FL 33101 Source: Florida food store permit 9002" in head(report)
    assert 'href="https://gis.fdacs.gov/9002"' in report[:report.index('<section class="summary">')]


def test_a_report_opened_from_a_card_that_begins_with_the_principal_address_begins_with_it_too():
    _, report = searched(registered("INVENTED AIR EXPRESS"), city="boynton beach", places=())
    assert head(report).startswith("INVENTED AIR CONDITIONING, LLC Trades as INVENTED AIR EXPRESS") and "where-label" not in report


@pytest.mark.parametrize("trade, typed", [
    ("INVENTED AIR #1017", {"business_name": "Invented Air #1017", "zip_code": "33101"}),        # the number somebody typed
    ("INVENTED AIR #0002", {"zip_code": "33101"}),                                               # this location's own, with zeros in front
    ("INVENTED AIR EXPRESS", {"zip_code": "33101"}),                                             # no number
])
def test_a_trade_name_that_names_no_other_store_stays_in_the_pill(trade, typed):
    card, report = searched(registered(trade), **typed)
    assert f"Trades as {trade}" in card and f"Trades as {trade}" in head(report)


def test_a_trade_name_stays_when_it_alone_says_why_the_company_is_on_the_list():
    """A franchise: the company has another name, and no record lists its shop. LUCKY LANE, INC. is found by its Chick-fil-A this way."""
    card, report = searched(registered("QUILL BURGERS #1017"), places=(), company=HOLDING, business_name="quill burgers")
    assert "Trades as QUILL BURGERS #1017" in card and "Trades as QUILL BURGERS #1017" in head(report)


def test_a_card_whose_location_has_another_name_and_number_says_which_name_matched():
    market = replace(MIAMI, place_name="FERN MARKET #12", name_key="FERN MARKET")
    card, _ = searched(registered("QUILL BURGERS #1017"), places=(market,), company=HOLDING, business_name="quill burgers", zip_code="33101")
    assert "Trades as" not in card and "FERN MARKET #12 7 Invented Ave" in card
    assert "The name matches through QUILL BURGERS #1017, a registered trade name. (Source: Florida Division of Corporations fictitious name registration X26000900001" in card


def test_a_misspelled_name_beside_a_store_of_another_name_is_said_too():
    market = replace(MIAMI, place_name="FERN MARKET #12", name_key="FERN MARKET")
    card, _ = searched(registered("QUILL BURGERS #1017"), places=(market,), company=HOLDING, business_name="quil burgers", zip_code="33101")
    assert "Similar name" in card and "The similar name is QUILL BURGERS #1017, a registered trade name." in card


@pytest.mark.parametrize("registration, typed, said", [
    ({"mailing_zip": "33101"}, {"zip_code": "33101"}, "with a mailing address in ZIP code 33101"), ({"mailing_city": "MIAMI"}, {"city": "miami"}, "with a mailing address in Miami")])
def test_a_sentence_about_a_trade_name_that_left_the_pill_says_which_one(registration, typed, said):
    """ "Its trade name" under "Trades as INVENTED AIR #2" would be read as #2's."""
    card, _ = searched(replace(registered("INVENTED AIR #1017"), **registration), **typed)
    assert "Trades as INVENTED AIR #2" in card
    assert f"The place matches through its trade name INVENTED AIR #1017, which was registered {said}." in card
    stays, _ = searched(replace(registered("INVENTED AIR EXPRESS"), **registration), **typed)
    assert f"The place matches through its trade name, which was registered {said}." in stays


@pytest.mark.parametrize("typed", [{"zip_code": "33426"}, {"street": "1 invented way"}])
@pytest.mark.parametrize("registration", [replace(registered("INVENTED AIR #1017"), mailing_zip="33426"), None])
def test_no_store_stands_in_the_pill_above_the_principal_address(registration, typed):
    card, report = searched(registration, places=(MIAMI,), company=replace(OWNER, principal_zip="33426"), **typed)
    assert "Trades as" not in card and "Trades as" not in head(report) and "INVENTED AIR #2 7 Invented Ave" in card


def test_a_company_with_no_principal_address_gets_no_empty_label():
    _, report = searched(registered("INVENTED AIR #1017"), company=replace(OWNER, principal_address_1=None, principal_address_2=None, principal_city=None), zip_code="33101")
    assert "7 Invented Ave" in head(report) and wording.LABEL_ADDRESS not in head(report)


@pytest.mark.parametrize("trade, typed, on_record, explained, another", [
    ("PUBLIX #1017", "publix", "PUBLIX # 1397", False, True), ("PUBLIX #1397", "publix", "PUBLIX # 1397", True, False), ("WALMART SUPERCENTER 4621", "walmart", "WALMART #3309", False, True),
    ("STUDIO 54", "studio 54", "STUDIO #7", True, False), ("STUDIO 54", "studio", "STUDIO", True, False),       # 54 may be a part of the name, and nothing here says otherwise
    ("CINEMARK PALACE 20", "cinemark", "CINEMARK USA INC", True, False),
    ("PUBLIX #1017", "publix", None, True, True), ("PUBLIX #1017", "publix", None, False, False), ("PUBLIX #1017", "publix 01017", None, True, False),
    ("INVENTED AIR #1", "invented air 1", "INVENTED AIR #2", True, False), ("INVENTED AIR #1", "invented air no 1", "INVENTED AIR #2", True, False), ("WALMART #4621", "walmart 4621 supercenter", "WALMART #3309", True, False),   # a typed number stays, however it was typed
])
def test_which_numbers_belong_to_another_store(trade, typed, on_record, explained, another):
    site = Site((replace(STORE, place_name=on_record),)) if on_record else None
    assert names_another_store(trade, typed, site, explained) is another


# --- A location opened from an address page -------------------------------------------------------

def test_a_location_opened_from_an_address_page_leads_its_report_and_the_way_back():
    note = {"business_name": "", "city": "Miami", "street": "7 invented ave", "is_specific": False}
    companies = fx.load_companies()
    browser = client_for(make(extract=lambda text: dict(note), companies=companies, places=FakePlaces([MIAMI], companies, MIDDLES))[0])
    page = browser.post("/search", data={"note": "a note"}).text
    report = browser.get(re.search(rf'href="(/company/{CHAIN}[^"]+)"', page).group(1).replace("&amp;", "&")).text
    assert "Location on record INVENTED AIR #2 7 Invented Ave Miami, FL 33101 Source: Florida food store permit 9002" in head(report) and wording.BACK_TO_RESULTS in report
    line = words(report[report.index(wording.LABEL_IDENTIFIED):])
    assert 'from the city "Miami", the street "7 invented ave" · chosen by the user from the locations on record listed for that address.' in line and "found by its principal address" not in line


def test_each_location_of_one_company_opens_its_own():
    page = an_address([STORE, replace(STORE, place_id="9009", place_name="INVENTED NAILS", unit="9", citation="Florida food store permit 9009")], street="100 invented plaza").text
    links = set(re.findall(rf'href="/company/{CHAIN}\?at=(\d)&amp;from=', page))
    assert links == {"0", "1"}


@pytest.mark.parametrize("at", ["7", "x", "0' OR 1=1"])
def test_a_link_to_a_location_that_is_not_on_the_page_says_only_how_the_company_was_opened(at):
    companies = fx.load_companies()
    note = {"business_name": "", "city": "Miami", "street": "7 invented ave", "is_specific": False}
    browser = client_for(make(extract=lambda text: dict(note), companies=companies, places=FakePlaces([MIAMI], companies, MIDDLES))[0])
    token = re.search(r"from=([\w-]+)", browser.post("/search", data={"note": "a note"}).text).group(1)
    report = browser.get(f"/company/{CHAIN}", params={"from": token, "at": at})
    assert report.status_code == 200 and wording.IDENTIFIED_BY_NUMBER in words(report.text)


# --- The list of trade names ---------------------------------------------------------------------

def test_a_long_list_of_trade_names_waits_behind_its_count_with_the_stores_own_first():
    others = [registered(f"INVENTED AIR #{number}", f"X2600090{number:04}") for number in (101, 102, 103, 104, 105, 106, 2)]
    _, report = searched(registered("INVENTED AIR #1017"), others=others, zip_code="33101")
    section = report[report.index('<section class="trade-names">'):]
    in_view, fold = section[:section.index("<details")], section[section.index("<details"):section.index("</section>")]
    assert in_view.count("<li>") == 5 and words(in_view).startswith(f"{wording.TRADE_NAMES_LABEL}: INVENTED AIR #2 ")
    assert fold.count("<li>") == 3 and "3 more registered trade names" in fold


# --- The number in the sentence on what the company is (decision d60) -----------------------------

GRILL, GRILL_MIAMI = (replace(place, place_name=place.place_name.replace("AIR", "GRILL"), name_key="INVENTED GRILL") for place in (STORE, MIAMI))
TAMPA_ACCOUNT, MIAMI_ACCOUNT = (fx.a_tax_record(name, "722511", CHAIN, street, city, f"tax-{city}") for name, street, city in (("INVENTED GRILL #1017", "9 FAR RD", "TAMPA"), ("INVENTED GRILL #2", "7 INVENTED AVE", "MIAMI")))
NEARBY = [fx.a_location(f"n{number}", f"INVENTED GRILL #{number}", CHAIN, street, None, "33102", "MIAMI", (25.78 + number / 100, -80.2)) for number, street in ((3, "9 FERN ST"), (4, "77 PALM CT"))]


def grill(trade, accounts, **typed):
    return searched(registered(trade), company=replace(HOLDING, entity_name="FERN HOLDINGS LLC", name_key="FERN HOLDINGS LLC"), tax_records=accounts, **{"places": (GRILL, GRILL_MIAMI), "business_name": "Invented Grill", **typed})


@pytest.mark.parametrize("typed", [
    {"street": "7 invented ave", "city": "miami"}, {"zip_code": "33101"},                         # the pill names store #2
    {"zip_code": "33102", "places": NEARBY},                                                      # "Which one do you mean?" (decision d64)
    {"zip_code": "33101", "places": NEARBY},                                                      # "Some nearby:" (decision d66)
])
@pytest.mark.parametrize("accounts, sentence", [
    ([TAMPA_ACCOUNT, MIAMI_ACCOUNT], "This company runs restaurants in Florida, according to its county tax records."),
    ([TAMPA_ACCOUNT], "This company is a restaurant, according to its county tax record."),
])
def test_the_sentence_names_no_other_store_than_the_card(typed, accounts, sentence):
    card, report = grill("INVENTED GRILL #1017", accounts, **typed)
    for page in (card.split("Active with the state")[0], head(report)):
        assert sentence in page and "1017" not in page


def test_the_sentence_keeps_the_number_of_the_store_that_the_page_shows():
    says_it = "This company trades as Invented Grill #2, a restaurant, according to its county tax record."
    for typed in ({"zip_code": "33101"}, {"business_name": "Invented Grill #2", "city": "miami"}):
        card, report = grill("INVENTED GRILL #2", [TAMPA_ACCOUNT, MIAMI_ACCOUNT], **typed)
        assert says_it in card and says_it in head(report)


def test_a_brands_sentence_that_needs_another_stores_number_is_not_said():
    brand = [fx.a_tax_record("INVENTED GRILL", "722511", f"T2600000{at:04}", f"{at} ELM ST", place_id=f"tax-{at}") for at in range(100, 112)]
    alone, report = grill("INVENTED GRILL #2", brand, zip_code="33101")
    assert "County tax records list Invented Grill as a restaurant." in alone and "County tax records list" in head(report)
    card, report = grill("INVENTED GRILL #1017", brand, zip_code="33101")
    assert "County tax records list" not in card + head(report) and "1017" not in head(report)


def test_a_name_with_a_stores_number_is_said_where_no_other_store_stands_in_front():
    brand = [fx.a_tax_record("INVENTED GRILL", "722511", f"T2600000{at:04}", f"{at} ELM ST", place_id=f"tax-{at}") for at in range(100, 112)]
    says_it = "This company trades as Invented Grill #1017. County tax records list Invented Grill as a restaurant."
    for places in ((), [replace(GRILL_MIAMI, place_name="INVENTED GRILL")]):                       # a franchise whose own store is on no record, or is without its number
        card, report = grill("INVENTED GRILL #1017", brand, places=places, zip_code="33101")
        assert says_it in card and says_it in head(report)


def test_a_number_that_belongs_to_the_name_too_does_not_hide_another_stores():
    fellows = [replace(place, place_name=place.place_name.replace("INVENTED GRILL", "5 FELLOWS"), name_key="5 FELLOWS") for place in NEARBY]
    card, report = grill("5 FELLOWS #5", [fx.a_tax_record("5 FELLOWS #5", "722511", CHAIN, "9 FAR RD", "TAMPA", "tax-5")], business_name="5 Fellows", places=fellows, zip_code="33102")
    assert "The county tax record lists this company as a restaurant." in card and "trades as 5" not in card + head(report)


def test_the_number_of_a_store_further_down_is_not_said_above_one_without_a_number():
    card, report = grill("INVENTED GRILL #1017", [TAMPA_ACCOUNT], places=(replace(GRILL_MIAMI, place_name="INVENTED GRILL"), replace(GRILL, place_name="INVENTED GRILL #1017")), zip_code="33101")
    for page in (card, head(report)):
        assert "This company is a restaurant, according to its county tax record." in page


def test_a_number_that_belongs_to_the_name_is_said_beside_a_numbered_store_of_that_name():
    def number_said(name, *front, others=()):
        about = About(text="with the name", source_url="https://example.com/1", citation="a record", fetched_at=OWNER.fetched_at, fetched_at_is_approximate=False, trade_name=name)
        about = about.model_copy(update={"without_a_store": about.model_copy(update={"text": "without it", "trade_name": ""})})
        return about_beside(about, None, *([about.model_copy(update={"text": place}) for place in places] for places in (front, others))).trade_name == name
    assert number_said("FOREVER 21", "FOREVER 21 #455") and number_said("FOREVER 21", others=("FOREVER 21 #455", "FOREVER 21 #456"))
    assert not number_said("5 FELLOWS #5", "5 FELLOWS #8") and not number_said("ZENTRIQ #1017", "ZENTRIQ", others=("ZENTRIQ #1017",))
    assert number_said("ZENTRIQ #1017", "ZENTRIQ") and number_said("ZENTRIQ #1017", "ZENTRIQ #1017", others=("ZENTRIQ #2",))
