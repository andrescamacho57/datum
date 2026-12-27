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


def box(name="Quillix Ocala", city="", street="", companies=(CHAIN, SMALL), places=(SHOP, AWAY), trades=()):
    return chain_box(FakeBackend(list(companies), trade_names=list(trades)), FakePlaces(list(places), list(companies), MIDDLES), name, city, street)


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
    assert said.index("A Quillix location in Ocala 7 Invented Ave") < said.index("Company registered under this name THE QUILLIX CORPORATION") < said.index("All companies on the list")
    assert "Datum found no record that says it runs the location above." in said and wording.SITE_WITHOUT_A_COMPANY in said and wording.SITES_NOTE in said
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
    assert "Quillix locations in Ocala" in said and "2 more not listed here." in said and "runs the locations above" in said


def test_what_was_typed_is_escaped_and_a_box_that_fails_costs_the_page_nothing(monkeypatch):
    assert "<b>" not in page("<b>Quillix {w} Ocala") and page("{0} Ocala")
    monkeypatch.setattr("datum.web.app.chain_box", lambda *asked: 1 / 0)
    assert order(page())[0] == "S5"
