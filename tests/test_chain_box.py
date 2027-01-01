"""test_chain_box.py: a chain whose shops in the typed city name no company stands in a box above the list (decision d67).

Every business and address is invented, but for the kind of mistake: "Hertz Ocala" was read as one
name, and a small company in Ocala with a longer name stood in front of the chain.
"""

import re
from dataclasses import replace
from datetime import date

import pytest

from datum import chain_box as box_module, wording
from datum.chain_box import chain_box, ways_to_split
from datum.places import FakePlaces
from datum.search import FakeBackend, TradeName
from test_places import MIDDLES, company, place
from test_web_sites import page_for, words

CHAIN = company("T1", "THE QUILLIX CORPORATION", city="BOSTON")
SMALL = company("S1", "TEAM QUILLIX FERN, L.L.C.", city="OCALA", zip_code="34470")      # it holds the word and has its office in the city
CLOSE = company("S5", "QUILLIX OCALIA LLC", city="TAMPA")                                 # the search takes it for the nearest name to "Quillix Ocala", as it did with a small company for "Hertz Ocala"
SHOP = place("1", "QUILLIX CORPORATION", None, "7 INVENTED AVE", zip5="34471", city="OCALA")
AWAY = place("2", "QUILLIX #7", None, "9 INVENTED AVE", zip5="33101", city="MIAMI")


def trade_name(name, owner, number="X26000900009"):
    return TradeName(document_number=owner.document_number, trade_name=name, registration_number=number, status="active", filed_date=date(2024, 1, 1), expiration_date=date(2031, 1, 1),
                     source_url="https://dos.sunbiz.org/ficinam.html", fetched_at=owner.fetched_at, fetched_at_is_approximate=False)


def box(name="Quillix Ocala", city="", street="", companies=(CHAIN, SMALL), places=(SHOP, AWAY), trades=(), listed=()):
    return chain_box(FakeBackend(list(companies), trade_names=list(trades)), FakePlaces(list(places), list(companies), MIDDLES), name, city, street, listed)


@pytest.mark.parametrize("name, ways", [
    ("Quillix Ocala", [("Quillix", "Ocala")]),
    ("quillix west palm beach", [("quillix", "west palm beach"), ("quillix west", "palm beach"), ("quillix west palm", "beach")]),
    ("Quillix in Ocala", [("Quillix", "Ocala")]),
    ("Quillix, Ocala.", [("Quillix", "Ocala")]),
    ("Quillix Lauderdale by the Sea", [("Quillix", "Lauderdale by the Sea"), ("Quillix Lauderdale", "the Sea"), ("Quillix Lauderdale by the", "Sea")]),
    ("Quillix", []),
    ("7 Ocala", []),                                        # a number alone is no name
    ("The Ocala", []),
    ("Quillix 34470", []),
])
def test_the_end_of_a_name_can_be_read_as_a_city_in_these_ways(name, ways):
    assert ways_to_split(name) == ways


@pytest.mark.parametrize("typed", [{"name": "Quillix Ocala"}, {"name": "QUILLIX IN OCALA"}, {"name": "quillix corporation ocala"}, {"name": "Quillix", "city": "Ocala"}])
def test_the_box_holds_the_shops_in_the_city_and_the_one_company_of_that_name(typed):
    found = box(**typed)
    assert found.company == CHAIN and found.city.upper() == "OCALA" and found.name.upper().startswith("QUILLIX")
    assert [site.records[0].place_id for site in found.shops] == ["1"] and found.by_that_name == {"T1"}


def test_there_is_no_box_when_no_shop_in_that_very_city_goes_by_that_very_name_and_names_nobody():
    for typed in ({"name": "Quillix Tampa"}, {"name": "Fernix Ocala"}, {"name": "Quillix", "city": "Tampa"}, {"name": "Quillix"}, {"name": "Quillix Ocala", "street": "Main St"}):
        assert box(**typed) is None
    for shop in (replace(SHOP, document_number="T1"), replace(SHOP, place_name="BLUE QUILLIX", name_key="BLUE QUILLIX"), replace(SHOP, place_name="QUILLIXON", name_key="QUILLIXON"), replace(SHOP, city="OCALA PARK")):
        assert box(places=[shop]) is None
    assert box(places=[replace(SHOP, place_name="QUILLIX #7", name_key="QUILLIX")]) and box("Quillix Ft Pierce", places=[replace(SHOP, city="FORT PIERCE")])


def test_a_shop_whose_company_another_record_names_is_left_out():
    """merge() keeps the two records apart, and the box may not say that nobody knows who runs that address."""
    settled = replace(SHOP, place_id="3", document_number="S1")
    assert box(places=[SHOP, settled]) is None
    assert [site.records[0].place_id for site in box(places=[SHOP, settled, replace(SHOP, place_id="4", street="8 OTHER AVE")]).shops] == ["4"]


def test_there_is_no_box_without_exactly_one_active_company_of_that_name(monkeypatch):
    for companies in ([SMALL], [CHAIN, company("T2", "QUILLIX INC")], [replace(CHAIN, status_code="I")], [replace(CHAIN, entity_name="QUILLIX SUPPLY CORPORATION")]):
        assert box(companies=companies) is None
    assert box(companies=[CHAIN, replace(CHAIN, document_number="T2", status_code="I")])
    monkeypatch.setattr(box_module, "everyone_by_that_name", lambda *asked: None)            # too many companies hold the words
    assert box() is None


def test_it_knows_every_company_that_goes_by_the_name_or_by_the_name_and_the_city():
    owner = company("S2", "FERN HOLDINGS LLC", city="OCALA")
    for name in ("QUILLIX", "QUILLIX OCALA", "QUILLIX OF OCALA", "OCALA QUILLIX", "QUIL LIX"):
        trades = [(owner, trade_name("QUILLIX GRILL", owner)), (owner, trade_name(name.replace("QUIL LIX", "QUILLIX"), owner, "X26000900010"))]
        assert box(companies=[CHAIN, SMALL, owner], trades=trades).by_that_name == {"T1", "S2"}      # each of its trade names counts, and not the one a card carries
    assert box(companies=[CHAIN, SMALL, company("S3", "QUILLIXON OCALA LLC"), company("S4", "QUILLIX OCALA LLC")]).by_that_name == {"T1", "S4"}
    linked = replace(SHOP, place_id="5", document_number="S2", street="8 OTHER AVE")
    assert box(companies=[CHAIN, SMALL, owner], places=[SHOP, linked]).by_that_name == {"T1", "S2"}


@pytest.mark.parametrize("name, whole, city", [("Quillix Ft Pierce", "QUILLIX FORT PIERCE LLC", "FORT PIERCE"), ("Quillix Fort Pierce", "QUILLIX FT. PIERCE LLC", "FT PIERCE"), ("Quillix St Cloud", "QUILLIX OF SAINT CLOUD LLC", "ST CLOUD"), ("Quillix in Ocala", "QUILLIX IN OCALA LLC", "OCALA")])
def test_two_ways_to_write_the_name_and_the_city_are_one(name, whole, city):
    assert box(name, companies=[CHAIN, company("S4", whole)], places=[replace(SHOP, city=city)]).by_that_name == {"T1", "S4"}


def test_a_company_with_a_location_called_that_in_the_city_goes_by_the_name_too():
    called = place("5", "QUILLIX OCALA", "S2", "8 OTHER AVE", zip5="34471", city="OCALA")
    owner = company("S2", "FERN HOLDINGS LLC")
    assert box(companies=[CHAIN, SMALL, owner], places=[SHOP, called]).by_that_name == {"T1", "S2"}
    assert box(companies=[CHAIN, SMALL, owner], places=[SHOP, replace(called, city="MIAMI", zip5="33101")]).by_that_name == {"T1"}


def test_no_shop_stands_in_the_box_when_the_chain_has_that_address_on_another_record():
    other = replace(SHOP, place_id="6", document_number="T1")
    for same_place in (replace(other, city=None, zip5=None), replace(other, city="OCALA PARK"), replace(other, place_name="QLX RENTALS", name_key="QLX RENTALS")):
        assert box(places=[SHOP, same_place]) is None
    port = replace(SHOP, city="FORT PIERCE", zip5="34950")
    assert box("Quillix Fort Pierce", places=[port]) and box("Quillix Fort Pierce", places=[port, replace(other, place_name="QLX RENTALS", name_key="QLX RENTALS", city="FT PIERCE", zip5=None)]) is None
    for another_place in (replace(other, city="MIAMI", zip5="33101"), replace(other, street="7 OTHER AVE"), replace(other, city=None, zip5="33101"), replace(other, street="OTHER PLAZA")):
        assert box(places=[SHOP, another_place])
    assert box(places=[replace(SHOP, street="INVENTED PLAZA"), replace(other, street="OTHER PLAZA")]) and box(places=[replace(SHOP, street="INVENTED PLAZA"), replace(other, street="INVENTED PLAZA")]) is None


def test_a_second_company_of_that_name_counts_however_it_is_spaced():
    apart = company("T2", "QUIL LIX LLC")
    assert box(listed=[CHAIN, SMALL]) and box(listed=[CHAIN, SMALL, replace(apart, status_code="I")]) and box(listed=[CHAIN, SMALL, apart]) is None
    shop, chain = replace(SHOP, place_name="QUIL LIX", name_key="QUIL LIX"), replace(CHAIN, entity_name="QUIL LIX INC")
    assert box("Quil Lix Ocala", companies=[chain], places=[shop]) and box("Quil Lix Ocala", companies=[chain, company("T2", "QUILLIX LLC")], places=[shop]) is None


def test_it_stops_when_the_time_is_up(monkeypatch):
    monkeypatch.setattr(box_module, "ROAD_SECONDS", -1)
    assert box() is None


# --- On the page ----------------------------------------------------------------------------------

def order(html):
    return re.findall(r'<article>.*?<h2><a href="/company/(\w+)', html, flags=re.DOTALL)


def page(name="Quillix Ocala", city="", companies=(CHAIN, SMALL, CLOSE), places=(SHOP, AWAY), **more):
    return page_for(list(places), companies=list(companies), business_name=name, city=city, **more).text


@pytest.mark.parametrize("typed", [("Quillix Ocala", "", "S5"), ("Quillix", "Ocala", "S1")])
def test_the_page_shows_the_box_above_the_list_and_the_list_keeps_its_order(typed, monkeypatch):
    *typed, first = typed
    html = page(*typed)
    said = words(html)
    monkeypatch.setattr("datum.web.app.chain_box", lambda *asked: None)
    before = page(*typed)
    assert order(html)[0] == first and order(html) == order(before)
    assert "Which Quillix do you mean?" in said and "Which Quillix" not in words(before)
    assert said.index("Quillix location in Ocala 7 Invented Ave") < said.index("Company registered under this name THE QUILLIX CORPORATION") < said.index("All companies on the list")
    assert wording.BOX_COMPANY_NOTE_ONE in said and wording.SITE_WITHOUT_A_COMPANY in said and wording.SITES_NOTE in said
    assert "with no company named" not in said                                               # the box has it, so it doesn't stand twice
    assert SHOP.citation in said and re.search(r'href="/company/T1\?from=', html)


def test_every_statement_in_the_box_has_its_source_and_no_id_stands_twice():
    html = page()
    part = html[html.index('class="chain-box"'):html.index('class="list-heading"')]
    assert part.count('class="fetched"') == 2 and SHOP.source_url in part and CHAIN.source_url in part
    ids = re.findall(r'\bid="([^"]+)"', html)
    assert len(ids) == len(set(ids))


def test_a_list_that_begins_with_a_company_of_that_name_gets_no_box():
    for companies, places in (([CHAIN], [SHOP]), ([CHAIN, company("S4", "QUILLIX OCALA LLC", city="OCALA")], [SHOP])):
        assert "chain-box" not in page(companies=companies, places=places)


def test_the_box_lists_five_locations_and_says_how_many_more_there_are():
    shops = [replace(SHOP, place_id=str(at), street=f"{at} INVENTED AVE") for at in range(1, 8)]
    said = words(page(places=shops))
    assert "Quillix locations in Ocala" in said and "2 more not listed here." in said and wording.BOX_COMPANY_NOTE_MANY in said


def test_a_page_with_the_box_does_not_say_that_no_active_company_has_the_name(monkeypatch):
    monkeypatch.setattr("datum.web.app.only_closed_companies_have", lambda *asked: True)
    assert "No active company has" not in page()
    monkeypatch.setattr("datum.web.app.chain_box", lambda *asked: None)
    assert "No active company has" in page()


def test_what_was_typed_is_escaped_and_a_box_that_fails_costs_the_page_nothing(monkeypatch):
    assert "<b>" not in page("<b>Quillix {w} Ocala") and page("{0} Ocala")
    monkeypatch.setattr("datum.web.app.chain_box", lambda *asked: 1 / 0)
    assert order(page())[0] == "S5"


def test_a_typed_zip_code_that_a_shop_in_the_box_has_is_not_said_to_be_missing():
    away = replace(AWAY, document_number="T1")
    line = "has the ZIP code"
    assert line not in words(page(zip_code="34471", places=[SHOP, away])).split("All companies")[0] and "34471 on record." not in words(page(zip_code="34471", places=[SHOP, away]))
    assert "34499" in words(page(zip_code="34499", places=[SHOP, away])).split("All companies")[1]


def test_the_shops_in_the_typed_zip_code_are_never_left_out():
    shops = [replace(SHOP, place_id=str(at), street=f"{at} INVENTED AVE", zip5="34471" if at == 7 else "34474") for at in range(1, 8)]
    for typed in (("Quillix Ocala", ""), ("Quillix", "Ocala")):
        assert "7 Invented Ave Ocala, FL 34471" in words(page(*typed, places=shops, zip_code="34471"))


def test_a_company_the_search_found_and_the_words_did_not_counts_on_the_page():
    apart = company("T2", "QUIL LIX LLC", city="TAMPA")
    assert "chain-box" in page("Quillix", "Ocala") and "chain-box" not in page("Quillix", "Ocala", companies=(CHAIN, SMALL, CLOSE, apart))


def test_the_box_says_where_a_zip_code_comes_from():
    for source, note in wording.SITE_ZIP_FROM.items():
        assert note in words(page(places=[replace(SHOP, zip_from=source)]))


def test_other_locations_without_a_company_stay_under_the_list():
    other = place("8", "QUILLIX GRILL", None, "3 OTHER AVE", zip5="34471", city="OCALA")
    said = words(page("Quillix", "Ocala", places=[SHOP, other]))
    assert said.index("A location under this name with no company named QUILLIX GRILL") > said.index("All companies on the list") and said.count("7 Invented Ave") == 2      # in the box, and in its sources


def test_the_page_with_a_box_shows_the_whole_list_and_gives_no_hint_to_type_a_city(monkeypatch):
    """When one company stands alone, the others wait behind a tap. With the box above it that company is one answer of several."""
    html = page("Quillix", "Ocala")
    assert wording.ONE_COMPANY_HEADING not in html and "<details class=\"fold more\">" not in html
    assert wording.PLACE_HINT not in html and wording.PLACE_HINT not in page() and wording.SITES_HINT not in page(places=[SHOP, *(replace(AWAY, place_id=str(at), document_number="S5", street=f"{at} AWAY ST") for at in range(20, 23))])
    monkeypatch.setattr("datum.web.app.chain_box", lambda *asked: None)
    assert wording.ONE_COMPANY_HEADING in page("Quillix", "Ocala") and wording.PLACE_HINT in page()


def test_a_note_that_may_only_describe_a_business_gets_no_box(monkeypatch):
    asked = []
    monkeypatch.setattr("datum.web.app.chain_box", lambda *words: asked.append(words))
    assert wording.MAYBE_ITS_NAME_HEADING in words(page("Quillix", "Ocala", is_specific=False)) and not asked
    assert page("Quillix", "Ocala") and asked
